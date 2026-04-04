from flask import Blueprint, jsonify, request, Response, stream_with_context
import os, sys, json
import logging

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
from common.embeddings import EmbeddingGenerator
from ai.rag_engine import RAGPipeline
from ai.utils.llm_provider_selector import LLMProviderSelector
from ai.agents.agent import Agent
from ai.prompts import analyst_prompt, asistant_end_user_agent_prompt,developer_user_guide_prompt,end_user_guide_prompt
import requests
from ai.tools.openapi_to_tools import openapi_to_tools
from ai.utils.multiretriever import MultiRetriever
from services.hadith_rag_service import HadithRAGService
from services.siyer_rag_service import SiyerRAGService
from services.fetva_rag_service import FetvaRAGService

from config import OPENAI_DEFAULT_CHAT_MODEL, TOOLS, API_URL, TOOLS_2, API_LAYER_SERVER_URL

logger = logging.getLogger("chat_routes")

chat_routes = Blueprint('chat_routes', __name__)

#TODO dont call this again and again. Move it to another place (CI)
openapi_json = requests.get(API_URL).json()
_tools = openapi_to_tools(openapi_json, methods=["get"])
if len(_tools) > 128:
    logger.warning("Tool list too long (%d), truncating to 128 for OpenAI API.", len(_tools))
    _tools = _tools[:128]

# Initialize RAG services
_hadith_rag_service = None
_siyer_rag_service = None
_fetva_rag_service = None

def get_hadith_rag_service():
    """Lazy load Hadith RAG service."""
    global _hadith_rag_service
    if _hadith_rag_service is None:
        _hadith_rag_service = HadithRAGService()
    return _hadith_rag_service

def get_siyer_rag_service():
    """Lazy load Siyer RAG service."""
    global _siyer_rag_service
    if _siyer_rag_service is None:
        _siyer_rag_service = SiyerRAGService()
    return _siyer_rag_service

def get_fetva_rag_service():
    """Lazy load Fetva RAG service."""
    global _fetva_rag_service
    if _fetva_rag_service is None:
        _fetva_rag_service = FetvaRAGService()
    return _fetva_rag_service


def _sse(event_name, payload):
    """Format a Server-Sent Events frame."""
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _chunk_to_text(chunk):
    """Extract text safely from LangChain streaming chunks."""
    content = getattr(chunk, 'content', '')
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get('text')
                if isinstance(text, str):
                    parts.append(text)
        return ''.join(parts)
    return ''


def _build_sources_from_chunks(source, chunks):
    """Build source metadata in the same shape as existing non-stream endpoint."""
    sources = []
    seen = set()

    if source == 'siyer':
        for result in chunks:
            section_id = result.get('section_id')
            if not section_id or section_id in seen:
                continue
            seen.add(section_id)
            scores = result.get('scores', {})
            sources.append({
                'section_id': section_id,
                'main_theme': result.get('main_theme', ''),
                'pages': result.get('pages', []),
                'volume': result.get('volume', []),
                'summary_short': result.get('summary_short', ''),
                'scores': {
                    'combined': scores.get('combined', 0),
                    'summary': scores.get('summary_similarity', 0),
                    'question': scores.get('best_question_similarity', 0),
                },
                'matching_questions': result.get('matching_questions', [])
            })
        return sources

    for result in chunks:
        hadith_number = result.get('hadith_number')
        if not hadith_number or hadith_number in seen:
            continue
        seen.add(hadith_number)
        source_list = result.get('sources', [])
        scores = result.get('scores', {})

        formatted_sources = []
        for s in source_list:
            name = s.get('source_name', '')
            ref = s.get('reference', '')
            if name and ref:
                formatted_sources.append(f"{name}, {ref}")
            elif name:
                formatted_sources.append(name)

        sources.append({
            'hadith_number': hadith_number,
            'sources': formatted_sources,
            'scores': {
                'combined': scores.get('combined', 0),
                'embedding_text': scores.get('embedding_text_similarity', 0),
                'question': scores.get('best_question_similarity', 0)
            },
            'matching_questions': result.get('matching_questions', [])
        })

    return sources


def _build_sources_from_fetva_chunks(chunks):
    """Build source metadata for fetva chunks."""
    sources = []
    seen = set()
    for result in chunks:
        fetva_id = result.get('fetva_id')
        if not fetva_id or fetva_id in seen:
            continue
        seen.add(fetva_id)
        scores = result.get('scores', {})
        sources.append({
            'fetva_id': fetva_id,
            'question': result.get('question', ''),
            'subject': result.get('subject', ''),
            'page': result.get('page'),
            'scores': {
                'combined': scores.get('combined', 0),
                'question': scores.get('best_question_similarity', 0),
                'paraphrase': scores.get('best_paraphrase_similarity', 0),
            },
            'matching_paraphrases': result.get('matching_paraphrases', [])
        })
    return sources


def _parse_llm_json(full_answer: str) -> dict:
    """LLM cevabından JSON parse eder. Başarısız olursa boş dict döner."""
    try:
        text = full_answer.strip()
        if text.startswith('```'):
            text = text.split('\n', 1)[-1]
        if text.endswith('```'):
            text = text.rsplit('```', 1)[0]
        return json.loads(text.strip())
    except Exception:
        return {}


def _filter_siyer_chunks(full_answer: str, chunks: list) -> list:
    parsed = _parse_llm_json(full_answer)
    used_ids = {s['section_id'] for s in parsed.get('sections', []) if s.get('section_id')}
    if used_ids:
        filtered = [c for c in chunks if c.get('section_id') in used_ids]
        return filtered if filtered else chunks
    return chunks


def _filter_hadith_chunks(full_answer: str, chunks: list) -> list:
    parsed = _parse_llm_json(full_answer)
    used_numbers = {h['hadith_number'] for h in parsed.get('hadiths', []) if h.get('hadith_number')}
    if used_numbers:
        filtered = [c for c in chunks if c.get('hadith_number') in used_numbers]
        return filtered if filtered else chunks
    return chunks


def _filter_fetva_chunks(full_answer: str, chunks: list) -> list:
    parsed = _parse_llm_json(full_answer)
    used_ids = {f['fetva_id'] for f in parsed.get('fetvalar', []) if f.get('fetva_id')}
    if used_ids:
        filtered = [c for c in chunks if c.get('fetva_id') in used_ids]
        return filtered if filtered else chunks
    return chunks


def _build_structured_content_from_chunks(source, chunks):
    """Build hadith/section/fetva payloads directly from retrieved chunks for early UI rendering."""
    if source == 'siyer':
        sections = []
        seen = set()
        for result in chunks:
            section_id = result.get('section_id')
            if not section_id or section_id in seen:
                continue
            seen.add(section_id)
            sections.append({
                'section_id': section_id,
                'main_theme': result.get('main_theme', ''),
                'pages': result.get('pages', []),
                'volume': result.get('volume', []),
                'relevant_text': result.get('text', ''),
            })

        return {
            'hadiths': [],
            'sections': sections,
            'fetvalar': [],
            'sources': _build_sources_from_chunks(source, chunks),
        }

    if source == 'fetva':
        fetvalar = []
        seen = set()
        for result in chunks:
            fetva_id = result.get('fetva_id')
            if not fetva_id or fetva_id in seen:
                continue
            seen.add(fetva_id)
            fetvalar.append({
                'fetva_id': fetva_id,
                'question': result.get('question', ''),
                'answer': result.get('answer', ''),
                'subject': result.get('subject', ''),
                'page': result.get('page'),
            })

        return {
            'hadiths': [],
            'sections': [],
            'fetvalar': fetvalar,
            'sources': _build_sources_from_fetva_chunks(chunks),
        }

    hadiths = []
    seen = set()
    for result in chunks:
        hadith_number = result.get('hadith_number')
        if not hadith_number or hadith_number in seen:
            continue
        seen.add(hadith_number)

        source_list = result.get('sources', [])
        formatted_sources = []
        for s in source_list:
            name = s.get('source_name', '')
            ref = s.get('reference', '')
            if name and ref:
                formatted_sources.append(f"{name}, {ref}")
            elif name:
                formatted_sources.append(name)

        hadiths.append({
            'hadith_number': hadith_number,
            'narrator': result.get('narrator', ''),
            'sources': formatted_sources,
            'turkish_text': result.get('hadith_text_turkish', ''),
            'arabic_text': result.get('hadith_text_arabic', ''),
        })

    return {
        'hadiths': hadiths,
        'sections': [],
        'fetvalar': [],
        'sources': _build_sources_from_chunks(source, chunks),
    }


@chat_routes.route('/api/chat', methods=['POST'])
def chat():
    data = request.get_json()
    logger.debug("/api/chat input: %s", data)
    query = data.get('message')
    ai_provider = data.get('ai_provider', 'openai')
    model = data.get('model', OPENAI_DEFAULT_CHAT_MODEL)
    agent_id = data.get('agent_id', 'D1')
    language = data.get('language', 'turkish')
    source = data.get('source', 'hadith')

    if not query:
        return jsonify({'error': 'No message provided'}), 400

    logger.info(f"Query: {query}, AI Provider: {ai_provider}, Model: {model}, Language: {language}, Source: {source}")

    # RAG Agent
    if agent_id == 'D1':
        if source == 'siyer':
            rag_service = get_siyer_rag_service()
            result = rag_service.generate_answer(
                query=query,
                ai_provider="openai",
            )
        elif source == 'fetva':
            rag_service = get_fetva_rag_service()
            result = rag_service.generate_answer(
                query=query,
                ai_provider="openai",
            )
        else:
            rag_service = get_hadith_rag_service()
            result = rag_service.generate_answer(
                query=query,
                ai_provider="openai",
                model=ai_provider,
                language=language
            )
        return jsonify(result)

    # Legacy agents (commented out for reference)
    # if agent_id == 'D1':
    #     developer_user_guide_agent = Agent(llm=ai_provider,
    #                           store=[get_retriever().db_service.get_langchain_retriever()],
    #                           prompt=developer_user_guide_prompt)
    #     result = developer_user_guide_agent.handle(query)
    #     return jsonify(result)

    # elif agent_id == 'U1':
    #     end_user_guide_agent = Agent(llm=ai_provider,
    #                           store=[get_retriever().db_service.get_langchain_retriever(),
    #                                   get_api_parser().db_service.get_langchain_retriever(),
    #                                   get_system_entity_ingest().db_service.get_langchain_retriever()],
    #                           prompt=end_user_guide_prompt)
    #     result = end_user_guide_agent.handle(query)
    #     return jsonify(result)

    # elif agent_id == 'U2':
    #     analyst_agent = Agent(llm=ai_provider,
    #                           store=[get_retriever().db_service.get_langchain_retriever(),
    #                                 get_api_parser().db_service.get_langchain_retriever(),
    #                                 get_system_entity_ingest().db_service.get_langchain_retriever()],
    #                           tools=_tools,
    #                           prompt=analyst_prompt)
    #     result = analyst_agent.handle(query)
    #     return jsonify(result)

    # elif agent_id == 'U6':
    #     asistant_end_user_agent = Agent(llm=ai_provider,
    #                                     store=[get_retriever().db_service.get_langchain_retriever(),
    #                                             get_api_parser().db_service.get_langchain_retriever(),
    #                                             get_system_entity_ingest().db_service.get_langchain_retriever()],
    #                                     tools=_tools,
    #                                     prompt=asistant_end_user_agent_prompt,
    #                                     agent_id=agent_id)
    #     result = asistant_end_user_agent.handle(query)
    #     return jsonify(result)

    return jsonify({'error': f'Unknown agent_id: {agent_id}'}), 400


@chat_routes.route('/api/chat/stream', methods=['POST'])
def chat_stream():
    data = request.get_json(silent=True) or {}
    logger.debug("/api/chat/stream input: %s", data)

    query = data.get('message')
    ai_provider = data.get('ai_provider', 'openai')
    model = data.get('model') or ai_provider or OPENAI_DEFAULT_CHAT_MODEL
    agent_id = data.get('agent_id', 'D1')
    language = data.get('language', 'turkish')
    source = data.get('source', 'hadith')

    if not query:
        return jsonify({'error': 'No message provided'}), 400

    if agent_id != 'D1':
        return jsonify({'error': f'Streaming not implemented for agent_id: {agent_id}'}), 400

    def generate():
        try:
            yield _sse('status', {'phase': 'retrieving_context'})

            if source == 'siyer':
                rag_service = get_siyer_rag_service()
                chunks, query_metadata = rag_service.search_similar_chunks(
                    query,
                    preprocess=True,
                    ai_provider='openai'
                )
                if not chunks:
                    yield _sse('error', {'message': 'Üzgünüm, sorunuzla ilgili bir siyer bilgisi bulamadım.'})
                    return

                context = rag_service._build_context(chunks)
                system_prompt = rag_service._get_system_prompt(context)
            elif source == 'fetva':
                rag_service = get_fetva_rag_service()
                chunks, query_metadata = rag_service.search_similar_chunks(
                    query,
                    preprocess=True,
                    ai_provider='openai'
                )
                if not chunks:
                    yield _sse('error', {'message': 'Üzgünüm, sorunuzla ilgili bir fetva bulamadım.'})
                    return

                context = rag_service._build_context(chunks)
                system_prompt = rag_service._get_system_prompt(context)
            else:
                rag_service = get_hadith_rag_service()
                chunks, query_metadata = rag_service.search_similar_chunks(
                    query,
                    language=language,
                    preprocess=True,
                    ai_provider='openai'
                )
                if not chunks:
                    yield _sse('error', {'message': 'Üzgünüm, sorunuzla ilgili bir hadis bulamadım.'})
                    return

                context = rag_service._build_context(chunks)
                system_prompt = rag_service._get_system_prompt(language, context)

            structured_content = _build_structured_content_from_chunks(source, chunks)
            yield _sse('context', structured_content)

            yield _sse('status', {'phase': 'generating_answer'})

            llm = LLMProviderSelector.get_llm('openai', model)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ]

            full_answer = ''
            for chunk in llm.stream(messages):
                token = _chunk_to_text(chunk)
                if not token:
                    continue
                full_answer += token
                yield _sse('token', {'content': token})

            print(f"[LLM FULL RESPONSE - source={source}]\n{full_answer}\n[/LLM FULL RESPONSE]", flush=True)

            if source == 'fetva':
                sources = _build_sources_from_fetva_chunks(_filter_fetva_chunks(full_answer, chunks))
            elif source == 'siyer':
                sources = _build_sources_from_chunks(source, _filter_siyer_chunks(full_answer, chunks))
            else:
                sources = _build_sources_from_chunks(source, _filter_hadith_chunks(full_answer, chunks))

            final_result = {
                'response': full_answer,
                'sources': sources,
                'query_metadata': query_metadata,
            }

            yield _sse('done', {'result': final_result})
        except Exception as e:
            logger.error('Streaming failed: %s', e, exc_info=True)
            yield _sse('error', {'message': f'Cevap oluşturulurken bir hata oluştu: {str(e)}'})

    response = Response(stream_with_context(generate()), mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['X-Accel-Buffering'] = 'no'
    return response


@chat_routes.route('/api/feedback', methods=['POST'])
def feedback():
    data = request.get_json()
    logger.info("Feedback received: %s", data)

    message = data.get('message')
    ai_provider = data.get('ai_provider')
    agent_id = data.get('agent_id', 'D1')  # Default to D1 if no agent specified
    useful = data.get('useful')

    if not message or useful is None:
        return jsonify({'error': 'Missing required fields'}), 400

    # Log feedback for analysis
    logger.info("User feedback: message='%s...', provider=%s, agent=%s, useful=%s", message[:100], ai_provider,
                agent_id, useful)

    # TODO: Store feedback in database for analysis
    # TODO: Use feedback to improve AI responses

    return jsonify({'status': 'Feedback received successfully'})


@chat_routes.route('/api/tool-accept', methods=['POST'])
def tool_accept():
    data = request.get_json()
    tool = data.get('tool')
    logger.info(f"Tool accept received: {tool}")
    if not tool:
        logger.warning("No tool provided in tool-accept request.")
        return jsonify({'error': 'No tool provided'}), 400

    # 1. Endpoint belirle
    function_name = tool['function']['name']  # örn: get_v1_entities
    endpoint = function_name.replace('get_', '/').replace('_', '/')  # Basit dönüştürme
    #endpoint = '/v1/permissions/current_user'  # Manuel olarak da belirleyebilirsin

    # 2. Argümanları al
    arguments = json.loads(tool['function']['arguments'])  # {'filter': 'Patient'}
    logger.info(f"Calling API: {API_LAYER_SERVER_URL}{endpoint} with arguments: {arguments}")

    # 3. API çağrısı yap
    api_url = f'{API_LAYER_SERVER_URL}{endpoint}'
    try:
        response = requests.post(api_url, json=arguments)
        logger.info(f"API response: {response.text}")
        response.raise_for_status()
        return jsonify(response.json())
    except requests.exceptions.RequestException as e:
        logger.error(f"API call failed: {e}")
        return jsonify({
            'success': False,
            'error': str(e),
            'message': 'API call failed',
        }), 500
