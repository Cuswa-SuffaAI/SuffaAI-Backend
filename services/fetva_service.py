import json
import requests
from typing import Optional
from common.embeddings import EmbeddingGenerator


class FetvaLoader:
    """
    Service class for loading fetva questions from JSON files and syncing them
    with the Django Metastore API.

    Handles:
    - Reading fetva data from JSON (Turkish field names: soru, cevap, sayfa, alan, paraphrase_sorular)
    - Mapping Turkish field names to English for Metastore API
    - Bulk inserting questions via API
    - Generating embeddings for question and paraphrase_question chunks
    - Bulk inserting chunk embeddings via API
    """

    def __init__(self, metastore_base_url: str):
        """
        Initialize FetvaLoader with metastore API URL.

        Args:
            metastore_base_url: Base URL for Django Metastore API (e.g., "http://localhost:7000/api")
        """
        self.metastore_base_url = metastore_base_url.rstrip('/')
        self.embedding_generator = None

    def _get_embedding_model(self):
        """Lazy load embedding model."""
        if self.embedding_generator is None:
            self.embedding_generator = EmbeddingGenerator().get_embeddings()
        return self.embedding_generator

    def _generate_embedding(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        model = self._get_embedding_model()
        return model.embed_query(text)

    def _map_fields(self, item: dict) -> dict:
        """
        Map raw JSON Turkish field names to Metastore API English field names.

        Raw format:  id, soru, cevap, sayfa, alan, paraphrase_sorular
        API format:  id, question, answer, page, subject, paraphrase_questions
        """
        return {
            'id': item.get('id'),
            'question': item.get('soru'),
            'answer': item.get('cevap'),
            'page': item.get('sayfa'),
            'subject': item.get('alan'),
            'paraphrase_questions': item.get('paraphrase_sorular', []),
        }

    def _generate_question_chunk(self, item: dict) -> dict | None:
        """
        Generate embedding for the original question field.

        Args:
            item: Raw fetva dictionary

        Returns:
            Chunk embedding dictionary or None
        """
        fetva_id = item.get('id')
        question = item.get('soru')

        if not fetva_id or not question:
            return None

        embedding = self._generate_embedding(question)
        return {
            'fetva_id': fetva_id,
            'chunk_type': 'question',
            'chunk_index': 0,
            'chunk_text': question,
            'embedding': embedding,
        }

    def _generate_paraphrase_chunks(self, item: dict) -> list[dict]:
        """
        Generate embeddings for each paraphrase question.

        Args:
            item: Raw fetva dictionary

        Returns:
            List of chunk embedding dictionaries
        """
        fetva_id = item.get('id')
        paraphrases = item.get('paraphrase_sorular', [])

        if not fetva_id or not paraphrases:
            return []

        chunks = []
        for idx, question in enumerate(paraphrases):
            if not question:
                continue
            embedding = self._generate_embedding(question)
            chunks.append({
                'fetva_id': fetva_id,
                'chunk_type': 'paraphrase_question',
                'chunk_index': idx,
                'chunk_text': question,
                'embedding': embedding,
            })

        return chunks

    def load_from_file(self, file_path: str) -> list[dict]:
        """
        Load fetva data from a JSON file.

        Args:
            file_path: Path to fetva JSON file

        Returns:
            List of fetva dictionaries (raw Turkish field names)
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def insert_questions(self, fetva_data: list[dict]) -> dict:
        """
        Bulk insert fetva questions to the Metastore API.
        Maps Turkish field names to English before sending.

        Args:
            fetva_data: List of raw fetva dictionaries

        Returns:
            API response dictionary
        """
        mapped = [self._map_fields(item) for item in fetva_data]
        url = f"{self.metastore_base_url}/fetva-questions/bulk_create/"
        response = requests.post(url, json=mapped)
        response.raise_for_status()
        return response.json()

    def generate_chunk_embeddings(self, fetva_data: list[dict]) -> list[dict]:
        """
        Generate chunk embeddings for fetva questions.

        For each fetva:
        - 1 chunk for the original question
        - N chunks for paraphrase_questions

        Args:
            fetva_data: List of raw fetva dictionaries

        Returns:
            List of chunk embedding dictionaries ready for API insertion
        """
        all_chunks = []
        for item in fetva_data:
            fetva_id = item.get('id')
            if not fetva_id:
                continue

            question = item.get('soru', '')
            if question:
                all_chunks.append({
                    'fetva_id': fetva_id,
                    'chunk_type': 'question',
                    'chunk_index': 0,
                    'chunk_text': question,
                })

            for idx, pq in enumerate(item.get('paraphrase_sorular') or []):
                if pq:
                    all_chunks.append({
                        'fetva_id': fetva_id,
                        'chunk_type': 'paraphrase_question',
                        'chunk_index': idx,
                        'chunk_text': pq,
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
        url = f"{self.metastore_base_url}/fetva-chunk-embeddings/bulk_create/"
        response = requests.post(url, json=chunks_data)
        response.raise_for_status()
        return response.json()

    def load_and_sync(self, file_path: str, generate_embeddings: bool = True) -> dict:
        """
        Complete workflow: load questions from file, insert them,
        and optionally generate chunk embeddings.

        Args:
            file_path: Path to fetva JSON file
            generate_embeddings: Whether to generate and insert chunk embeddings

        Returns:
            Dictionary with results of all operations
        """
        result = {
            'questions': None,
            'chunk_embeddings': None,
            'errors': []
        }

        fetva_data = self.load_from_file(file_path)
        print(f"Loaded {len(fetva_data)} fetva questions from {file_path}")

        try:
            questions_result = self.insert_questions(fetva_data)
            result['questions'] = questions_result
            print(f"Inserted questions: {questions_result}")
        except requests.RequestException as e:
            result['errors'].append(f"Failed to insert questions: {str(e)}")
            return result

        if generate_embeddings:
            try:
                print("Generating chunk embeddings...")
                chunks_data = self.generate_chunk_embeddings(fetva_data)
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
        Generate and sync chunk embeddings for questions that already exist in the database.

        Args:
            file_path: Path to fetva JSON file

        Returns:
            Dictionary with chunk embedding results
        """
        fetva_data = self.load_from_file(file_path)
        print(f"Loaded {len(fetva_data)} questions, generating embeddings...")
        chunks_data = self.generate_chunk_embeddings(fetva_data)
        print(f"Generated {len(chunks_data)} chunks, inserting...")
        return self.insert_chunk_embeddings(chunks_data)
