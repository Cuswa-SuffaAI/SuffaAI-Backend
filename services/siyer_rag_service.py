"""
Siyer RAG (Retrieval-Augmented Generation) Service

This service provides semantic search and answer generation capabilities
for siyer (Islamic history) related questions using chunk embeddings stored in the Metastore.
"""

import json
import requests
import logging
from typing import Optional

from common.embeddings import EmbeddingGenerator
from ai.utils.llm_provider_selector import LLMProviderSelector
from config import METASTORE_API_URL, OPENAI_DEFAULT_CHAT_MODEL

logger = logging.getLogger(__name__)


QUERY_EXPANSION_PROMPT = """Sen bir sorgu genişletme ve analiz asistanısın. Kullanıcının siyer (Hz. Muhammed'in hayatı ve İslam tarihi) ile ilgili sorusunu analiz edip aşağıdaki JSON formatında zenginleştirilmiş metadata oluştur.

## Görevin
1. Orijinal sorguyu koru
2. Sorguyu semantik arama için optimize edilmiş hale getir (query)
3. Soruyu farklı açılardan soran varyasyonlar oluştur (expanded_queries)
4. Anahtar kelimelerin eş anlamlılarını bul (synonyms)
5. Birincil ve ikincil anahtar kelimeleri belirle (keywords)

## Kurallar
- Tüm metinler Türkçe olmalı
- Siyer terminolojisi kullan (hicret, bi'set, gazveler, sahabiler vb.)
- Arapça kökenli kelimelerin Türkçe karşılıklarını da ekle
- JSON formatında SADECE JSON döndür, başka açıklama yazma

## Örnek Çıktı
```json
{
  "original_query": "Hicret nasıl gerçekleşti?",
  "query": "Hicret olayı Mekke Medine göç Hz Muhammed Hz Ebu Bekir Sevr mağarası yolculuk",
  "expanded_queries": [
    "Hicret ne zaman gerçekleşti?",
    "Hz. Muhammed Mekke'den Medine'ye nasıl göç etti?",
    "Hicret yolculuğunda neler yaşandı?",
    "Sevr mağarasında ne oldu?",
    "Hicretin sebebi nedir?",
    "Suraka bin Malik olayı",
    "Medine'ye varış nasıl oldu?",
    "Hicretin İslam tarihi açısından önemi"
  ],
  "synonyms": {
    "hicret": ["göç", "Mekke'den Medine'ye göç", "hicret olayı"],
    "Hz. Muhammed": ["Peygamberimiz", "Resulullah", "Peygamber Efendimiz", "Aleyhisselam"]
  },
  "keywords": {
    "primary": ["hicret", "göç", "Mekke", "Medine"],
    "secondary": ["Sevr mağarası", "Ebu Bekir", "Suraka", "yolculuk", "bi'set"]
  }
}
```

Şimdi aşağıdaki sorguyu analiz et:
"""


class SiyerRAGService:
    """
    RAG service for siyer (Islamic history) Q&A.

    Uses chunk embeddings from Metastore for semantic search,
    then generates answers using the specified LLM provider.
    """

    SYSTEM_PROMPT_TR = """Sen siyer ilmi konusunda uzman bir asistansın. Görevin yalnızca verilen bağlam belgelerine dayanarak soruları cevaplamaktır.

    ## TEMEL KURALLAR

    ### 1. KAYNAK KISITLAMASI
    - Cevabını YALNIZCA aşağıdaki "## Bağlam" bölümündeki metinlere dayandır.
    - Bağlamda geçmeyen bilgileri kesinlikle ekleme. Kendi genel bilginle boşluk doldurma.
    - Bağlamda cevap yoksa: `"answer": "Bu konuda bağlamda yeterli bilgi bulunamadı."` yaz ve `"sections": []` döndür.

    ### 2. BÖLÜM SEÇİMİ
    - Soruyla ilgili olan bölümlerin TAMAMINI ekle, ilgisiz olanları ekleme.
    - Bir bölümü eklemeden önce sor: "Bu bölüm soruyu cevaplamaya doğrudan katkı sağlıyor mu?"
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
        "answer": "Soruya verilen açıklayıcı cevap, yalnızca bağlamdaki bilgilerle",
        "sections": [
            {{
                "section_id": "siyer_abc123",
                "main_theme": "Bölümün ana teması",
                "pages": [12, 13, 14],
                "relevant_text": "Bağlamdan alınan ilgili metnin tamamı, kısaltılmadan"
            }}
        ]
    }}
    ```

    ## Bağlam

    {context}
    """
#     SYSTEM_PROMPT_TR = """Sen siyer ilmi (Hz. Muhammed'in hayatı ve İslam tarihi) konusunda uzman bir asistansın.
# Sana verilen bağlam bilgilerini kullanarak kullanıcının sorularına cevap ver.

# ## Kurallar

# 1. **Kaynak Kısıtlaması**: Sadece verilen bağlamdaki siyer bölümlerine dayanarak cevap ver. Bağlamda cevap yoksa "Bu konuda bağlamda bir bilgi bulunamadı" de.

# 2. **Dil**: Tüm cevaplarını Türkçe ver.

# 3. **Bölüm Bilgileri**: Her bölüm için şunları mutlaka belirt:
#    - Bölüm kodu (section_id)
#    - Ana tema
#    - Sayfa numaraları
#    - İlgili metin

# 4. **Yanıt Formatı**: Cevabını aşağıdaki JSON formatında ver:

# ```json
# {{
#     "answer": "Soruya verilen açıklayıcı cevap",
#     "sections": [
#         {{
#             "section_id": "siyer_abc123",
#             "main_theme": "Bölümün ana teması",
#             "pages": [12, 13, 14],
#             "relevant_text": "İlgili metin parçası"
#         }}
#     ]
# }}
# ```

# 5. **Tam Metin Zorunluluğu**: Metinleri HİÇBİR ZAMAN kısaltma veya kesme. "Tam metin yukarıda", "..." veya benzeri ifadeler KULLANMA. Metinleri ne kadar uzun olursa olsun TAMAMEN ve AYNEN yaz.

# 6. **Çoklu Bölüm**: Soruyla ilgili birden fazla bölüm varsa, hepsini "sections" dizisine ekle.

# ## Bağlam

# {context}
# """

    def __init__(
        self,
        metastore_url: str = METASTORE_API_URL,
        top_k: int = 5
    ):
        """
        Initialize SiyerRAGService.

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

            # Parse JSON from response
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
        summary_weight: float = 0.3,
        question_weight: float = 0.7
    ) -> tuple[list[dict], Optional[dict]]:
        """
        Search for similar siyer chunks using combined semantic search.

        Searches summary and potential_questions, then combines
        scores with configurable weights to find the best matching sections.

        Args:
            query: User query text
            limit: Maximum number of results
            preprocess: Whether to preprocess query with GPT
            ai_provider: LLM provider for preprocessing
            summary_weight: Weight for summary similarity (default 0.3)
            question_weight: Weight for potential_question similarity (default 0.7)

        Returns:
            Tuple of (list of similar sections with combined scores, query metadata if preprocessed)
        """
        limit = limit or self.top_k

        query_metadata = None
        search_query = query

        if preprocess:
            query_metadata = self._preprocess_query(query, ai_provider)
            search_query = query_metadata.get('query', query)
            logger.info(f"Using preprocessed query for embedding: '{search_query}'")

        query_embedding = self._generate_query_embedding(search_query)

        url = f"{self.metastore_url}/siyer-chunk-embeddings/search_combined/"
        payload = {
            'embedding': query_embedding,
            'limit': limit,
            'summary_weight': summary_weight,
            'question_weight': question_weight
        }

        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            logger.info(f"Combined search weights: summary={summary_weight}, question={question_weight}")
            results = data.get('results', [])
            if results:
                top = results[0]
                logger.info(
                    f"[SİYER] En yüksek skorlu chunk → "
                    f"section_id={top.get('section_id')} | "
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
            results: List of section results from combined search

        Returns:
            Formatted context string
        """
        if not results:
            return "Bağlam bulunamadı."

        context_parts = []
        seen_sections = set()

        for result in results:
            section_id = result.get('section_id')

            if section_id in seen_sections:
                continue
            seen_sections.add(section_id)

            scores = result.get('scores', {})
            combined_score = scores.get('combined', 0)
            summary_similarity = scores.get('summary_similarity', 0)
            question_similarity = scores.get('best_question_similarity', 0)

            text = result.get('text', '')
            pages = result.get('pages', [])
            volume = result.get('volume', [])
            summary_short = result.get('summary_short', '')
            main_theme = result.get('main_theme', '')
            matching_questions = result.get('matching_questions', [])

            pages_str = ', '.join(str(p) for p in pages) if pages else 'Bilinmiyor'
            volume_str = ', '.join(volume) if volume else ''

            # Format matching questions
            questions_str = ''
            if matching_questions:
                q_list = [f"  - {q['question']} ({q['similarity']:.0%})" for q in matching_questions[:3]]
                questions_str = f"\nEşleşen Sorular:\n" + '\n'.join(q_list)

            part = f"""
---
Bölüm: {section_id}
Ana Tema: {main_theme}
Cilt: {volume_str}
Sayfalar: {pages_str}
Özet: {summary_short}
Skor: {combined_score:.2%} (özet: {summary_similarity:.0%}, soru: {question_similarity:.0%}){questions_str}

Metin:
{text}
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
                'answer': 'Üzgünüm, sorunuzla ilgili bir siyer bilgisi bulamadım.',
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

            # Parse LLM response to determine which sections were actually used
            llm_sections = None
            try:
                parsed_content = answer.strip()
                if parsed_content.startswith('```json'):
                    parsed_content = parsed_content[7:]
                if parsed_content.startswith('```'):
                    parsed_content = parsed_content[3:]
                if parsed_content.endswith('```'):
                    parsed_content = parsed_content[:-3]
                parsed_answer = json.loads(parsed_content.strip())
                llm_sections = parsed_answer.get('sections', [])
                logger.info(f"LLM returned {len(llm_sections)} sections")
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Could not parse LLM response as JSON, falling back to all chunks: {e}")

            sources = []
            if llm_sections is None:
                # Fallback: parse failed, use all retrieved chunks
                seen = set()
                for result in chunks:
                    section_id = result.get('section_id')
                    if section_id not in seen:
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
            elif llm_sections:
                # Use only the sections LLM actually cited
                chunks_by_id = {c.get('section_id'): c for c in chunks}
                seen = set()
                for section in llm_sections:
                    section_id = section.get('section_id')
                    if section_id and section_id not in seen:
                        seen.add(section_id)
                        chunk = chunks_by_id.get(section_id, {})
                        scores = chunk.get('scores', {})
                        sources.append({
                            'section_id': section_id,
                            'main_theme': chunk.get('main_theme', section.get('main_theme', '')),
                            'pages': chunk.get('pages', section.get('pages', [])),
                            'volume': chunk.get('volume', []),
                            'summary_short': chunk.get('summary_short', ''),
                            'scores': {
                                'combined': scores.get('combined', 0),
                                'summary': scores.get('summary_similarity', 0),
                                'question': scores.get('best_question_similarity', 0),
                            },
                            'matching_questions': chunk.get('matching_questions', [])
                        })
            # else: llm_sections == [] means LLM found no relevant context → sources stays []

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
