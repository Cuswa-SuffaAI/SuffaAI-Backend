import json
import requests
from typing import Optional
from transformers import AutoTokenizer
from common.embeddings import EmbeddingGenerator
from config import EMBEDDING_MODEL


class HadithEmbeddingConfig:
    """Configuration for embedding generation with chunking."""

    def __init__(
        self,
        chunk_size_tokens: int = 256,
        chunk_overlap_tokens: int = 50,
        model_name: str = EMBEDDING_MODEL
    ):
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self.model_name = model_name

        # Initialize tokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)

        # Calculate safe limits based on model
        model_max = getattr(self.tokenizer, 'model_max_length', 512)
        self.safe_max = min(model_max - 32, 480)  # Leave margin for special tokens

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

    def _generate_chunk_embeddings(self, text: str, hadith_number: int, language: str) -> list[dict]:
        """
        Generate embeddings for each chunk of text.

        Args:
            text: Input text
            hadith_number: Hadith number for reference
            language: 'turkish' or 'arabic'

        Returns:
            List of chunk embedding dictionaries ready for API insertion
        """
        model = self._get_embedding_model()
        chunks = self._split_text_by_tokens(text)

        chunk_embeddings = []
        for idx, chunk_text in enumerate(chunks):
            embedding = model.embed_query(chunk_text)
            chunk_embeddings.append({
                'hadith_number': hadith_number,
                'chunk_index': idx,
                'chunk_text': chunk_text,
                'language': language,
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
        Generate chunk embeddings for hadith texts.
        Each text is split into overlapping chunks, and each chunk gets its own embedding.

        Args:
            hadiths_data: List of hadith dictionaries

        Returns:
            List of chunk embedding dictionaries ready for API insertion
        """
        all_chunks = []

        for hadith in hadiths_data:
            hadith_number = hadith.get('hadith_number')
            turkish_text = hadith.get('hadith_text_turkish', '')
            arabic_text = hadith.get('hadith_text_arabic', '')

            if turkish_text:
                turkish_chunks = self._generate_chunk_embeddings(
                    text=turkish_text,
                    hadith_number=hadith_number,
                    language='turkish'
                )
                all_chunks.extend(turkish_chunks)

            if arabic_text:
                arabic_chunks = self._generate_chunk_embeddings(
                    text=arabic_text,
                    hadith_number=hadith_number,
                    language='arabic'
                )
                all_chunks.extend(arabic_chunks)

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
