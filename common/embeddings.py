from langchain_huggingface import HuggingFaceEmbeddings
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL


class EmbeddingGenerator:
    _model = None
    _sentence_transformer = None

    def __init__(self):
        if EmbeddingGenerator._model is None:
            EmbeddingGenerator._model = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                encode_kwargs={"normalize_embeddings": True}
            )
            # Load the underlying SentenceTransformer for tokenizer access
            EmbeddingGenerator._sentence_transformer = SentenceTransformer(EMBEDDING_MODEL)

    def get_embeddings(self):
        return EmbeddingGenerator._model

    def get_tokenizer(self):
        """Get the tokenizer used by the embedding model."""
        return EmbeddingGenerator._sentence_transformer.tokenizer

    def get_max_seq_length(self) -> int:
        """Get the max sequence length of the embedding model."""
        return EmbeddingGenerator._sentence_transformer.max_seq_length