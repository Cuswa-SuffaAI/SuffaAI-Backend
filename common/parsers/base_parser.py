from common.db_service import DBService
from config import TOP_K

class ParserBase:
    def __init__(self, collection_name="default_collection"):
        self.db_service = DBService(collection_name=collection_name)

    def search(self, query: str, k: int = TOP_K):
        """
        Vector similarity search in the collection for the given query.
        Returns a list of LangChain Document objects sorted by similarity.
        """
        retriever = self.db_service.get_langchain_retriever(top_k=k)
        return retriever.get_relevant_documents(query)
    