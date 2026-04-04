"""
Fetva RAG (Retrieval-Augmented Generation) Service

This service provides semantic search and answer generation capabilities
for fetva (Islamic legal opinions) related questions using chunk embeddings
stored in the Metastore.
"""

import json
import requests
import logging
from typing import Optional

from common.embeddings import EmbeddingGenerator
from ai.utils.llm_provider_selector import LLMProviderSelector
from config import METASTORE_API_URL, OPENAI_DEFAULT_CHAT_MODEL

logger = logging.getLogger(__name__)


QUERY_EXPANSION_PROMPT = """Sen bir sorgu genişletme ve analiz asistanısın. Kullanıcının fetva (İslam hukuku ve itikadı) ile ilgili sorusunu analiz edip aşağıdaki JSON formatında zenginleştirilmiş metadata oluştur.

## Görevin
1. Orijinal sorguyu koru
2. Sorguyu semantik arama için optimize edilmiş hale getir (query)
3. Soruyu farklı açılardan soran varyasyonlar oluştur (expanded_queries)
4. Anahtar kelimelerin eş anlamlılarını bul (synonyms)
5. Birincil ve ikincil anahtar kelimeleri belirle (keywords)

## Kurallar
- Tüm metinler Türkçe olmalı
- Fetva terminolojisi kullan (itikat, fıkıh, ibadet, ahlak, haram, helal, mekruh, vacip, sünnet, farz vb.)
- Arapça kökenli kelimelerin Türkçe karşılıklarını da ekle
- JSON formatında SADECE JSON döndür, başka açıklama yazma

## Örnek Çıktı
```json
{
  "original_query": "Allah nerededir?",
  "query": "Allah nerede mekân varlık yaratıcı sıfat zat",
  "expanded_queries": [
    "Allah nerede bulunur?",
    "Allah'ın yeri neresidir?",
    "Allah'ın mekânı var mıdır?",
    "Allah gökte midir?",
    "Allah'ın varlığı nasıl açıklanır?"
  ],
  "synonyms": {
    "Allah": ["Yüce Allah", "Rabbimiz", "Cenab-ı Hak", "Yaratıcı"],
    "nerede": ["mekân", "yer", "konum", "bulunmak"]
  },
  "keywords": {
    "primary": ["Allah", "mekân", "varlık"],
    "secondary": ["itikat", "akaid", "tevhid", "sıfat", "zat"]
  }
}
```

Şimdi aşağıdaki sorguyu analiz et:
"""


class FetvaRAGService:
    """
    RAG service for fetva (Islamic legal opinions) Q&A.

    Uses chunk embeddings from Metastore for semantic search,
    then generates answers using the specified LLM provider.
    """

    SYSTEM_PROMPT_TR = """Sen İslam'ın itikat, fıkıh, ibadet ve ahlak alanlarında uzman bir fetva asistanısın. Görevin yalnızca verilen bağlam belgelerine dayanarak soruları cevaplamaktır.

    ## TEMEL KURALLAR

    ### 1. KAYNAK KISITLAMASI
    - Cevabını YALNIZCA aşağıdaki "## Bağlam" bölümündeki fetvalara dayandır.
    - Bağlamda geçmeyen bilgileri kesinlikle ekleme. Kendi genel bilginle boşluk doldurma.
    - Bağlamda cevap yoksa: `"answer": "Bu konuda bağlamda yeterli bilgi bulunamadı."` yaz ve `"fetvalar": []` döndür.

    ### 2. FETVA SEÇİMİ
    - Soruyla ilgili olan fetvaların TAMAMINI ekle, ilgisiz olanları ekleme.
    - Bir fetvayı eklemeden önce sor: "Bu fetva soruyu cevaplamaya doğrudan katkı sağlıyor mu?"
    - EVET → ekle
    - HAYIR → ekleme

    ### 3. YASAKLI İFADELER
    Şu tarz ifadeler kullanma:
    - "Bildiğim kadarıyla...", "Genel olarak...", "Muhtemelen...", "Büyük ihtimalle..."
    - Metni kısaltma, "..." veya "devamı var" gibi ifadeler kullanma.

    ### 4. YANIT FORMATI
    Yanıtını YALNIZCA geçerli bir JSON olarak döndür. JSON dışında hiçbir şey yazma.
    ```json
    {{
        "answer": "Soruya verilen açıklayıcı cevap, yalnızca bağlamdaki fetvalara dayanarak",
        "fetvalar": [
            {{
                "fetva_id": "e0ca3e868553",
                "subject": "itikat",
                "page": 56,
                "relevant_text": "İlgili fetva cevabının tamamı, kısaltılmadan"
            }}
        ]
    }}
    ```

    ## Bağlam

    {context}
    """

#     SYSTEM_PROMPT_TR = """Sen İslam'ın itikat, fıkıh, ibadet ve ahlak alanlarında uzman bir fetva asistanısın.
# Sana verilen fetva bağlamını kullanarak kullanıcının sorularına cevap ver.

# ## Kurallar

# 1. **Kaynak Kısıtlaması**: Sadece verilen bağlamdaki fetvalara dayanarak cevap ver. Bağlamda cevap yoksa "Bu konuda bağlamda bir bilgi bulunamadı" de.

# 2. **Dil**: Tüm cevaplarını Türkçe ver.

# 3. **Fetva Bilgileri**: Her fetva için şunları mutlaka belirt:
#    - Fetva kodu (fetva_id)
#    - Konu alanı (subject)
#    - Sayfa numarası (page)
#    - İlgili cevap metni

# 4. **Yanıt Formatı**: Cevabını aşağıdaki JSON formatında ver:

# ```json
# {{
#     "answer": "Soruya verilen açıklayıcı cevap",
#     "fetvalar": [
#         {{
#             "fetva_id": "e0ca3e868553",
#             "subject": "itikat",
#             "page": 56,
#             "relevant_text": "İlgili fetva cevabı"
#         }}
#     ]
# }}
# ```

# 5. **Tam Metin Zorunluluğu**: Metinleri HİÇBİR ZAMAN kısaltma veya kesme. "..." veya benzeri ifadeler KULLANMA. Metinleri ne kadar uzun olursa olsun TAMAMEN ve AYNEN yaz.

# 6. **Çoklu Fetva**: Soruyla ilgili birden fazla fetva varsa, hepsini "fetvalar" dizisine ekle.

# ## Bağlam

# {context}
# """

    def __init__(
        self,
        metastore_url: str = METASTORE_API_URL,
        top_k: int = 5
    ):
        """
        Initialize FetvaRAGService.

        Args:
            metastore_url: Base URL for Metastore API
            top_k: Number of similar chunks to retrieve
        """
        self.metastore_url = metastore_url.rstrip('/')
        self.top_k = top_k
        self._embedding_model = None

    def _get_embedding_model(self):
        """Lazy load embedding model."""
        if self._embedding_model is None:
            self._embedding_model = EmbeddingGenerator().get_embeddings()
        return self._embedding_model

    def _generate_query_embedding(self, query: str) -> list:
        """Generate embedding for the query."""
        model = self._get_embedding_model()
        return model.embed_query(query)

    def _preprocess_query(self, query: str, ai_provider: str = 'openai') -> dict:
        """
        Preprocess query using GPT to expand and enrich it.

        Args:
            query: Original user query
            ai_provider: LLM provider to use

        Returns:
            Dictionary with query metadata including expanded queries,
            synonyms, and keywords
        """
        default_result = {
            'original_query': query,
            'query': query,
            'expanded_queries': [],
            'synonyms': {},
            'keywords': {'primary': [], 'secondary': []}
        }

        try:
            llm = LLMProviderSelector.get_llm(ai_provider, OPENAI_DEFAULT_CHAT_MODEL)
            messages = [
                {"role": "system", "content": QUERY_EXPANSION_PROMPT},
                {"role": "user", "content": query}
            ]
            response = llm.invoke(messages)
            content = response.content if hasattr(response, 'content') else str(response)

            content = content.strip()
            if content.startswith('```json'):
                content = content[7:]
            if content.startswith('```'):
                content = content[3:]
            if content.endswith('```'):
                content = content[:-3]
            content = content.strip()

            result = json.loads(content)
            logger.info(f"Query preprocessed: '{query}' -> '{result.get('query', query)}'")
            logger.debug(f"Expanded queries: {result.get('expanded_queries', [])}")
            return result

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse query expansion JSON: {e}")
            return default_result
        except Exception as e:
            logger.error(f"Query preprocessing failed: {e}")
            return default_result

    def search_similar_chunks(
        self,
        query: str,
        limit: Optional[int] = None,
        preprocess: bool = False,
        ai_provider: str = 'openai',
        question_weight: float = 0.7,
        paraphrase_weight: float = 0.3,
    ) -> tuple[list[dict], Optional[dict]]:
        """
        Search for similar fetva chunks using combined semantic search.

        Searches question and paraphrase_question chunks, then combines
        scores with configurable weights to find the best matching fetvalar.
        Original question matches carry higher weight than paraphrases.

        Args:
            query: User query text
            limit: Maximum number of results
            preprocess: Whether to preprocess query with GPT
            ai_provider: LLM provider for preprocessing
            question_weight: Weight for original question similarity (default 0.7)
            paraphrase_weight: Weight for paraphrase question similarity (default 0.3)

        Returns:
            Tuple of (list of similar fetvalar with combined scores, query metadata if preprocessed)
        """
        limit = limit or self.top_k

        query_metadata = None
        search_query = query

        if preprocess:
            query_metadata = self._preprocess_query(query, ai_provider)
            search_query = query_metadata.get('query', query)
            logger.info(f"Using preprocessed query for embedding: '{search_query}'")

        query_embedding = self._generate_query_embedding(search_query)

        url = f"{self.metastore_url}/fetva-chunk-embeddings/search_combined/"
        payload = {
            'embedding': query_embedding,
            'limit': limit,
            'question_weight': question_weight,
            'paraphrase_weight': paraphrase_weight,
        }

        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            logger.info(f"Combined search weights: question={question_weight}, paraphrase={paraphrase_weight}")
            results = data.get('results', [])
            if results:
                top = results[0]
                logger.info(
                    f"[FETVA] En yüksek skorlu chunk → "
                    f"fetva_id={top.get('fetva_id')} | "
                    f"combined={top.get('scores', {}).get('combined', 0):.4f}"
                )
            return results, query_metadata
        except requests.RequestException as e:
            logger.error(f"Failed to search similar chunks: {e}")
            return [], query_metadata

    def _build_context(self, results: list[dict]) -> str:
        """
        Build context string from retrieved search results.

        Args:
            results: List of fetva results from combined search

        Returns:
            Formatted context string
        """
        if not results:
            return "Bağlam bulunamadı."

        context_parts = []
        seen_fetvalar = set()

        for result in results:
            fetva_id = result.get('fetva_id')

            if fetva_id in seen_fetvalar:
                continue
            seen_fetvalar.add(fetva_id)

            scores = result.get('scores', {})
            combined_score = scores.get('combined', 0)
            question_similarity = scores.get('best_question_similarity', 0)
            paraphrase_similarity = scores.get('best_paraphrase_similarity', 0)

            question = result.get('question', '')
            answer = result.get('answer', '')
            subject = result.get('subject', '')
            page = result.get('page', '')
            matching_paraphrases = result.get('matching_paraphrases', [])

            paraphrases_str = ''
            if matching_paraphrases:
                p_list = [f"  - {p['question']} ({p['similarity']:.0%})" for p in matching_paraphrases[:3]]
                paraphrases_str = f"\nEşleşen Parafrazlar:\n" + '\n'.join(p_list)

            part = f"""
---
Fetva: {fetva_id}
Alan: {subject}
Sayfa: {page}
Skor: {combined_score:.2%} (soru: {question_similarity:.0%}, parafraz: {paraphrase_similarity:.0%}){paraphrases_str}

Soru: {question}

Cevap:
{answer}
---"""
            context_parts.append(part)

        return '\n'.join(context_parts)

    def _get_system_prompt(self, context: str) -> str:
        """Get system prompt with context."""
        return self.SYSTEM_PROMPT_TR.format(context=context)

    def generate_answer(
        self,
        query: str,
        ai_provider: str = 'openai',
        model: Optional[str] = None,
        limit: Optional[int] = None,
        preprocess_query: bool = True
    ) -> dict:
        """
        Generate an answer for the query using RAG.

        Args:
            query: User question
            ai_provider: LLM provider ('openai', 'anthropic', 'ollama')
            model: Specific model to use (defaults to config default)
            limit: Number of chunks to retrieve
            preprocess_query: Whether to preprocess query with GPT for better search

        Returns:
            Dictionary with answer, sources, and metadata
        """
        model = OPENAI_DEFAULT_CHAT_MODEL

        logger.info(f"RAG query: '{query}' | provider: {ai_provider} | model: {model} | preprocess: {preprocess_query}")

        chunks, query_metadata = self.search_similar_chunks(
            query, limit,
            preprocess=preprocess_query,
            ai_provider=ai_provider
        )
        logger.info(f"Found {len(chunks)} similar chunks")

        if not chunks:
            logger.warning("No chunks found for query")
            return {
                'answer': 'Üzgünüm, sorunuzla ilgili bir fetva bulamadım.',
                'sources': [],
                'chunks_found': 0
            }

        context = self._build_context(chunks)
        system_prompt = self._get_system_prompt(context)
        logger.info(chunks[0])

        try:
            logger.info(f"Calling LLM: {ai_provider}/{model}")
            llm = LLMProviderSelector.get_llm(ai_provider, model)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ]
            response = llm.invoke(messages)

            answer = response.content if hasattr(response, 'content') else str(response)
            logger.info(f"LLM response received: {len(answer)} chars")
            logger.info(f"Answer: {answer[:500]}...")
            # Parse LLM response to determine which fetvalar were actually used
            llm_fetvalar = None
            try:
                parsed_content = answer.strip()
                if parsed_content.startswith('```json'):
                    parsed_content = parsed_content[7:]
                if parsed_content.startswith('```'):
                    parsed_content = parsed_content[3:]
                if parsed_content.endswith('```'):
                    parsed_content = parsed_content[:-3]
                parsed_answer = json.loads(parsed_content.strip())
                llm_fetvalar = parsed_answer.get('fetvalar', [])
                logger.info(f"LLM returned {len(llm_fetvalar)} fetvalar")
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Could not parse LLM response as JSON, falling back to all chunks: {e}")

            sources = []
            if llm_fetvalar is None:
                # Fallback: parse failed, use all retrieved chunks
                seen = set()
                for result in chunks:
                    fetva_id = result.get('fetva_id')
                    if fetva_id not in seen:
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
            elif llm_fetvalar:
                # Use only the fetvalar LLM actually cited
                chunks_by_id = {c.get('fetva_id'): c for c in chunks}
                seen = set()
                for fetva in llm_fetvalar:
                    fetva_id = fetva.get('fetva_id')
                    if fetva_id and fetva_id not in seen:
                        seen.add(fetva_id)
                        chunk = chunks_by_id.get(fetva_id, {})
                        scores = chunk.get('scores', {})
                        sources.append({
                            'fetva_id': fetva_id,
                            'question': chunk.get('question', ''),
                            'subject': chunk.get('subject', fetva.get('subject', '')),
                            'page': chunk.get('page', fetva.get('page')),
                            'scores': {
                                'combined': scores.get('combined', 0),
                                'question': scores.get('best_question_similarity', 0),
                                'paraphrase': scores.get('best_paraphrase_similarity', 0),
                            },
                            'matching_paraphrases': chunk.get('matching_paraphrases', [])
                        })
            # else: llm_fetvalar == [] means LLM found no relevant context → sources stays []

            result = {
                'response': answer,
                'sources': sources,
                'query_metadata': query_metadata,
            }
            logger.info(f"RAG completed successfully | sources: {len(sources)}")
            return result

        except Exception as e:
            logger.error(f"Failed to generate answer: {e}", exc_info=True)
            return {
                'response': f'Cevap oluşturulurken bir hata oluştu: {str(e)}',
                'sources': [],
                'chunks_found': len(chunks),
                'error': str(e)
            }
