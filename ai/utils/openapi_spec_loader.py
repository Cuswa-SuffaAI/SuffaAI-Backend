import os, sys, json
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from config import API_LAYER_SPECS_URL

import urllib.request
from langchain_community.agent_toolkits.openapi.spec import reduce_openapi_spec
from langchain_community.tools.openapi.utils.openapi_utils import OpenAPISpec

class OpenAPISpecLoader:
    def __init__(self, spec_url: str=None):
        self.spec_url = spec_url or API_LAYER_SPECS_URL

    def load_spec(self) -> OpenAPISpec:
        with urllib.request.urlopen(self.spec_url) as response:
            raw_bytes = response.read()
            spec_dict = json.loads(raw_bytes.decode("utf-8"))
            reduced_spec = reduce_openapi_spec(spec_dict)
            return reduced_spec