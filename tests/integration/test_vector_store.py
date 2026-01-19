import pytest
from common.vectorstore import fetch_and_store_endpoints, fetch_and_store_guide_chunks, search

def test_vectorstore_endpoints_integration():
    print("\n[TEST] Adding endpoints with fetch_and_store_endpoints (API_URL will be taken from config)")
    endpoints = fetch_and_store_endpoints()  # api_url parameter not provided, API_URL from config will be used
    print(f"[OK] Number of endpoints added: {len(endpoints)}")
    assert endpoints and len(endpoints) > 0

    query = "list users"
    results = search(query, k=3, collection="api_endpoints")
    print(f"[OK] Search result (api_endpoints): {results}")
    assert isinstance(results, list)

def test_vectorstore_guide_chunks_integration():
    print("\n[TEST] Adding guide chunks with fetch_and_store_guide_chunks (DOCS_ROOT will be taken from config)")
    chunks = fetch_and_store_guide_chunks()  # docs_folder parameter not provided, DOCS_ROOT from config will be used
    print(f"[OK] Number of chunks added: {len(chunks)}")
    assert chunks and len(chunks) > 0

    query = "test guide"
    results = search(query, k=2, collection="docs_chunks")
    print(f"[OK] Search result (docs_chunks): {results}")
    assert isinstance(results, list)
