import json
import os
from pathlib import Path

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")

with open(CONFIG_PATH, "r") as f:
	config = json.load(f)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_DEFAULT_CHAT_MODEL = config["openai"]["default_chat_model"]
EMBEDDING_MODEL = config["openai"]["embedding_model"]
DB_CONFIG = config["database"]
API_URL = config["parsers"]["api_url"]  

API_LAYER_URL = config["resources"]["api"]["base"]
API_LAYER_SPECS_URL = config["resources"]["api"]["specs"]
API_LAYER_SERVER_URL = config["resources"]["api"]["server"]
METASTORE_API_URL = config["resources"]["metastore"]["api_url"]

AI_PROVIDERS = config.get("ai_providers", [])
CHAT_MODELS = [
	{
		"id": model_id,
		"name": model_cfg.get("name", model_id),
		"display_name": model_cfg.get("display_name", model_id),
		"provider": provider
	}
	for provider in config.get("ai_providers", [])
	for model_id, model_cfg in config.get(provider, {}).get("models", {}).items()
]

# Load agents configuration
AGENTS = config.get("agents", [])

# TODO pgvector to be added and used
VECTOR_STORE_CONFIG = config.get("vector_store", {})

# --- End User Guide Agent Configs ---

# --- Paths ---
DOCS_ROOT = Path("/backend/docs")#Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs")))

# --- Chunking ---
CHUNK_SIZE_TOKENS = 1000  # number of tokens per chunk
CHUNK_OVERLAP_TOKENS = 150  # overlap to preserve context across chunks
TOP_K = int(os.getenv("TOP_K", 6))



TOOLS = [
	{
		"type": "function",
		"function": {
			"name": "get_weather",
			"description": "Get the current weather for a city",
			"parameters": {
				"type": "object",
				"properties": {
					"city": {
						"type": "string",
						"description": "City name"},
					"format": {
						"type": "string",
						"enum": ["celsius", "fahrenheit"],
						"description": "The temperature unit to use. Infer this from the users location.",
					},
				},
				"required": ["city"],
			},
		},
	},
	{
		"type": "function",
		"function": {
			"name": "calculate_vat",
			"description": "Calculate VAT for an amount",
			"parameters": {
				"type": "object",
				"properties": {
					"amount": {"type": "number", "description": "Amount before tax"},
					"rate": {"type": "number", "description": "VAT rate"},
				},
				"required": ["amount", "rate"],
			},
		},
	},
	],

TOOLS_2 = [
	{
		"type": "function",
		"function": {
			"name": "list_entities",
			"description": "List all entities in the system",
			"parameters": {
				"type": "object",
				"properties": {					
				},
				"required": [],
			},
		},
	},
	{
		"type": "function",
		"function": {
			"name": "list_fields",
			"description": "List all fields for a specific entity",
			"parameters": {
				"type": "object",
				"properties": {
					"entity_id": {"type": "number", "description": "ID of the entity to list fields for"}
				},
				"required": ["entity_id"],
			},
		},
	},
]