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
