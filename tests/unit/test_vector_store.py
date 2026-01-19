import pytest
from unittest.mock import patch, MagicMock
import common.vectorstore as vectorstore

@pytest.fixture(autouse=True)
def reset_vectorstore_singleton():
    vectorstore._vectorstore = None

def test_add_endpoints_calls_db_add_vector():
    print("\n[TEST] Does add_endpoints call DBService.add_vector correctly?")
    endpoints = [
        {"path": "/test", "method": "GET", "description": "desc", "parameters": {}, "responses": {}}
    ]
    with patch("common.vectorstore.DBService") as MockDB:
        mock_db = MockDB.return_value
        vectorstore.add_endpoints(endpoints)
        mock_db.add_vector.assert_called_once_with(
            "api_endpoints",
            {
                "path": "/test",
                "method": "GET",
                "summary": "desc",
                "parameters": "{}",
                "responses": "{}"
            },
            "/test GET desc"
        )
        print("[OK] add_vector was called with the correct parameters.")

def test_add_guide_chunks_calls_db_add_vector():
    print("\n[TEST] Does add_guide_chunks call DBService.add_vector correctly?")
    chunks = [
        {"text": "chunk content", "metadata": {"source_path": "file.md", "url": ""}}
    ]
    with patch("common.vectorstore.DBService") as MockDB:
        mock_db = MockDB.return_value
        vectorstore.add_guide_chunks(chunks)
        mock_db.add_vector.assert_called_once_with(
            "docs_chunks",
            {
                "source": "file.md",
                "url": "",
                "texts": "chunk content",
                "metadatas": '{"source_path": "file.md", "url": ""}'
            },
            "chunk content"
        )
        print("[OK] add_vector was called with the correct parameters.")

def test_search_calls_get_retriever_and_get_relevant_documents():
    print("\n[TEST] Does search call get_retriever and get_relevant_documents correctly?")
    with patch("common.vectorstore.DBService") as MockDB:
        mock_db = MockDB.return_value
        mock_retriever = MagicMock()
        mock_db.get_langchain_retriever.return_value = mock_retriever
        mock_retriever.get_relevant_documents.return_value = ["doc1", "doc2"]

        result = vectorstore.search("test query", k=2, collection="api_endpoints")
        mock_db.get_langchain_retriever.assert_called_once_with(collection_name="api_endpoints", top_k=2)
        mock_retriever.get_relevant_documents.assert_called_once_with("test query")
        print(f"[OK] search result: {result}")
        assert result == ["doc1", "doc2"]
