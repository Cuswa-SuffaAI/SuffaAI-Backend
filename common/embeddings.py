import torch
from langchain_huggingface import HuggingFaceEmbeddings
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL


def get_device() -> str:
    """Detect available device: cuda, mps, or cpu."""
    if torch.cuda.is_available():
        return "cuda"
    elif torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class EmbeddingGenerator:
    _model = None
    _sentence_transformer = None
    _device = None

    def __init__(self):
        if EmbeddingGenerator._model is None:
            EmbeddingGenerator._device = get_device()
            EmbeddingGenerator._model = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                model_kwargs={"device": EmbeddingGenerator._device},
                encode_kwargs={"normalize_embeddings": True}
            )
            # Load the underlying SentenceTransformer for tokenizer access
            EmbeddingGenerator._sentence_transformer = SentenceTransformer(
                EMBEDDING_MODEL,
                device=EmbeddingGenerator._device
            )

    def get_embeddings(self):
        return EmbeddingGenerator._model

    def get_tokenizer(self):
        """Get the tokenizer used by the embedding model."""
        return EmbeddingGenerator._sentence_transformer.tokenizer

    def get_max_seq_length(self) -> int:
        """Get the max sequence length of the embedding model."""
        return EmbeddingGenerator._sentence_transformer.max_seq_length