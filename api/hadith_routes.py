import os
import logging
import traceback
from flask import Blueprint, jsonify, request
from services.hadith_service import HadithLoader
from config import METASTORE_API_URL

logger = logging.getLogger(__name__)

hadith_routes = Blueprint('hadith_routes', __name__)

# Default path for metadata.json
DEFAULT_METADATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    'docs',
    'metadata.json'
)


def get_hadith_loader() -> HadithLoader:
    """Get HadithLoader instance with configured metastore URL."""
    return HadithLoader(metastore_base_url=METASTORE_API_URL)


@hadith_routes.route('/api/hadiths/load', methods=['POST'])
def load_hadiths():
    """
    Load hadiths from metadata.json and sync with metastore.
    Generates chunk embeddings for each hadith text (Turkish and Arabic).

    Optional request body:
    {
        "file_path": "/custom/path/to/metadata.json",  # optional
        "generate_embeddings": true                     # optional, default true
    }

    Returns:
        JSON response with hadiths created and chunk_embeddings created
    """
    data = request.get_json() or {}
    file_path = data.get('file_path', DEFAULT_METADATA_PATH)
    generate_embeddings = data.get('generate_embeddings', True)

    if not os.path.exists(file_path):
        return jsonify({
            'error': f'File not found: {file_path}'
        }), 404

    try:
        loader = get_hadith_loader()
        result = loader.load_and_sync(
            file_path=file_path,
            generate_embeddings=generate_embeddings
        )

        if result['errors']:
            return jsonify(result), 207  # Multi-Status

        return jsonify(result), 201

    except Exception as e:
        logger.error(f"Error in load_hadiths: {e}")
        logger.error(traceback.format_exc())
        return jsonify({
            'error': str(e)
        }), 500


@hadith_routes.route('/api/hadiths/load-embeddings', methods=['POST'])
def load_embeddings_only():
    """
    Generate and load chunk embeddings for existing hadiths.
    Each hadith text is split into overlapping chunks, each chunk gets its own embedding.

    Optional request body:
    {
        "file_path": "/custom/path/to/metadata.json"  # optional
    }

    Returns:
        JSON response with chunks_created count
    """
    data = request.get_json() or {}
    file_path = data.get('file_path', DEFAULT_METADATA_PATH)

    if not os.path.exists(file_path):
        return jsonify({
            'error': f'File not found: {file_path}'
        }), 404

    try:
        loader = get_hadith_loader()
        result = loader.sync_embeddings_only(file_path=file_path)
        return jsonify(result), 201

    except Exception as e:
        logger.error(f"Error in load_embeddings_only: {e}")
        logger.error(traceback.format_exc())
        return jsonify({
            'error': str(e)
        }), 500
