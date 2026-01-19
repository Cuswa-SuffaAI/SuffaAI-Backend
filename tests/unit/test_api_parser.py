import pytest
from unittest.mock import patch, MagicMock
from common.parsers.api_parser import ApiParser
from config import API_URL
import requests

def test_get_api_spec_success():
    mock_response = MagicMock()
    mock_response.json.return_value = {"paths": {}}
    mock_response.raise_for_status.return_value = None

    with patch("common.parsers.api_parser.requests.get", return_value=mock_response) as mock_get:
        service = ApiParser()
        result = service.get_api_spec()
        assert result == {"paths": {}}
        mock_get.assert_called_once_with(API_URL, verify=False)

def test_get_api_spec_failure():
    with patch("common.parsers.api_parser.requests.get", 
               side_effect=requests.exceptions.RequestException("Network error")):
        service = ApiParser()
        result = service.get_api_spec()
        assert result is None

def test_extract_endpoints():
    api_spec = {
        "paths": {
            "/test": {
                "get": {
                    "description": "Test endpoint"
                },
                "post": {
                    "summary": "Create test"
                }
            }
        }
    }
    service = ApiParser()
    endpoints = service.extract_endpoints(api_spec)
    assert endpoints == [
        {"path": "/test", "method": "GET", "description": "Test endpoint"},
        {"path": "/test", "method": "POST", "description": "Create test"}
    ]