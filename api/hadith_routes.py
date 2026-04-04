import os
import logging
import traceback
from flask import Blueprint, jsonify, request
from services.hadith_service import HadithLoader
from services.siyer_service import SiyerLoader
from services.fetva_service import FetvaLoader
from config import METASTORE_API_URL

logger = logging.getLogger(__name__)

hadith_routes = Blueprint('hadith_routes', __name__)

# Default paths for metadata files

DEFAULT_HADITH_METADATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    'docs',
    'hadis_metadata.json'
)

DEFAULT_SIYER_METADATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    'docs',
    'siyer_metadata.json'
)

DEFAULT_FETVA_METADATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    'docs',
    'fetva_metadata.json'
)


def get_hadith_loader() -> HadithLoader:
    """Get HadithLoader instance with configured metastore URL."""
    return HadithLoader(metastore_base_url=METASTORE_API_URL)


def get_siyer_loader() -> SiyerLoader:
    """Get SiyerLoader instance with configured metastore URL."""
    return SiyerLoader(metastore_base_url=METASTORE_API_URL)


def get_fetva_loader() -> FetvaLoader:
    """Get FetvaLoader instance with configured metastore URL."""
    return FetvaLoader(metastore_base_url=METASTORE_API_URL)


@hadith_routes.route('/api/data/load', methods=['POST'])
def load_all_data():
    """
    Load both hadith and siyer metadata and sync with metastore.
    Generates chunk embeddings for both datasets.

    Optional request body:
    {
        "hadith_file_path": "/custom/path/to/hadis_metadata.json",   # optional
        "siyer_file_path": "/custom/path/to/siyer_metadata.json",    # optional
        "generate_embeddings": true                                   # optional, default true
    }

    Returns:
        JSON response with results for both hadith and siyer operations
    """
    data = request.get_json() or {}
    hadith_file = data.get('hadith_file_path', DEFAULT_HADITH_METADATA_PATH)
    siyer_file = data.get('siyer_file_path', DEFAULT_SIYER_METADATA_PATH)
    fetva_file = data.get('fetva_file_path', DEFAULT_FETVA_METADATA_PATH)
    generate_embeddings = data.get('generate_embeddings', True)

    result = {
        'hadith': None,
        'siyer': None,
        'fetva': None,
        'errors': []
    }

    # --- Hadith ---
    if os.path.exists(hadith_file):
        try:
            logger.info(f"Loading hadiths from {hadith_file}")
            hadith_loader = get_hadith_loader()
            hadith_result = hadith_loader.load_and_sync(
                file_path=hadith_file,
                generate_embeddings=generate_embeddings
            )
            result['hadith'] = hadith_result
            if hadith_result.get('errors'):
                result['errors'].extend(hadith_result['errors'])
            logger.info(f"Hadith load completed: {hadith_result}")
        except Exception as e:
            logger.error(f"Error loading hadiths: {e}")
            logger.error(traceback.format_exc())
            result['errors'].append(f"Hadith load failed: {str(e)}")
    else:
        result['errors'].append(f"Hadith file not found: {hadith_file}")

    # --- Siyer ---
    if os.path.exists(siyer_file):
        try:
            logger.info(f"Loading siyer sections from {siyer_file}")
            siyer_loader = get_siyer_loader()
            siyer_result = siyer_loader.load_and_sync(
                file_path=siyer_file,
                generate_embeddings=generate_embeddings
            )
            result['siyer'] = siyer_result
            if siyer_result.get('errors'):
                result['errors'].extend(siyer_result['errors'])
            logger.info(f"Siyer load completed: {siyer_result}")
        except Exception as e:
            logger.error(f"Error loading siyer: {e}")
            logger.error(traceback.format_exc())
            result['errors'].append(f"Siyer load failed: {str(e)}")
    else:
        result['errors'].append(f"Siyer file not found: {siyer_file}")

    # --- Fetva ---
    if os.path.exists(fetva_file):
        try:
            logger.info(f"Loading fetva questions from {fetva_file}")
            fetva_loader = get_fetva_loader()
            fetva_result = fetva_loader.load_and_sync(
                file_path=fetva_file,
                generate_embeddings=generate_embeddings
            )
            result['fetva'] = fetva_result
            if fetva_result.get('errors'):
                result['errors'].extend(fetva_result['errors'])
            logger.info(f"Fetva load completed: {fetva_result}")
        except Exception as e:
            logger.error(f"Error loading fetva: {e}")
            logger.error(traceback.format_exc())
            result['errors'].append(f"Fetva load failed: {str(e)}")
    else:
        result['errors'].append(f"Fetva file not found: {fetva_file}")

    if result['errors']:
        return jsonify(result), 207  # Multi-Status
    return jsonify(result), 201


@hadith_routes.route('/api/data/load-embeddings', methods=['POST'])
def load_all_embeddings():
    """
    Generate and load chunk embeddings for existing hadiths, siyer sections, and fetva questions.

    Optional request body:
    {
        "hadith_file_path": "/custom/path/to/hadis_metadata.json",   # optional
        "siyer_file_path": "/custom/path/to/siyer_metadata.json",    # optional
        "fetva_file_path": "/custom/path/to/fetva_metadata.json"     # optional
    }

    Returns:
        JSON response with chunk embedding results for all datasets
    """
    data = request.get_json() or {}
    hadith_file = data.get('hadith_file_path', DEFAULT_HADITH_METADATA_PATH)
    siyer_file = data.get('siyer_file_path', DEFAULT_SIYER_METADATA_PATH)
    fetva_file = data.get('fetva_file_path', DEFAULT_FETVA_METADATA_PATH)

    result = {
        'hadith': None,
        'siyer': None,
        'fetva': None,
        'errors': []
    }

    # --- Hadith embeddings ---
    if os.path.exists(hadith_file):
        try:
            logger.info(f"Generating hadith embeddings from {hadith_file}")
            hadith_loader = get_hadith_loader()
            result['hadith'] = hadith_loader.sync_embeddings_only(file_path=hadith_file)
        except Exception as e:
            logger.error(f"Error generating hadith embeddings: {e}")
            logger.error(traceback.format_exc())
            result['errors'].append(f"Hadith embeddings failed: {str(e)}")
    else:
        result['errors'].append(f"Hadith file not found: {hadith_file}")

    # --- Siyer embeddings ---
    if os.path.exists(siyer_file):
        try:
            logger.info(f"Generating siyer embeddings from {siyer_file}")
            siyer_loader = get_siyer_loader()
            result['siyer'] = siyer_loader.sync_embeddings_only(file_path=siyer_file)
        except Exception as e:
            logger.error(f"Error generating siyer embeddings: {e}")
            logger.error(traceback.format_exc())
            result['errors'].append(f"Siyer embeddings failed: {str(e)}")
    else:
        result['errors'].append(f"Siyer file not found: {siyer_file}")

    # --- Fetva embeddings ---
    if os.path.exists(fetva_file):
        try:
            logger.info(f"Generating fetva embeddings from {fetva_file}")
            fetva_loader = get_fetva_loader()
            result['fetva'] = fetva_loader.sync_embeddings_only(file_path=fetva_file)
        except Exception as e:
            logger.error(f"Error generating fetva embeddings: {e}")
            logger.error(traceback.format_exc())
            result['errors'].append(f"Fetva embeddings failed: {str(e)}")
    else:
        result['errors'].append(f"Fetva file not found: {fetva_file}")

    if result['errors']:
        return jsonify(result), 207
    return jsonify(result), 201
