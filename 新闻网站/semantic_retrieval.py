"""Local E5 embeddings. No network requests or API credentials at inference time."""
from functools import lru_cache
from pathlib import Path
from threading import RLock
import hashlib
import os
import sqlite3
import numpy as np

MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models" / "multilingual-e5-small" / REVISION
CACHE = ROOT / "runtime_data" / "semantic_embeddings.sqlite3"
LOCK = RLock()

@lru_cache(maxsize=1)
def runtime():
    import onnxruntime as ort
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(MODEL_DIR / "model_qint8_avx512_vnni.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])
    return tokenizer, session

def encode(texts, kind="passage"):
    if kind not in {"query", "passage"}:
        raise ValueError("Invalid E5 prefix")
    if not texts:
        return np.empty((0, 384), dtype=np.float32)
    prefixed = [kind + ": " + str(t) for t in texts]
    keys = [hashlib.sha256((REVISION + "|mean-pool-v1|" + t).encode()).hexdigest() for t in prefixed]
    with LOCK:
        tokenizer, session = runtime()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(CACHE, timeout=30) as db:
            db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, value BLOB NOT NULL)")
            vectors = {}
            for key in dict.fromkeys(keys):
                row = db.execute("SELECT value FROM vectors WHERE key=?", (key,)).fetchone()
                if row:
                    vectors[key] = np.frombuffer(row[0], dtype=np.float32).copy()
            pending = list(dict.fromkeys((key, text) for key, text in zip(keys, prefixed) if key not in vectors))
            for offset in range(0, len(pending), 12):
                batch = pending[offset:offset + 12]
                tokens = tokenizer.encode_batch([text for _, text in batch])
                values = {
                    "input_ids": np.asarray([t.ids for t in tokens], dtype=np.int64),
                    "attention_mask": np.asarray([t.attention_mask for t in tokens], dtype=np.int64),
                    "token_type_ids": np.asarray([t.type_ids for t in tokens], dtype=np.int64),
                }
                result = session.run(None, {i.name: values[i.name] for i in session.get_inputs()})[0]
                mask = values["attention_mask"][..., None]
                pooled = (result * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
                pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
                for (key, _), vector in zip(batch, pooled.astype(np.float32)):
                    vectors[key] = vector
                    db.execute("INSERT OR REPLACE INTO vectors VALUES (?,?)", (key, vector.tobytes()))
        return np.stack([vectors[key] for key in keys])

def prepare(paragraphs):
    if os.environ.get("NEWS_SEMANTIC_SEARCH", "1") == "0":
        return None, "disabled"
    try:
        return encode(paragraphs), "ready"
    except Exception as exc:
        return None, type(exc).__name__

def similarities(query, passages):
    return passages @ encode([query], "query")[0]
