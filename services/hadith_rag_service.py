"""
Hadith RAG (Retrieval-Augmented Generation) Service

This service provides semantic search and answer generation capabilities
for hadith-related questions using chunk embeddings stored in the Metastore.
"""

import requests
import logging
from typing import Optional

from common.embeddings import EmbeddingGenerator
from ai.utils.llm_provider_selector import LLMProviderSelector
from config import METASTORE_API_URL, OPENAI_DEFAULT_CHAT_MODEL

logger = logging.getLogger(__name__)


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

    def search_similar_chunks(
        self,
        query: str,
        language: Optional[str] = None,
        limit: Optional[int] = None
    ) -> list[dict]:
        """
        Search for similar hadith chunks using semantic search.

        Args:
            query: User query text
            language: Language to search in ('turkish' or 'arabic')
            limit: Maximum number of results

        Returns:
            List of similar chunks with hadith details
        """
        language = language or self.default_language
        limit = limit or self.top_k

        query_embedding = self._generate_query_embedding(query)

        url = f"{self.metastore_url}/hadith-chunk-embeddings/search_similar/"
        payload = {
            'embedding': query_embedding,
            'language': language,
            'limit': limit
        }

        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            return data.get('results', [])
        except requests.RequestException as e:
            logger.error(f"Failed to search similar chunks: {e}")
            return []

    def _build_context(self, chunks: list[dict]) -> str:
        """
        Build context string from retrieved chunks.

        Args:
            chunks: List of chunk results from search

        Returns:
            Formatted context string
        """
        if not chunks:
            return "Bağlam bulunamadı."

        context_parts = []
        seen_hadiths = set()

        for chunk in chunks:
            hadith_number = chunk.get('hadith_number')

            if hadith_number in seen_hadiths:
                continue
            seen_hadiths.add(hadith_number)

            hadith_info = chunk.get('hadith', {})
            chunk_text = chunk.get('chunk_text', '')
            similarity = 1 - chunk.get('distance', 0)

            turkish_text = hadith_info.get('hadith_text_turkish', '')
            arabic_text = hadith_info.get('hadith_text_arabic', '')
            sources = hadith_info.get('sources', [])
            # Format: "Müslim, Birr 33" veya "Buhârî, İmân 41"
            source_parts = []
            for s in sources:
                name = s.get('source_name', '')
                ref = s.get('reference', '')
                if name and ref:
                    source_parts.append(f"{name}, {ref}")
                elif name:
                    source_parts.append(name)
            source_str = ' | '.join(source_parts) if source_parts else 'Bilinmiyor'

            part = f"""
---
Hadis No: {hadith_number}
Kaynak: {source_str}
Benzerlik: {similarity:.2%}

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
        limit: Optional[int] = None
    ) -> dict:
        """
        Generate an answer for the query using RAG.

        Args:
            query: User question
            ai_provider: LLM provider ('openai', 'anthropic', 'ollama')
            model: Specific model to use (defaults to config default)
            language: Language for search and response
            limit: Number of chunks to retrieve

        Returns:
            Dictionary with answer, sources, and metadata
        """
        language = language or self.default_language
        model = OPENAI_DEFAULT_CHAT_MODEL

        logger.info(f"RAG query: '{query}' | provider: {ai_provider} | model: {model} | language: {language}")

        chunks = self.search_similar_chunks(query, language, limit)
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
        # logger.info(chunks[4])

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
            for chunk in chunks:
                hadith_number = chunk.get('hadith_number')
                if hadith_number not in seen:
                    seen.add(hadith_number)
                    hadith_info = chunk.get('hadith', {})
                    source_list = hadith_info.get('sources', [])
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
                        'similarity': 1 - chunk.get('distance', 0)
                    })

            result = {
                'response': answer,
                'sources': sources,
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