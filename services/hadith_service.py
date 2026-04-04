import json
import requests
from typing import Optional
from common.embeddings import EmbeddingGenerator


class HadithEmbeddingConfig:
    """Configuration for embedding generation with chunking."""

    def __init__(
        self,
        chunk_size_tokens: int = 256,
        chunk_overlap_tokens: int = 50
    ):
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens

        # Get tokenizer and max_seq_length from EmbeddingGenerator
        # This ensures we use the exact same tokenizer as the embedding model
        embedding_gen = EmbeddingGenerator()
        self.tokenizer = embedding_gen.get_tokenizer()
        model_max = embedding_gen.get_max_seq_length()

        # Calculate safe limits based on model
        # Leave margin for special tokens
        self.safe_max = model_max - 10

        # Adjust chunk size if exceeds model limit
        self.effective_chunk_size = min(chunk_size_tokens, self.safe_max)
        self.effective_overlap = min(chunk_overlap_tokens, self.effective_chunk_size // 4)


class HadithLoader:
    """
    Service class for loading hadiths from JSON files and syncing them
    with the Django Metastore API.

    Handles:
    - Reading hadith data from JSON files
    - Bulk inserting hadiths via API
    - Generating embeddings for Turkish and Arabic texts
    - Bulk inserting embeddings via API
    """

    def __init__(self, metastore_base_url: str, embedding_config: Optional[HadithEmbeddingConfig] = None):
        """
        Initialize HadithLoader with metastore API URL.

        Args:
            metastore_base_url: Base URL for Django Metastore API (e.g., "http://localhost:8000/api")
            embedding_config: Optional embedding configuration with chunking parameters
        """
        self.metastore_base_url = metastore_base_url.rstrip('/')
        self.embedding_generator = None
        self.embedding_config = embedding_config or HadithEmbeddingConfig()

    def _get_embedding_model(self):
        """Lazy load embedding model."""
        if self.embedding_generator is None:
            self.embedding_generator = EmbeddingGenerator().get_embeddings()
        return self.embedding_generator

    def _split_text_by_tokens(self, text: str) -> list[str]:
        """
        Split text into overlapping chunks based on token count.

        Args:
            text: Input text to split

        Returns:
            List of text chunks
        """
        config = self.embedding_config
        tokenizer = config.tokenizer

        token_ids = tokenizer.encode(text, add_special_tokens=False)

        if len(token_ids) <= config.effective_chunk_size:
            return [text]

        chunks = []
        start = 0
        step = max(1, config.effective_chunk_size - config.effective_overlap)

        while start < len(token_ids):
            end = min(start + config.effective_chunk_size, len(token_ids))
            chunk_ids = token_ids[start:end]
            chunk_text = tokenizer.decode(chunk_ids, skip_special_tokens=True)
            chunks.append(chunk_text)
            start += step

        return chunks

    def _generate_embedding(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        model = self._get_embedding_model()
        return model.embed_query(text)

    def _generate_embedding_text_chunk(self, hadith: dict) -> dict | None:
        """
        Generate embedding for the hadith's embedding_text field.

        Args:
            hadith: Hadith dictionary with embedding_text field

        Returns:
            Chunk embedding dictionary or None if no embedding_text
        """
        embedding_text = hadith.get('embedding_text', '')
        hadith_number = hadith.get('hadith_number')

        if not embedding_text or not hadith_number:
            return None

        embedding = self._generate_embedding(embedding_text)
        return {
            'hadith_number': hadith_number,
            'chunk_type': 'embedding_text',
            'chunk_index': 0,
            'chunk_text': embedding_text,
            'embedding': embedding
        }

    def _generate_question_chunks(self, hadith: dict) -> list[dict]:
        """
        Generate embeddings for each potential question.

        Args:
            hadith: Hadith dictionary with potential_questions field

        Returns:
            List of chunk embedding dictionaries
        """
        questions = hadith.get('potential_questions', [])
        hadith_number = hadith.get('hadith_number')

        if not questions or not hadith_number:
            return []

        chunk_embeddings = []
        for idx, question in enumerate(questions):
            if not question:
                continue
            embedding = self._generate_embedding(question)
            chunk_embeddings.append({
                'hadith_number': hadith_number,
                'chunk_type': 'potential_question',
                'chunk_index': idx,
                'chunk_text': question,
                'embedding': embedding
            })

        return chunk_embeddings

    def load_from_file(self, file_path: str) -> list[dict]:
        """
        Load hadith data from a JSON file.

        Args:
            file_path: Path to the JSON file containing hadith data

        Returns:
            List of hadith dictionaries
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def insert_hadiths(self, hadiths_data: list[dict]) -> dict:
        """
        Bulk insert hadiths to the Metastore API.

        Args:
            hadiths_data: List of hadith dictionaries with sources

        Returns:
            API response dictionary
        """
        url = f"{self.metastore_base_url}/hadiths/bulk_create/"
        response = requests.post(url, json=hadiths_data)
        response.raise_for_status()
        return response.json()

    def generate_chunk_embeddings(self, hadiths_data: list[dict]) -> list[dict]:
        """
        Generate chunk embeddings for hadith embedding_text and potential_questions.

        For each hadith:
        - 1 chunk for embedding_text (summary for semantic search)
        - Multiple chunks for potential_questions (8-12 questions per hadith)

        Args:
            hadiths_data: List of hadith dictionaries with embedding_text and potential_questions

        Returns:
            List of chunk embedding dictionaries ready for API insertion
        """
        all_chunks = []
        for hadith in hadiths_data:
            hadith_number = hadith.get('hadith_number')
            if not hadith_number:
                continue
            embedding_text = hadith.get('embedding_text', '')
            if embedding_text:
                all_chunks.append({
                    'hadith_number': hadith_number,
                    'chunk_type': 'embedding_text',
                    'chunk_index': 0,
                    'chunk_text': embedding_text,
                })
            for idx, question in enumerate(hadith.get('potential_questions') or []):
                if question:
                    all_chunks.append({
                        'hadith_number': hadith_number,
                        'chunk_type': 'potential_question',
                        'chunk_index': idx,
                        'chunk_text': question,
                    })

        model = self._get_embedding_model()
        embeddings = model.embed_documents([c['chunk_text'] for c in all_chunks])
        for chunk, emb in zip(all_chunks, embeddings):
            chunk['embedding'] = emb

        return all_chunks

    def insert_chunk_embeddings(self, chunks_data: list[dict]) -> dict:
        """
        Bulk insert chunk embeddings to the Metastore API.

        Args:
            chunks_data: List of chunk embedding dictionaries

        Returns:
            API response dictionary
        """
        url = f"{self.metastore_base_url}/hadith-chunk-embeddings/bulk_create/"
        response = requests.post(url, json=chunks_data)
        response.raise_for_status()
        return response.json()

    def load_and_sync(self, file_path: str, generate_embeddings: bool = True) -> dict:
        """
        Complete workflow: load hadiths from file, insert them, and optionally generate chunk embeddings.

        Args:
            file_path: Path to the JSON file containing hadith data
            generate_embeddings: Whether to generate and insert chunk embeddings

        Returns:
            Dictionary with results of all operations
        """
        result = {
            'hadiths': None,
            'chunk_embeddings': None,
            'errors': []
        }

        # Step 1: Load data from file
        hadiths_data = self.load_from_file(file_path)

        # Step 2: Insert hadiths
        try:
            hadiths_result = self.insert_hadiths(hadiths_data)
            result['hadiths'] = hadiths_result
        except requests.RequestException as e:
            result['errors'].append(f"Failed to insert hadiths: {str(e)}")
            return result

        # Step 3: Generate and insert chunk embeddings (optional)
        if generate_embeddings:
            try:
                chunks_data = self.generate_chunk_embeddings(hadiths_data)
                chunks_result = self.insert_chunk_embeddings(chunks_data)
                result['chunk_embeddings'] = chunks_result
            except requests.RequestException as e:
                result['errors'].append(f"Failed to insert chunk embeddings: {str(e)}")
            except Exception as e:
                result['errors'].append(f"Failed to generate chunk embeddings: {str(e)}")

        return result

    def sync_embeddings_only(self, file_path: str) -> dict:
        """
        Generate and sync chunk embeddings for hadiths that already exist in the database.

        Args:
            file_path: Path to the JSON file containing hadith data

        Returns:
            Dictionary with chunk embedding results
        """
        hadiths_data = self.load_from_file(file_path)
        chunks_data = self.generate_chunk_embeddings(hadiths_data)
        return self.insert_chunk_embeddings(chunks_data)
