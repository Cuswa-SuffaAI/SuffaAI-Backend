"""
Demo: Dişçi muayenehanesi için örnek sistem entity ve field yapısı
Local API endpointlerine dummy data POST eden script
"""
import requests

API_URL = "http://localhost:5001" 

# Dummy entity: Patient, Appointment, Dentist, Treatment
entities = [
    {"name": "Patient", "description": "Muayenehanedeki hasta kaydı"},
    {"name": "Dentist", "description": "Muayenehanede çalışan diş hekimi"},
    {"name": "Appointment", "description": "Hasta randevu kaydı"},
    {"name": "Treatment", "description": "Uygulanan tedavi kaydı"}
]

# Dummy fields for each entity
fields = {
    "Patient": [
        {"name": "first_name", "type": "text"},
        {"name": "last_name", "type": "text"},
        {"name": "birth_date", "type": "date"},
        {"name": "phone", "type": "text"}
    ],
    "Dentist": [
        {"name": "name", "type": "text"},
        {"name": "specialty", "type": "text"}
    ],
    "Appointment": [
        {"name": "patient_id", "type": "reference", "options": {"reference": "Patient"}},
        {"name": "dentist_id", "type": "reference", "options": {"reference": "Dentist"}},
        {"name": "date", "type": "date"},
        {"name": "time", "type": "time"}
    ],
    "Treatment": [
        {"name": "appointment_id", "type": "reference", "options": {"reference": "Appointment"}},
        {"name": "description", "type": "text"},
        {"name": "cost", "type": "number"}
    ]
}

def post_entity(entity):
    resp = requests.post(f"{API_URL}/v1/entities", json=entity)
    resp.raise_for_status()
    return resp.json()

def post_field(entity_id, field):
    resp = requests.post(f"{API_URL}/v1/entities/{entity_id}/fields", json=field)
    resp.raise_for_status()
    return resp.json()

def demo_setup():
    entity_ids = {}
    # 1. Entityleri ekle
    for entity in entities:
        result = post_entity(entity)
        entity_id = result.get("id")
        entity_name = entity["name"]
        entity_ids[entity_name] = entity_id
        print(f"Entity eklendi: {entity_name} (id={entity_id})")
    # 2. Her entity için alanları ekle
    for entity_name, field_list in fields.items():
        entity_id = entity_ids.get(entity_name)
        if not entity_id:
            continue
        for field in field_list:
            post_field(entity_id, field)
            print(f"Field eklendi: {field['name']} -> {entity_name}")

