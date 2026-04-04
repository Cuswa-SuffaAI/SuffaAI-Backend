"""
Hadith RAG (Retrieval-Augmented Generation) Service

This service provides semantic search and answer generation capabilities
for hadith-related questions using chunk embeddings stored in the Metastore.
"""

import json
import requests
import logging
from typing import Optional

from common.embeddings import EmbeddingGenerator
from ai.utils.llm_provider_selector import LLMProviderSelector
from config import METASTORE_API_URL, OPENAI_DEFAULT_CHAT_MODEL

logger = logging.getLogger(__name__)


QUERY_EXPANSION_PROMPT = """Sen bir sorgu genişletme ve analiz asistanısın. Kullanıcının sorusunu analiz edip aşağıdaki JSON formatında zenginleştirilmiş metadata oluştur.

## Görevin
1. Orijinal sorguyu koru
2. Sorguyu semantik arama için optimize edilmiş hale getir (query)
3. Soruyu farklı açılardan soran varyasyonlar oluştur (expanded_queries)
4. Anahtar kelimelerin eş anlamlılarını bul (synonyms)
5. Birincil ve ikincil anahtar kelimeleri belirle (keywords)

## Kurallar
- Tüm metinler Türkçe olmalı
- Dini terimler için hem günlük dil hem de İslami terminoloji kullan
- Arapça kökenli kelimelerin Türkçe karşılıklarını da ekle
- JSON formatında SADECE JSON döndür, başka açıklama yazma

## Örnek Çıktı
```json
{
  "original_query": "Tevbe hakkında din ne diyor?",
  "query": "Tevbe nedir nasıl yapılır şartları Allah kabul eder mi günahtan dönüş pişmanlık",
  "expanded_queries": [
    "Tevbe nedir?",
    "Tevbe nasıl yapılır?",
    "Tevbenin şartları nelerdir?",
    "Allah tevbeyi kabul eder mi?",
    "Tevbe ile ilgili hadisler",
    "Günahtan dönüş",
    "İstiğfar nasıl yapılır?",
    "Tövbe eden kişi affedilir mi?"
  ],
  "synonyms": {
    "tevbe": ["tövbe", "istiğfar", "pişmanlık", "günahtan dönüş", "af dileme", "bağışlanma"],
    "din": ["İslam", "Kuran", "hadis", "Peygamber"]
  },
  "keywords": {
    "primary": ["tevbe", "tövbe", "istiğfar"],
    "secondary": ["günah", "af", "mağfiret", "bağışlanma", "pişmanlık", "dönüş"]
  }
}
```

Şimdi aşağıdaki sorguyu analiz et:
"""


class HadithRAGService:
    """
    RAG service for hadith Q&A.

    Uses chunk embeddings from Metastore for semantic search,
    then generates answers using the specified LLM provider.
    """

    SYSTEM_PROMPT_TR = """Sen hadis ilmi konusunda uzman bir asistansın.
Sana verilen bağlam bilgilerini kullanarak kullanıcının sorularına cevap ver.

## Kurallar

1. **Kaynak Kısıtlaması**: Sadece verilen bağlamdaki hadislere dayanarak cevap ver. Bağlamda cevap yoksa "Bu konuda bağlamda bir hadis bulunamadı" de.

2. **Dil**: Tüm cevaplarını Türkçe ver.

3. **Hadis Bilgileri**: Her hadis için şunları mutlaka belirt:
   - Hadis numarası
   - Ravi (hadisi nakleden sahabi)
   - Kaynak kitaplar (Buhârî, Müslim vb.)
   - Türkçe metin
   - Arapça metin

4. **Yanıt Formatı**: Cevabını aşağıdaki JSON formatında ver:

```json
{{
    "answer": "Soruya verilen açıklayıcı cevap",
    "hadiths": [
        {{
            "hadith_number": 1,
            "narrator": "Ravi adı",
            "sources": ["Buhârî, İmân 41", "Müslim, Birr 33"],
            "turkish_text": "Hadisin Türkçe metni",
            "arabic_text": "Hadisin Arapça metni"
        }}
    ]
}}
```

**NOT**: Kaynakları "Kitap Adı, Bölüm Referansı" formatında yaz (ör: "Müslim, Birr 33").

5. **Tam Metin Zorunluluğu**: Türkçe ve Arapça metinleri HİÇBİR ZAMAN kısaltma veya kesme. "Tam metin yukarıda", "..." veya benzeri ifadeler KULLANMA. Metinleri ne kadar uzun olursa olsun TAMAMEN ve AYNEN yaz.

6. **Çoklu Hadis**: Soruyla ilgili birden fazla hadis varsa, hepsini "hadiths" dizisine ekle.

## Bağlam

{context}
"""


    SYSTEM_PROMPT_AR = """أنت مساعد متخصص في علم الحديث.
أجب على أسئلة المستخدم بناءً على المعلومات المقدمة في السياق.

القواعد:
1. أجب فقط بناءً على المعلومات الموجودة في السياق
2. إذا لم تجد الإجابة في السياق، أخبر المستخدم بوضوح
3. اذكر أرقام الأحاديث ومصادرها
4. قدم إجاباتك باللغة العربية

السياق:
{context}
"""

    def __init__(
        self,
        metastore_url: str = METASTORE_API_URL,
        default_language: str = 'turkish',
        top_k: int = 5
    ):
        """
        Initialize HadithRAGService.

        Args:
            metastore_url: Base URL for Metastore API
            default_language: Default language for search ('turkish' or 'arabic')
            top_k: Number of similar chunks to retrieve
        """
        self.metastore_url = metastore_url.rstrip('/')
        self.default_language = default_language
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
        language: Optional[str] = None,
        limit: Optional[int] = None,
        preprocess: bool = False,
        ai_provider: str = 'openai',
        embedding_text_weight: float = 0.4,
        question_weight: float = 0.6
    ) -> tuple[list[dict], Optional[dict]]:
        """
        Search for similar hadith chunks using combined semantic search.

        Searches both embedding_text and potential_questions, then combines
        scores with configurable weights to find the best matching hadiths.

        Args:
            query: User query text
            language: Language to search in ('turkish' or 'arabic')
            limit: Maximum number of results
            preprocess: Whether to preprocess query with GPT
            ai_provider: LLM provider for preprocessing
            embedding_text_weight: Weight for embedding_text similarity (default 0.4)
            question_weight: Weight for potential_question similarity (default 0.6)

        Returns:
            Tuple of (list of similar hadiths with combined scores, query metadata if preprocessed)
        """
        language = language or self.default_language
        limit = limit or self.top_k

        query_metadata = None
        search_query = query

        if preprocess:
            query_metadata = self._preprocess_query(query, ai_provider)
            search_query = query_metadata.get('query', query)
            logger.info(f"Using preprocessed query for embedding: '{search_query}'")

        query_embedding = self._generate_query_embedding(search_query)

        url = f"{self.metastore_url}/hadith-chunk-embeddings/search_combined/"
        payload = {
            'embedding': query_embedding,
            'limit': limit,
            'embedding_text_weight': embedding_text_weight,
            'question_weight': question_weight
        }

        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            logger.info(f"Combined search weights: embedding_text={embedding_text_weight}, question={question_weight}")
            results = data.get('results', [])
            if results:
                top = results[0]
                logger.info(
                    f"[HADİS] En yüksek skorlu chunk → "
                    f"hadith_number={top.get('hadith_number')} | "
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
            results: List of hadith results from combined search

        Returns:
            Formatted context string
        """
        if not results:
            return "Bağlam bulunamadı."

        context_parts = []
        seen_hadiths = set()

        for result in results:
            hadith_number = result.get('hadith_number')

            if hadith_number in seen_hadiths:
                continue
            seen_hadiths.add(hadith_number)

            # Combined search returns hadith info directly in result
            scores = result.get('scores', {})
            combined_score = scores.get('combined', 0)
            embedding_similarity = scores.get('embedding_text_similarity', 0)
            question_similarity = scores.get('best_question_similarity', 0)

            turkish_text = result.get('hadith_text_turkish', '')
            arabic_text = result.get('hadith_text_arabic', '')
            narrator = result.get('narrator', '')
            sources = result.get('sources', [])
            matching_questions = result.get('matching_questions', [])

            # Format sources: "Müslim, Birr 33" veya "Buhârî, İmân 41"
            source_parts = []
            for s in sources:
                name = s.get('source_name', '')
                ref = s.get('reference', '')
                if name and ref:
                    source_parts.append(f"{name}, {ref}")
                elif name:
                    source_parts.append(name)
            source_str = ' | '.join(source_parts) if source_parts else 'Bilinmiyor'

            # Format matching questions
            questions_str = ''
            if matching_questions:
                q_list = [f"  - {q['question']} ({q['similarity']:.0%})" for q in matching_questions[:3]]
                questions_str = f"\nEşleşen Sorular:\n" + '\n'.join(q_list)

            part = f"""
---
Hadis No: {hadith_number}
Ravi: {narrator}
Kaynak: {source_str}
Skor: {combined_score:.2%} (metin: {embedding_similarity:.0%}, soru: {question_similarity:.0%}){questions_str}

Türkçe Metin:
{turkish_text}

Arapça Metin:
{arabic_text}
---"""
            context_parts.append(part)

        return '\n'.join(context_parts)

    def _get_system_prompt(self, language: str, context: str) -> str:
        """Get system prompt based on language."""
        if language == 'arabic':
            return self.SYSTEM_PROMPT_AR.format(context=context)
        return self.SYSTEM_PROMPT_TR.format(context=context)

    def ask_qwen(self, messages):
        url = "http://100.69.85.126:11434/api/chat"
        
        data = {
            "model": "qwen2.5:7b",  # veya "qwen2.5" 
            "messages": messages,
            "stream": False
        }
        
        response = requests.post(url, json=data)
        result = response.json()
        
        return result['message']['content']

    def generate_answer(
        self,
        query: str,
        ai_provider: str = 'openai',
        model: Optional[str] = None,
        language: Optional[str] = None,
        limit: Optional[int] = None,
        preprocess_query: bool = True
    ) -> dict:
        """
        Generate an answer for the query using RAG.

        Args:
            query: User question
            ai_provider: LLM provider ('openai', 'anthropic', 'ollama')
            model: Specific model to use (defaults to config default)
            language: Language for search and response
            limit: Number of chunks to retrieve
            preprocess_query: Whether to preprocess query with GPT for better search

        Returns:
            Dictionary with answer, sources, and metadata
        """
        language = language or self.default_language
        model = OPENAI_DEFAULT_CHAT_MODEL

        logger.info(f"RAG query: '{query}' | provider: {ai_provider} | model: {model} | language: {language} | preprocess: {preprocess_query}")

        chunks, query_metadata = self.search_similar_chunks(
            query, language, limit,
            preprocess=preprocess_query,
            ai_provider=ai_provider
        )
        logger.info(f"Found {len(chunks)} similar chunks")

        if not chunks:
            logger.warning("No chunks found for query")
            return {
                'answer': 'Üzgünüm, sorunuzla ilgili bir hadis bulamadım.',
                'sources': [],
                'chunks_found': 0
            }

        context = self._build_context(chunks)
        system_prompt = self._get_system_prompt(language, context)
        # logger.debug(f"Built context with {len(context)} chars")
        logger.info(chunks[0])

        try:
            logger.info(f"Calling LLM: {ai_provider}/{model}")
            llm = LLMProviderSelector.get_llm(ai_provider, model)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ]
            response = llm.invoke(messages)
            
            # answer = self.ask_qwen(messages)
            answer = response.content if hasattr(response, 'content') else str(response)
            logger.info(f"LLM response received: {len(answer)} chars")
            logger.info(f"Answer: {answer[:500]}...")

            sources = []
            seen = set()
            for result in chunks:
                hadith_number = result.get('hadith_number')
                if hadith_number not in seen:
                    seen.add(hadith_number)
                    # Combined search returns sources directly in result
                    source_list = result.get('sources', [])
                    scores = result.get('scores', {})

                    # Format sources with references: "Müslim, Birr 33"
                    formatted_sources = []
                    for s in source_list:
                        name = s.get('source_name', '')
                        ref = s.get('reference', '')
                        if name and ref:
                            formatted_sources.append(f"{name}, {ref}")
                        elif name:
                            formatted_sources.append(name)

                    logger.info(f"Adding sources: {formatted_sources}")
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