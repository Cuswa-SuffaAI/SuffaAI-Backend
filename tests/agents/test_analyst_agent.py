import pytest
import sys, os
import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from ai.vector_store.chroma_loader import ChromaLoader
from common.embeddings import EmbeddingGenerator
from ai.agents.analyst_agent import AnalystAgent

from langchain_openai import ChatOpenAI
from config import OPENAI_API_KEY, OPENAI_DEFAULT_CHAT_MODEL

@pytest.fixture
def agent_with_context():
	llm = ChatOpenAI(api_key=OPENAI_API_KEY, model=OPENAI_DEFAULT_CHAT_MODEL)
	
	generator = EmbeddingGenerator()
	# TODO to be changed after pgvector
	store = ChromaLoader(generator.get_embeddings())
	
	retriever = store.get_retriever()
	return AnalystAgent(llm, retriever)

@pytest.fixture
def mock_all_requests(monkeypatch):
    def mock_request(method, url, *args, **kwargs):
        print(f"Intercepted {method.upper()} request to {url}")

        class MockResponse:
            def __init__(self, json_data, text_data=None):
                self._json_data = json_data
                self._text_data = text_data or str(json_data)

            def json(self):
                return self._json_data

            @property
            def text(self):
                return self._text_data

            @property
            def status_code(self):
                return 200

            def raise_for_status(self):
                pass

        if url.endswith("/v1/reports"):
            return MockResponse([
                {
                    "id": "sales-report-id",
                    "name": "Sales Report",
                    "description": "Monthly sales report for the company",
                    "createdAt": "2024-12-01T00:00:00Z",
                    "type": "summary"
                },
                {
                    "id": "inventory-report-id",
                    "name": "Inventory Report",
                    "description": "Warehouse inventory status",
                    "createdAt": "2024-12-02T00:00:00Z",
                    "type": "detail"
                }
            ])
        elif "/v1/reports/sales-report-id/entries/count" in url:
            return MockResponse({"count": 42})
        elif "/v1/reports/sales-report-id/entries" in url:
            return MockResponse([
                {
                    "id": "entry-1",
                    "date": "2025-06-01",
                    "customer": "ACME Corp",
                    "amount": 12000.5,
                    "region": "EMEA"
                },
                {
                    "id": "entry-2",
                    "date": "2025-06-02",
                    "customer": "Globex Inc",
                    "amount": 8340.0,
                    "region": "Americas"
                },
                {
                    "id": "entry-3",
                    "date": "2025-06-10",
                    "customer": "Initech",
                    "amount": 14950.75,
                    "region": "APAC"
                }
            ])
        else:
            return MockResponse({"message": "Unhandled mock route"})

    monkeypatch.setattr(requests, "request", mock_request)
    monkeypatch.setattr(requests, "get", lambda url, *a, **kw: mock_request("GET", url, *a, **kw))
    monkeypatch.setattr(requests, "post", lambda url, *a, **kw: mock_request("POST", url, *a, **kw))
    monkeypatch.setattr(requests, "put", lambda url, *a, **kw: mock_request("PUT", url, *a, **kw))
    monkeypatch.setattr(requests, "delete", lambda url, *a, **kw: mock_request("DELETE", url, *a, **kw))
    monkeypatch.setattr(requests, "patch", lambda url, *a, **kw: mock_request("PATCH", url, *a, **kw))

def test_handle_returns_summary(agent_with_context, mock_all_requests):
	response = agent_with_context.handle("Give me a report on sales this month. summarize the results.")
	print ("response", response)
	# Actual response:
	''' Action: api_planner
	Action Input: I need to find the right API calls to generate a report on sales for this month and summarize the results.
	Observation: 1. The user query can be resolved using the API endpoints provided, as it involves retrieving information to generate a report on sales.

	2. Here is a step-by-step plan of API calls:

	1. `GET /v1/reports` - This call will retrieve a list of all reports defined in the system. The user can analyze available reports related to sales.

	2. After retrieving the list of reports, we need to identify the relevant report on sales. Assuming the user knows which report they want, we can proceed to the next step. Otherwise, additional context may be required to identify the correct report.

	3. `GET /v1/reports/{id}` - Use this call to get the detailed information about the specific sales report identified in the previous step. Replace `{id}` with the specific report ID for sales.

	4. `GET /v1/reports/{id}/entries` - Execute the selected report to return the results as DataEntry[]. This call will provide the sales data for the month.

	5. Finally, summarize the results based on the response received from the report entries.

	This plan assumes that the user will know which sales report to request; if more specific identification of the report is needed, further steps may be required to refine that selection. 
	'''
	# And then it proceeds to do the API calls and returns a summary of the sales report.
	
	assert "Insight about" in response 
