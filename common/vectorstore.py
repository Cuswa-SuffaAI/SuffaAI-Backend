import logging
from common.parsers.retriever import Retriever
from common.parsers.api_parser import ApiParser
from common.parsers.system_entity_ingest import SystemEntityParser
import common.parsers.system_entity_ingest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_api_parser():
    return ApiParser()

def get_retriever():
    return Retriever()

def get_system_entity_ingest():
    return common.parsers.system_entity_ingest.SystemEntityParser()

def fetch_and_store():
    get_api_parser().fetch_and_store_endpoints()
    logger.info("API endpoints added to vector store.")
    get_retriever().build_from_folder()
    logger.info("Guide chunks added to vector store.")
    common.parsers.system_entity_ingest.fetch_and_store_entities_from_api()
    logger.info("System entities and fields added to vector store.")
    