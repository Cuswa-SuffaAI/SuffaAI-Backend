import os
import tiktoken
from openai import OpenAI
from config import EMBEDDING_MODEL, OPENAI_API_KEY

EMBEDDING_DIMENSIONS = 768
EMBEDDING_MAX_TOKENS = 8191  # text-embedding-3-small context window

_client = None
_tokenizer = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


def _get_tokenizer():
    global _tokenizer
    if _tokenizer is None:
        _tokenizer = tiktoken.get_encoding("cl100k_base")
    return _tokenizer


class EmbeddingGenerator:
    """OpenAI embedding generator. Uses text-embedding-3-small with dimensions=768."""

    def embed_query(self, text: str) -> list[float]:
        client = _get_client()
        response = client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=text,
            dimensions=EMBEDDING_DIMENSIONS,
        )
        return response.data[0].embedding

    def embed_documents(self, texts: list[str], batch_size: int = 512) -> list[list[float]]:
        client = _get_client()
        results = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            response = client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=batch,
                dimensions=EMBEDDING_DIMENSIONS,
            )
            results.extend(item.embedding for item in response.data)
        return results

    def get_embeddings(self):
        """Compatibility shim — returns self since embed_query is defined here."""
        return self

    def get_tokenizer(self):
        """Returns tiktoken encoder for cl100k_base (used by OpenAI embedding models)."""
        return TiktokenWrapper(_get_tokenizer())

    def get_max_seq_length(self) -> int:
        """Returns the max token length for text-embedding-3-small."""
        return EMBEDDING_MAX_TOKENS


class TiktokenWrapper:
    """Wraps tiktoken encoder to match HuggingFace tokenizer interface used in loader services."""

    def __init__(self, enc):
        self._enc = enc

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        return self._enc.encode(text)

    def decode(self, token_ids: list[int], skip_special_tokens: bool = True) -> str:
        return self._enc.decode(token_ids)
