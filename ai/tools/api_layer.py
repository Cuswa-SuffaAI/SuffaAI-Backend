from langchain.tools import tool
from pydantic import BaseModel, Field
import requests

host = "http://qa.face.osos.roaa.tech:8000/api"

class ReportInput(BaseModel):
	date_range: str = Field(description="Date range to query data for (e.g., 'this month').")
	entity: str = Field(description="Entity type such as 'sales', 'tickets', etc.")
	endpoint: str = Field(
        description="Relative API path starting with '/v1/' or '/v2/'. Do not use full URLs. Example: '/v1/reports'."
    )
	method: str = Field(
        description="HTTP method to use. Usually 'GET' or 'POST'."
    )

@tool("query_report", return_direct=True, args_schema=ReportInput)
def query_report(date_range: str, entity: str, endpoint: str, method: str) -> str:
	"""Query entity data for a given date range."""
	# response = requests.get(f"{host}{endpoint}")
	print (f"{entity} data for {date_range} (mocked) with host {host}{endpoint} and method {method}")
	res = requests.request(method, f"{host}{endpoint}")
	return res

analyst_agent_tools = [
	query_report
]