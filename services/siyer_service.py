import json
import requests
from typing import Optional
from common.embeddings import EmbeddingGenerator


class SiyerEmbeddingConfig:
    """Configuration for embedding generation."""

    def __init__(
        self,
        chunk_size_tokens: int = 256,
        chunk_overlap_tokens: int = 50
    ):
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens

        embedding_gen = EmbeddingGenerator()
        self.tokenizer = embedding_gen.get_tokenizer()
        model_max = embedding_gen.get_max_seq_length()

        self.safe_max = model_max - 10
        self.effective_chunk_size = min(chunk_size_tokens, self.safe_max)
        self.effective_overlap = min(chunk_overlap_tokens, self.effective_chunk_size // 4)


class SiyerLoader:
    """
    Service class for loading siyer sections from JSON files and syncing them
    with the Django Metastore API.

    Handles:
    - Reading siyer metadata from all_metadata.json
    - Bulk inserting sections via API
    - Generating embeddings for summary, potential_questions, and query_intents
    - Bulk inserting chunk embeddings via API
    """

    def __init__(self, metastore_base_url: str, embedding_config: Optional[SiyerEmbeddingConfig] = None):
        """
        Initialize SiyerLoader with metastore API URL.

        Args:
            metastore_base_url: Base URL for Django Metastore API (e.g., "http://localhost:8000/api")
            embedding_config: Optional embedding configuration
        """
        self.metastore_base_url = metastore_base_url.rstrip('/')
        self.embedding_generator = None
        self.embedding_config = embedding_config or SiyerEmbeddingConfig()

    def _get_embedding_model(self):
        """Lazy load embedding model."""
        if self.embedding_generator is None:
            self.embedding_generator = EmbeddingGenerator().get_embeddings()
        return self.embedding_generator

    def _generate_embedding(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        model = self._get_embedding_model()
        return model.embed_query(text)

    def _generate_summary_chunk(self, section: dict) -> dict | None:
        """
        Generate embedding for the section's summary_short field.

        Args:
            section: Section dictionary from gpt_metadata.json

        Returns:
            Chunk embedding dictionary or None
        """
        content_info = section.get('content_information', {})
        summary = content_info.get('summary_short', '')
        section_id = section.get('id')

        if not summary or not section_id:
            return None

        embedding = self._generate_embedding(summary)
        return {
            'section_id': section_id,
            'chunk_type': 'summary',
            'chunk_index': 0,
            'chunk_text': summary,
            'embedding': embedding
        }

    def _generate_question_chunks(self, section: dict) -> list[dict]:
        """
        Generate embeddings for each potential question.

        Args:
            section: Section dictionary from gpt_metadata.json

        Returns:
            List of chunk embedding dictionaries
        """
        questions = section.get('potential_questions', [])
        section_id = section.get('id')

        if not questions or not section_id:
            return []

        chunk_embeddings = []
        for idx, question in enumerate(questions):
            if not question:
                continue
            embedding = self._generate_embedding(question)
            chunk_embeddings.append({
                'section_id': section_id,
                'chunk_type': 'potential_question',
                'chunk_index': idx,
                'chunk_text': question,
                'embedding': embedding
            })

        return chunk_embeddings

    def _generate_intent_chunks(self, section: dict) -> list[dict]:
        """
        Generate embeddings for each query intent keyword/phrase.

        Args:
            section: Section dictionary from gpt_metadata.json

        Returns:
            List of chunk embedding dictionaries
        """
        retrieval_hints = section.get('retrieval_hints', {})
        intents = retrieval_hints.get('query_intents', [])
        section_id = section.get('id')

        if not intents or not section_id:
            return []

        chunk_embeddings = []
        for idx, intent in enumerate(intents):
            if not intent:
                continue
            embedding = self._generate_embedding(intent)
            chunk_embeddings.append({
                'section_id': section_id,
                'chunk_type': 'query_intent',
                'chunk_index': idx,
                'chunk_text': intent,
                'embedding': embedding
            })

        return chunk_embeddings

    def load_from_file(self, file_path: str) -> list[dict]:
        """
        Load siyer metadata from a JSON file.

        Args:
            file_path: Path to all_metadata.json

        Returns:
            List of section metadata dictionaries
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def insert_sections(self, sections_data: list[dict]) -> dict:
        """
        Bulk insert siyer sections to the Metastore API.

        Args:
            sections_data: List of section dictionaries (gpt_metadata.json format)

        Returns:
            API response dictionary
        """
        url = f"{self.metastore_base_url}/siyer-sections/bulk_create/"
        response = requests.post(url, json=sections_data)
        response.raise_for_status()
        return response.json()

    def generate_chunk_embeddings(self, sections_data: list[dict]) -> list[dict]:
        """
        Generate chunk embeddings for siyer sections.

        For each section:
        - 1 chunk for summary_short
        - 10 chunks for potential_questions
        - N chunks for query_intents

        Args:
            sections_data: List of section dictionaries

        Returns:
            List of chunk embedding dictionaries ready for API insertion
        """
        all_chunks = []
        for section in sections_data:
            section_id = section.get('id')
            if not section_id:
                continue

            content_info = section.get('content_information', {})
            summary = content_info.get('summary_short', '')
            if summary:
                all_chunks.append({
                    'section_id': section_id,
                    'chunk_type': 'summary',
                    'chunk_index': 0,
                    'chunk_text': summary,
                })

            for idx, question in enumerate(section.get('potential_questions') or []):
                if question:
                    all_chunks.append({
                        'section_id': section_id,
                        'chunk_type': 'potential_question',
                        'chunk_index': idx,
                        'chunk_text': question,
                    })

            retrieval_hints = section.get('retrieval_hints', {})
            for idx, intent in enumerate(retrieval_hints.get('query_intents') or []):
                if intent:
                    all_chunks.append({
                        'section_id': section_id,
                        'chunk_type': 'query_intent',
                        'chunk_index': idx,
                        'chunk_text': intent,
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
        url = f"{self.metastore_base_url}/siyer-chunk-embeddings/bulk_create/"
        response = requests.post(url, json=chunks_data)
        response.raise_for_status()
        return response.json()

    def load_and_sync(self, file_path: str, generate_embeddings: bool = True) -> dict:
        """
        Complete workflow: load sections from file, insert them,
        and optionally generate chunk embeddings.

        Args:
            file_path: Path to all_metadata.json
            generate_embeddings: Whether to generate and insert chunk embeddings

        Returns:
            Dictionary with results of all operations
        """
        result = {
            'sections': None,
            'chunk_embeddings': None,
            'errors': []
        }

        # Step 1: Load data from file
        sections_data = self.load_from_file(file_path)
        print(f"Loaded {len(sections_data)} sections from {file_path}")

        # Step 2: Insert sections
        try:
            sections_result = self.insert_sections(sections_data)
            result['sections'] = sections_result
            print(f"Inserted sections: {sections_result}")
        except requests.RequestException as e:
            result['errors'].append(f"Failed to insert sections: {str(e)}")
            return result

        # Step 3: Generate and insert chunk embeddings (optional)
        if generate_embeddings:
            try:
                print("Generating chunk embeddings...")
                chunks_data = self.generate_chunk_embeddings(sections_data)
                print(f"Generated {len(chunks_data)} chunks, inserting...")
                chunks_result = self.insert_chunk_embeddings(chunks_data)
                result['chunk_embeddings'] = chunks_result
                print(f"Inserted chunk embeddings: {chunks_result}")
            except requests.RequestException as e:
                result['errors'].append(f"Failed to insert chunk embeddings: {str(e)}")
            except Exception as e:
                result['errors'].append(f"Failed to generate chunk embeddings: {str(e)}")

        return result

    def sync_embeddings_only(self, file_path: str) -> dict:
        """
        Generate and sync chunk embeddings for sections that already exist in the database.

        Args:
            file_path: Path to all_metadata.json

        Returns:
            Dictionary with chunk embedding results
        """
        sections_data = self.load_from_file(file_path)
        print(f"Loaded {len(sections_data)} sections, generating embeddings...")
        chunks_data = self.generate_chunk_embeddings(sections_data)
        print(f"Generated {len(chunks_data)} chunks, inserting...")
        return self.insert_chunk_embeddings(chunks_data)
