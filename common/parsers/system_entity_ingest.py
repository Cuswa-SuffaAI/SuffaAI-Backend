import requests
from common.parsers.base_parser import ParserBase
#TODO: get API_URL from config
#from config import API_URL

API_URL = "http://localhost:5001"  # Replace with actual API URL

class SystemEntityParser(ParserBase):
    def __init__(self):
        super().__init__(collection_name="system_entities")

    def parse_and_store_entities(self, entities_json):
        for entity in entities_json:
            name = entity.get("name")
            description = entity.get("description", "")
            metadata = entity
            self.db_service.add_vector(
                text=name,
                metadata={
                    "name": name,
                    "description": description,
                    "metadata": metadata
                }
            )

class SystemFieldParser(ParserBase):
    def __init__(self):
        super().__init__(collection_name="system_fields")

    def parse_and_store_fields(self, fields_json, entity_id):
        for field in fields_json:
            name = field.get("name")
            type_ = field.get("type")
            options = field.get("options", {})
            self.db_service.add_vector(
                text=name,
                metadata={
                    "entity_id": entity_id,
                    "name": name,
                    "type": type_,
                    "options": options
                }
            )

def fetch_and_store_entities_from_api():
    # API'dan entity listesi çek
    response = requests.get(f"{API_URL}/v1/entities", verify=False)
    response.raise_for_status()
    entities_json = response.json()
    parser = SystemEntityParser()
    parser.parse_and_store_entities(entities_json)
    print(f"{len(entities_json)} entity DB'ye kaydedildi.")

    # Her entity için field listesi çek ve kaydet
    field_parser = SystemFieldParser()
    for entity in entities_json:
        entity_id = entity.get("id")
        if not entity_id:
            continue
        fields_resp = requests.get(f"{API_URL}/v1/entities/{entity_id}/fields", verify=False)
        if fields_resp.status_code == 200:
            fields_json = fields_resp.json()
            field_parser.parse_and_store_fields(fields_json, entity_id)
            print(f"Entity {entity_id} için {len(fields_json)} field kaydedildi.")
