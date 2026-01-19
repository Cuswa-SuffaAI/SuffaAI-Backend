import pytest
from unittest.mock import MagicMock, patch
from common.db_service import DBService

@pytest.fixture
def db_service():
    with patch("common.db_service.psycopg2.connect") as mock_connect, \
         patch("common.db_service.EmbeddingGenerator") as mock_embedding_gen:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor
        mock_embedding = MagicMock()
        mock_embedding.embed_query.return_value = [0.1] * 1536
        mock_embedding_gen.return_value.get_embeddings.return_value = mock_embedding

        service = DBService()
        service.cur = mock_cursor
        service.embedding_generator = mock_embedding
        yield service

def test_add_vector(db_service):
    db_service.cur.fetchone.return_value = [1]
    data = {"path": "/test", "method": "GET", "summary": "test"}
    text = "test endpoint"
    result = db_service.add_vector("api_endpoints", data, text)
    assert result == 1
    db_service.cur.execute.assert_called()

def test_update_vector(db_service):
    db_service.update_vector("api_endpoints", 1, text_for_embedding="update", summary="updated")
    db_service.cur.execute.assert_called()

def test_delete_vector(db_service):
    db_service.delete_vector("api_endpoints", 1)
    db_service.cur.execute.assert_called()