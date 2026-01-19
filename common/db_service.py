import psycopg2
from pydoc import text
from common.embeddings import EmbeddingGenerator  # Your file
from langchain_community.vectorstores.pgvector import PGVector
from config import DB_CONFIG, VECTOR_STORE_CONFIG
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DBService:
    _instances = {}

    def __new__(cls, collection_name="knowledge_index", pre_delete_collection=False):
        key = (collection_name, pre_delete_collection)
        if key not in cls._instances:
            cls._instances[key] = super(DBService, cls).__new__(cls)
        return cls._instances[key]

    def __init__(self, collection_name="knowledge_index", pre_delete_collection=False):
        if hasattr(self, "_initialized") and self._initialized:
            return
        logger.info(f"Initializing DBService for collection: {collection_name}")
        self.embedding_generator = EmbeddingGenerator().get_embeddings()
        self.collection_name = collection_name
        #Could be used in update and delete
        self.vectorstore = PGVector(
            connection_string=VECTOR_STORE_CONFIG["pgvector"]["connection_string"],
            embedding_function=self.embedding_generator,
            collection_name=self.collection_name,
            pre_delete_collection=pre_delete_collection,
            use_jsonb=True
        )
        self._initialized = True

        # Opsiyonel: Kendi veritabanı bağlantın
        #self.conn = psycopg2.connect(
        #    dbname=DB_CONFIG["db_name"],
        #    user=DB_CONFIG["user"],
        #    password=DB_CONFIG["password"],
        #    host=DB_CONFIG["host"],
        #    port=DB_CONFIG["port"]
        #)
        #self.cur = self.conn.cursor()
        #logger.info("PostgreSQL connection established.")

    # -----------------------------
    # VECTOR OPERATIONS
    # -----------------------------
    def add_vector(self, text, metadata=None):
        _vectorstore = PGVector(
        connection_string=VECTOR_STORE_CONFIG["pgvector"]["connection_string"],
        embedding_function=self.embedding_generator,
        collection_name=self.collection_name,
        use_jsonb=True
        )
        try:
            if isinstance(text, list):
                texts = text
                # metadata None ise, boş dict ile doldur
                if metadata is None:
                    metadatas = [{} for _ in texts]
                elif isinstance(metadata, list):
                    metadatas = metadata
                else:
                    metadatas = [metadata] * len(texts)
            else:
                texts = [text]
                if metadata is None:
                    metadatas = [{}]
                elif isinstance(metadata, list):
                    metadatas = metadata
                else:
                    metadatas = [metadata]
            # Her metadata elemanının dict olduğundan emin ol
            metadatas = [m if isinstance(m, dict) else {} for m in metadatas]
            ids = _vectorstore.add_texts(texts, metadatas=metadatas)
            return ids[0] if ids else None
        except Exception as e:
            logger.error(f"add_vector hata: {e}")
            return None
    
    def update_vector(self, record_id, text, metadata=None):
        """
        PGVector'da doğrudan update yoktur, önce silip sonra eklenir.
        """
        self.delete_vector(record_id)
        return self.add_vector(text, metadata)

    def delete_vector(self, record_id):
        """
        Deletes a record from the vector store by ID.
        """
        self.vectorstore.delete([record_id])

    # -----------------------------
    # LANGCHAIN RETRIEVER
    # -----------------------------
    def get_langchain_retriever(self, top_k=5):
        """
        LangChain PGVector retriever for similarity search.
        """
        return self.vectorstore.as_retriever(search_kwargs={"k": top_k})

    # -----------------------------
    # CLOSE
    # -----------------------------
    def close(self):
        self.cur.close()
        self.conn.close()
        logger.info("PostgreSQL connection closed.")
