# retriever.py
import logging
from typing import List, Dict
from pathlib import Path
from transformers import AutoTokenizer
from .utils.text_cleaning import clean_markdown_text
from config import CHUNK_SIZE_TOKENS, CHUNK_OVERLAP_TOKENS, DOCS_ROOT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from config import EMBEDDING_MODEL
from common.embeddings import EmbeddingGenerator  # Senin dosyan
from common.parsers.base_parser import ParserBase

# Aynı modelin tokenizer’ını kullan (ölçüm doğru olsun)
tokenizer = AutoTokenizer.from_pretrained(EMBEDDING_MODEL)

# LangChain wrapper (SentenceTransformer içeride)
embeddings = EmbeddingGenerator().get_embeddings()

# Modelin güvenli max uzunluğunu bul
# SentenceTransformer için .max_seq_length genelde 256; HF tokenizer için model_max_length 512 olabilir.
# Güvenli olanı seçip “pay” bırakıyoruz.
ST_MAX = getattr(getattr(embeddings, "client", None), "max_seq_length", None)  # e.g. 256
HF_MAX = getattr(tokenizer, "model_max_length", 512)  # e.g. 512
MODEL_MAX = min([x for x in [ST_MAX, HF_MAX] if x is not None])  # mevcut en küçük sınır
SAFE_MAX = max(128, min(MODEL_MAX, 480))  # özel tokenlar için marj bırak

# İstenilen chunk parametrelerini güvenli sınıra indir
EFFECTIVE_CHUNK = min(CHUNK_SIZE_TOKENS, SAFE_MAX)
EFFECTIVE_OVERLAP = min(CHUNK_OVERLAP_TOKENS, EFFECTIVE_CHUNK // 4)

def split_by_tokens(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Split text into overlapping token chunks (model sınırına göre)."""
    ids = tokenizer.encode(text, add_special_tokens=False)
    chunks = []
    start = 0
    step = max(1, chunk_size - overlap)
    while start < len(ids):
        end = min(start + chunk_size, len(ids))
        chunk_ids = ids[start:end]
        chunks.append(tokenizer.decode(chunk_ids, skip_special_tokens=True))
        start += step
    return chunks

class Retriever(ParserBase):
    def __init__(self, docs_root: str = DOCS_ROOT):
        super().__init__(collection_name="docs_chunks")
        self.docs_root = docs_root

    def build_from_folder(self,
                      root: Path = DOCS_ROOT,
                      batch_size: int = 500) -> dict:
        """
        Klasördeki .md/.mdx/.txt dosyalarını token bazlı parçalara ayırır ve
        pgvector'a batch batch yazar. Büyük veri setlerinde RAM ve süreyi korur.

        Args:
            root: Döküman kök klasörü.
            batch_size: Her eklemede kaç metin parçası (chunk) gönderileceği.
            collection_name: pgvector koleksiyon adı.
            pre_delete_collection: True ise koleksiyonu baştan yaratır (temiz kurulum).

        Returns:
            İstatistik sözlüğü.
        """
        #print("DOCS_ROOT:", root)
        #print("Docs klasöründeki dosyalar:", list(root.glob("*")))
        logger.info(f"build_from_folder başlatıldı. Kök klasör: {root}, batch_size: {batch_size}")
        files = list(root.rglob("*.md")) + list(root.rglob("*.mdx")) + list(root.rglob("*.txt"))
        logger.info(f"{len(files)} dosya bulundu.")

        # db_service init zaten bunu yaptı.
        #vectorstore = PGVector(
        #    connection_string=VECTOR_STORE_CONFIG["pgvector"]["connection_string"],
        #    embedding_function=embeddings,              # mevcut HuggingFaceEmbeddings nesnen
        #    collection_name=collection_name,
        #    pre_delete_collection=pre_delete_collection,
        #    use_jsonb=True  # metadata'yı JSONB tutmak istersen aç
        #)

        batch_texts, batch_metas = [], []
        total_chunks = 0
        total_files = 0

        for fp in files:
            try:
                raw = fp.read_text(encoding="utf-8", errors="ignore")
            except Exception as e:
                logger.warning(f"{fp} okunamadı: {e}")
                continue

            clean = clean_markdown_text(raw)

            # Daha önce kullandığın güvenli parçalama
            chunks = split_by_tokens(clean, EFFECTIVE_CHUNK, EFFECTIVE_OVERLAP)

            for i, chunk in enumerate(chunks):
                c = chunk.strip()
                if not c:
                    continue

                batch_texts.append(c)
                batch_metas.append({"source_path": str(fp), "chunk_id": i})

                # === BATCH DOLUNCA DB'YE YAZ ===
                if len(batch_texts) >= batch_size:
                    #vectorstore.add_texts(texts=batch_texts, metadatas=batch_metas)
                    self.db_service.add_vector(text=batch_texts, metadata=batch_metas)
                    total_chunks += len(batch_texts)
                    logger.info(f"{total_chunks} chunk veritabanına yazıldı.")
                    batch_texts.clear()
                    batch_metas.clear()

            total_files += 1

        # Kalan kuyruk
        if batch_texts:
            self.db_service.add_vector(text=batch_texts, metadata=batch_metas)
            total_chunks += len(batch_texts)
            logger.info(f"Son {len(batch_texts)} chunk yazıldı (toplam: {total_chunks}).")

        logger.info(f"build_from_folder tamamlandı. Toplam dosya: {total_files}, toplam chunk: {total_chunks}")