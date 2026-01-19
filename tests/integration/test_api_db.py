import pytest
from common.parsers.api_parser import ApiParser
from common.db_service import DBService

@pytest.fixture(scope="module")
def db_service():
    service = DBService()
    service.init_db()
    # Clean the table before the test
    service.cur.execute("TRUNCATE api_endpoints RESTART IDENTITY;")
    yield service
    service.close()

def test_api_parser_integration(db_service):
    parser = ApiParser()
    api_spec = parser.get_api_spec()
    assert api_spec is not None, "Failed to fetch API spec"

    endpoints = parser.extract_endpoints(api_spec)
    assert len(endpoints) > 0, "No endpoints found in API spec"

    inserted_ids = []
    failed_endpoints = []
    
    for i, ep in enumerate(endpoints):
        try:
            new_id = db_service.add_vector(
                "api_endpoints",
                {
                    "path": ep["path"],
                    "method": ep["method"],
                    "summary": ep["description"],
                    "parameters": None,
                    "responses": None
                },
                text_for_embedding=ep["description"]
            )
            inserted_ids.append(new_id)
            print(f"✅ Endpoint {i+1}/{len(endpoints)} added: {ep['method']} {ep['path']}")
        except Exception as e:
            failed_endpoints.append({
                "endpoint": ep,
                "error": str(e),
                "index": i
            })
            print(f"❌ Endpoint {i+1}/{len(endpoints)} could not be added: {ep['method']} {ep['path']} - Error: {e}")


    print(f"\n📊 Summary:")
    print(f"   Total endpoints: {len(endpoints)}")
    print(f"   Successful: {len(inserted_ids)}")
    print(f"   Failed: {len(failed_endpoints)}")
    
    if failed_endpoints:
        print(f"\n❌ Failed endpoints:")
        for failed in failed_endpoints[:5]:  # Show first 5 errors
            print(f"   {failed['endpoint']['method']} {failed['endpoint']['path']}: {failed['error']}")

    assert len(inserted_ids) == len(endpoints), (
        f"Incomplete insertions into DB. Expected: {len(endpoints)}, Got: {len(inserted_ids)}"
    )
    # Validate from DB
    db_service.cur.execute("SELECT path, method, summary FROM api_endpoints ORDER BY id;")
    rows = db_service.cur.fetchall()
    assert len(rows) == len(endpoints), (
        f"Incomplete records in DB. Expected: {len(endpoints)}, Got: {len(rows)}"
    )
    
    print(f"\n✅ Database validation successful: {len(rows)} records found")