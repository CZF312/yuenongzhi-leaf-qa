"""Transfer the frozen course-five ranking head to crop-tagged leaf records."""

from collections import Counter
import json

import numpy as np

from leaf import BANK, CONVERTER, DATA, DOCS, MODELS, bm25, embedding, management, tokenize

HEAD = json.loads((DATA / "ranker.json").read_text(encoding="utf8"))
SCALE = np.array(HEAD["scale"])
WEIGHTS = np.array(HEAD["reranker"])
STAGES = ("育苗", "播种", "移栽", "开花", "结果", "采收", "储藏", "愈伤")
REGIONS = ("广东", "广西", "海南", "华南", "华北", "东北", "珠三角", "长江")
EXTRA = json.loads((DATA / "distractors.json").read_text(encoding="utf8"))
CORPUS = [dict(d, crop=BANK[d["disease"]]["crop"]) for d in DOCS] + EXTRA
for doc in CORPUS:
    doc["heading"] = doc["crop"] + BANK[doc["disease"]]["name"]
    facet = "管理措施" if doc["kind"] == "care" else "病斑鉴别特征"
    doc["text"] = f"{doc['heading']} {facet} {doc['zh']}"

VECTOR_FILE = DATA / "retrieval.npz"
VECTORS = {}
if VECTOR_FILE.exists():
    with np.load(VECTOR_FILE) as saved:
        VECTORS.update(zip(saved["texts"].tolist(), saved["vectors"]))


def query_text(question, code):
    return f"番茄{BANK[code]['name']} {CONVERTER.convert(question)}"


def save_vectors(questions):
    texts = sorted(
        {"passage: " + d["text"] for d in CORPUS}
        | {"query: " + query_text(q, c) for q, c in questions}
    )
    vectors = np.stack([embedding(t) for t in texts])
    temp = VECTOR_FILE.with_suffix(".tmp.npz")
    np.savez_compressed(temp, texts=texts, vectors=vectors)
    temp.replace(VECTOR_FILE)
    VECTORS.update(zip(texts, vectors))


def scaled(vector):
    weighted = vector * SCALE
    return weighted / max(np.linalg.norm(weighted), 1e-9)


def features(query, doc, semantic, lexical):
    words = set(tokenize(query))
    return [
        semantic,
        lexical,
        doc["crop"] == "番茄",
        doc["crop"] != "番茄",
        any(t in query and t in doc["text"] for t in STAGES),
        any(t in query and t in doc["text"] for t in REGIONS),
        len(words.intersection(tokenize(doc["heading"]))) / max(len(words), 1),
        1.0,
    ]


def lookup(question, code, mode="guard", corpus=CORPUS, *, offline=False):
    """Return at most one excerpt. Every mode sees the same disease code and corpus."""
    query = query_text(question, code)
    if not corpus:
        return None, "无资料"
    counts = [tokenize(d["text"]) for d in corpus]
    df = Counter(w for row in counts for w in row)
    avg = sum(sum(c.values()) for c in counts) / len(counts)
    scores = bm25(query, counts, df, avg)
    texts = ["query: " + query] + ["passage: " + d["text"] for d in corpus]
    engine = "BM25"
    if all(t in VECTORS for t in texts):
        vectors = [VECTORS[t] for t in texts]
    elif offline:
        raise ValueError("缺少评测向量，请用 --encode 重新编码")
    elif all((MODELS / "e5" / name).exists() for name in ["model.onnx", "tokenizer.json"]):
        vectors = [embedding(t) for t in texts]
    else:
        vectors = None
    if vectors is not None:
        if mode in ("hybrid", "hybrid_guard"):
            scores = (scores + np.stack(vectors[1:]) @ vectors[0]) / 2
            engine = "混合检索"
        else:
            semantic = np.stack([scaled(v) for v in vectors[1:]]) @ scaled(vectors[0])
            scores = [
                features(query, d, sem, lex) @ WEIGHTS
                for d, sem, lex in zip(corpus, semantic, scores)
            ]
            engine = "迁移重排"
    care = management(question)
    for i in np.argsort(-np.asarray(scores), kind="stable"):
        d = corpus[i]
        if d["disease"] != code:
            continue
        if mode in ("hybrid_guard", "guard") and (
            d["crop"] != "番茄" or (d["kind"] == "care") != care
        ):
            continue
        return dict(d, score=round(float(scores[i]), 6)), engine
    return None, engine
