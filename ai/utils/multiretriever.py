# MultiRetriever: Birden fazla retriever'dan dokümanları birleştirir
class MultiRetriever:
    def __init__(self, retrievers):
        self.retrievers = retrievers

    def invoke(self, query):
        results = []
        for retriever in self.retrievers:
            docs = retriever.invoke(query)
            results.extend(docs)
        return results