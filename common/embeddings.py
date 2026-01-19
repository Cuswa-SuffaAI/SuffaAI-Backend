from langchain_huggingface import HuggingFaceEmbeddings
from config import EMBEDDING_MODEL

class EmbeddingGenerator:
    _model = None

    def __init__(self):
        if EmbeddingGenerator._model is None:
            EmbeddingGenerator._model = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                encode_kwargs={"normalize_embeddings": True}
            )

    def get_embeddings(self):
        return EmbeddingGenerator._model