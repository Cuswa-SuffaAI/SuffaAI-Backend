"""
Service module for fetching and processing API specifications.
"""
import logging
from flask import json
import requests
import urllib3
from typing import Dict, List, Optional
from config import API_URL
from common.parsers.base_parser import ParserBase

# Configure logging
logger = logging.getLogger(__name__)

# Disable SSL verification warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class ApiParser(ParserBase):
    """Parser class for handling API specification operations."""
    
    def __init__(self, api_url: str = API_URL):
        super().__init__(collection_name="api_endpoints")
        self.api_url = api_url
        logger.info(f"ApiParser initialized with api_url: {self.api_url}")
    
    def get_api_spec(self) -> Optional[Dict]:
        logger.info(f"Fetching API spec from {self.api_url}")
        try:
            response = requests.get(self.api_url, verify=False)
            response.raise_for_status()
            logger.info("API spec fetched successfully")
            logger.debug(f"API spec content (first 500 chars): {str(response.text)[:500]}")
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching API spec: {e}")
            return None
    
    def extract_endpoints(self, api_spec: Dict) -> List[Dict]:
        logger.info("Extracting endpoints from API spec...")
        endpoints = []
        paths = api_spec.get('paths', {})
        logger.debug(f"Found {len(paths)} paths in API spec.")
        
        for path, methods in paths.items():
            for method, details in methods.items():
                description = details.get('description', '')
                if not description:
                    description = details.get('summary', 'No description available')
                logger.debug(f"Extracted endpoint: {path} [{method.upper()}] - {description}")
                endpoints.append({
                    'path': path,
                    'method': method.upper(),
                    'description': description
                })
        
        logger.info(f"Total endpoints extracted: {len(endpoints)}")
        return endpoints 

    def fetch_and_store_endpoints(self):
        logger.info("Starting fetch_and_store_endpoints process...")
        api_spec = self.get_api_spec()
        if not api_spec:
            logger.error("OpenAPI spec alınamadı. fetch_and_store_endpoints sonlandırıldı.")
            raise RuntimeError("OpenAPI spec alınamadı.")
        endpoints = self.extract_endpoints(api_spec)
        self.add_endpoints(endpoints)
        return endpoints
    
    def add_endpoints(self, endpoints):
        logger.info(f"Adding {len(endpoints)} endpoints to the vector store...")
        for ep in endpoints:
            data = {
                "path": ep.get("path"),
                "method": ep.get("method"),
                "summary": ep.get("description") or ep.get("summary") or "",
                "parameters": json.dumps(ep.get("parameters") or {}),
                "responses": json.dumps(ep.get("responses") or {})
            }
            text_for_embedding = f"{data['path']} {data['method']} {data['summary']}"
            logger.debug(f"Adding endpoint to vector store: {text_for_embedding}")
            self.db_service.add_vector(text_for_embedding, data)
            logger.info(f"Endpoint added: {data['path']} [{data['method']}]")
        logger.info("All endpoints successfully added to the vector store.")

    def clear_endpoints(self):
        logger.info("Clearing all entries in the api_endpoints collection...")
        self.db_service.clear_collection()
        logger.info("api_endpoints collection cleared.")