import json
import re

def openapi_to_tools(openapi_json, methods=None):
    """
    openapi_json: OpenAPI sözlüğü
    methods: ['get', 'post', ...] gibi bir liste verilebilir. None ise tüm metodlar alınır.
    """
    tools = []
    paths = openapi_json.get("paths", {})
    for path, path_methods in paths.items():
        for method, details in path_methods.items():
            if methods is not None and method.lower() not in [m.lower() for m in methods]:
                continue
            raw_name = f"{method}_{path.replace('/', '_').strip('_')}"
            # OpenAI tool name must match ^[a-zA-Z0-9_-]+$
            name = re.sub(r'[^a-zA-Z0-9_-]', '_', raw_name)
            MAX_TOOL_NAME_LEN = 64
            if len(name) > MAX_TOOL_NAME_LEN:
                name = name[:MAX_TOOL_NAME_LEN]
            description = details.get("description", "")
            if not description:
                description = details.get("summary", "")
            parameters = {"type": "object", "properties": {}}
            # Path ve query parametreleri
            for param in details.get("parameters", []):
                param_name = param["name"]
                param_type = param.get("schema", {}).get("type", "string")
                parameters["properties"][param_name] = {"type": param_type}
            # Request body parametreleri
            if "requestBody" in details:
                schema = (
                    details["requestBody"]
                    .get("content", {})
                    .get("application/json", {})
                    .get("schema", {})
                )
                if schema.get("type") == "object":
                    for k, v in schema.get("properties", {}).items():
                        parameters["properties"][k] = v
                elif schema.get("type") == "array":
                    parameters["properties"]["items"] = schema.get("items", {})
                else:
                    parameters["properties"]["body"] = schema
            # Array property fix (doğru yerde)
            for prop in parameters["properties"].values():
                if prop.get("type") == "array" and "items" not in prop:
                    prop["items"] = {"type": "string"}
            tool = {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": parameters
                }
            }
            tools.append(tool)
    return tools