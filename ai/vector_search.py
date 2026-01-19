class VectorSearchPipeline:
    def __init__(self, store):
        self.store = store

    def run(self, query, k=3):
        docs = self.store.similarity_search(query, k=k)
        serialized = [
            {"content": doc.page_content, "metadata": doc.metadata}
            for doc in docs
        ]

        return serialized
