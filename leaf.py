"""Visual ranking, evidence retrieval and selective answering for tomato leaves."""

import hashlib
import io
import json
import math
import os
import re
import threading
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image, ImageOps
from opencc import OpenCC

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
BANK = json.loads((DATA / "knowledge.json").read_text(encoding="utf-8"))
with np.load(DATA / "features.npz") as archive:
    X = {k: archive[k] for k in archive.files}
CLASSES = X["classes"].tolist()
DEMO = X["demo"]
QUESTION = "呢塊番茄葉有斑，最可能係咩病？仲要睇咩特徵？"
MODELS = Path(os.environ.get("YNZ_MODELS", ROOT / "models"))
if not MODELS.exists() and (ROOT.parents[1] / "课堂报告5_低资源语言对比式RAG/models").exists():
    MODELS = ROOT.parents[1] / "课堂报告5_低资源语言对比式RAG/models"
LLM = os.environ.get("YNZ_LLM", "http://127.0.0.1:8776")
CONVERTER = OpenCC("t2s")


def prototypes(support, blurred):
    samples = X["clean"][support].astype(float)
    if blurred:
        samples[:, -1] = X["blur"][support[:, -1]]
    center = samples.mean(axis=1)
    dist = ((center[:, None] - X["means"]) ** 2).mean(axis=2)
    nearest = dist.argsort(axis=1)[:, :3]
    prior_mean = X["means"][nearest].mean(axis=1)
    prior_var = X["variances"][nearest].mean(axis=1)
    floor = np.maximum(prior_var.mean(axis=1, keepdims=True) * 0.05, 1e-6)
    variance = (2 * prior_var + 4 * samples.var(axis=1, ddof=1)) / 6
    return (5 * center + prior_mean) / 6, np.maximum(floor, variance)


def rank(features, support=DEMO, blurred=False):
    center, variance = prototypes(support, blurred)
    diff = np.atleast_2d(features)[:, None] - center
    distances = (diff**2 / variance + np.log(variance)).mean(axis=2)
    return distances, distances.argsort(axis=1)


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    return ort.InferenceSession(
        str(DATA / "encoder.onnx"), options, providers=["CPUExecutionProvider"]
    )


def encode(blob):
    with Image.open(io.BytesIO(blob)) as image:
        if image.width * image.height > 24000000 or image.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError("请选择不超过 2400 万像素的 JPEG、PNG 或 WebP 图片。")
        image = (
            ImageOps.exif_transpose(image)
            .convert("RGB")
            .resize((84, 84), Image.Resampling.BILINEAR)
        )
    values = (np.asarray(image) / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    return encoder().run(None, {"images": values.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]


def tokenize(text):
    words = re.findall("[一-鿿]+", text)
    return Counter(
        t
        for word in words
        for n in (1, 2)
        for t in (word[i : i + n] for i in range(len(word) - n + 1))
    )


DOCS = []
for disease, item in BANK.items():
    for fact in item["facts"]:
        facet = "管理措施" if fact["kind"] == "care" else "病斑鉴别特征"
        text = f"番茄{item['name']} {facet} {fact['zh']}"
        DOCS.append(
            dict(**fact, disease=disease, text=text, source=item["url"], title=item["title"])
        )
COUNTS = [tokenize(doc["text"]) for doc in DOCS]
DF = Counter(t for counts in COUNTS for t in counts)
AVG = sum(sum(c.values()) for c in COUNTS) / len(COUNTS)


@lru_cache(maxsize=1)
def e5_model():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(MODELS / "e5/tokenizer.json"))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    model = ort.InferenceSession(
        str(MODELS / "e5/model.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, model


@lru_cache(maxsize=512)
def embedding(text):
    tokenizer, model = e5_model()
    ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
    hidden = model.run(
        None,
        {
            "input_ids": ids,
            "attention_mask": np.ones_like(ids),
            "token_type_ids": np.zeros_like(ids),
        },
    )[0]
    vector = hidden[0].mean(axis=0)
    return vector / np.linalg.norm(vector)


def management(question):
    return bool(
        re.search(
            "管理|防控|处理|怎么办|点搞|点做|防治|浇水|护理|打理|通风|灌溉",
            CONVERTER.convert(question),
        )
    )


def bm25(query, corpus, df, avg):
    words = tokenize(query)
    scores = []
    for counts in corpus:
        norm = 1.2 * (0.25 + 0.75 * sum(counts.values()) / avg)
        val = 0
        for word in words.keys() & counts.keys():
            idf = math.log((len(corpus) + 1) / (df[word] + 0.5))
            val += idf * counts[word] * 2.2 / (counts[word] + norm)
        scores.append(val)
    return np.array(scores) / max(max(scores), 1e-8)


def scoring(question, code, use_e5):
    intent = "管理措施" if management(question) else "病斑鉴别特征"
    query = f"番茄{BANK[code]['name']} {intent} {question}"
    scores = bm25(query, COUNTS, DF, AVG)
    if use_e5:
        vector = embedding("query: " + query)
        semantic = np.array([embedding("passage: " + d["text"]) @ vector for d in DOCS])
        scores = 0.5 * scores + 0.5 * semantic
    return scores


def retrieve(question, codes, use_e5):
    evidence = []
    for code in codes:
        scores = scoring(question, code, use_e5)
        compatible = [
            i for i, d in enumerate(DOCS) if d["disease"] == code and BANK[code]["crop"] == "番茄"
        ]
        compatible.sort(
            key=lambda i: (management(question) != (DOCS[i]["kind"] == "care"), -scores[i])
        )
        for i in compatible[: 2 // len(codes)]:
            evidence.append(dict(**DOCS[i], score=round(float(scores[i]), 5)))
    return evidence


def generate(question, evidence):
    passages = "\n".join(
        f"{i+1}. {BANK[d['disease']]['name']} → {d['zh']}" for i, d in enumerate(evidence)
    )
    prompt = (
        "你是番茄叶病资料助手。候选资料按视觉相关性排列。仅从资料中选择一条最切题的依据，"
        "同等适合时优先第一条。输出 JSON，id 是序号，quote 必须完整照抄箭头右侧的一句话，"
        "保留标点，不能增加病名、解释或其他内容。\n问题："
        + question
        + "\n资料：\n"
        + passages
        + "\n/no_think"
    )
    schema = {
        "type": "object",
        "properties": {"id": {"type": "integer", "enum": [1, 2]}, "quote": {"type": "string"}},
        "required": ["id", "quote"],
        "additionalProperties": False,
    }
    payload = {
        "model": "qwen3-1.7b-local",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 96,
        "temperature": 0,
        "seed": 33,
        "json_schema": schema,
    }
    req = Request(
        LLM + "/v1/chat/completions",
        json.dumps(payload, ensure_ascii=False).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=50) as response:
        result = json.load(response)
    output = result["choices"][0]["message"]["content"]
    return {"prompt": prompt, "raw": output, "model": result["model"]}


def check(evidence, raw):
    try:
        parsed = json.loads(raw)
        index = parsed["id"]
        if type(index) is int and index in (1, 2) and isinstance(parsed["quote"], str):
            doc = evidence[index - 1]
            quote = CONVERTER.convert(parsed["quote"]).strip()
            quote = quote.removeprefix(BANK[doc["disease"]]["name"] + " → ")
            if quote == doc["zh"]:
                return index - 1, True
    except (ValueError, KeyError, TypeError):
        pass
    return 0, False


def key(question, codes):
    content = json.dumps([question, codes, BANK], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()


CACHE_FILE = DATA / "qwen.json"
CACHE = json.loads(CACHE_FILE.read_text(encoding="utf8")) if CACHE_FILE.exists() else {}
OBS_FILE = DATA / "observations.json"
OBS_CACHE = json.loads(OBS_FILE.read_text(encoding="utf8")) if OBS_FILE.exists() else {}
LOCK = threading.Lock()


@lru_cache(maxsize=128)
def consult(question, codes):
    digest = key(question, codes)
    saved = CACHE.get(digest) or OBS_CACHE.get(digest)
    if saved:
        return saved, "E5 + BM25 · Qwen3 缓存"
    dense = (MODELS / "e5/model.onnx").exists() and (MODELS / "e5/tokenizer.json").exists()
    with LOCK:
        docs = retrieve(question, codes, dense)
        engine = "E5 + BM25" if dense else "BM25"
        try:
            response = generate(question, docs)
            engine += " · Qwen3 现场生成"
        except (OSError, ValueError, KeyError, IndexError):
            response = {"raw": ""}
            engine += " · 原文摘录"
    return dict(response, evidence=docs), engine


def decision(pair, gap, threshold, selected, verified, observation=""):
    """Observations are supplied independently of any reference label."""
    if observation:
        if observation == "unknown":
            return "", "缺少可区分的细节"
        if observation in pair:
            return observation, "补充观察与候选相符"
        return "", "补充观察与前两项冲突"
    if not verified:
        return "", "引文未通过逐句核对"
    if gap < threshold:
        return "", "前两项距离接近"
    if selected != pair[0]:
        return "", "图像首选与资料选择冲突"
    return selected, "首选与引文相符"


def followup(pair, observation):
    clue = BANK[observation]["observations"][0]
    query = f"我見到番茄葉斑有「{clue}」呢個特徵。邊一條資料同我見到嘅最吻合？"
    result, engine = consult(query, pair)
    index, verified = check(result["evidence"], result["raw"])
    match = verified and result["evidence"][index]["disease"] == observation
    return query, result, engine, match


def review(feature, question, blurred, threshold, observation=""):
    from retrieval import lookup

    distances, order = rank(feature, blurred=blurred)
    ranking = [
        {"code": CLASSES[i], "name": BANK[CLASSES[i]]["name"], "distance": float(distances[0, i])}
        for i in order[0]
    ]
    pair = tuple(item["code"] for item in ranking[:2])
    gap = ranking[1]["distance"] - ranking[0]["distance"]
    wants_care = management(question)
    # Resolve the two visual candidates first. Management needs separate evidence.
    query = QUESTION if wants_care else question
    if observation in pair:
        query, answer, engine, matched = followup(pair, observation)
    else:
        answer, engine = consult(query, pair)
        matched = False
    docs = answer["evidence"]
    selected, verified = check(docs, answer["raw"])
    chosen = docs[selected]["disease"]
    code, reason = decision(pair, gap, threshold, chosen, verified, observation)
    if observation in pair and not matched:
        code, reason = "", "补充观察与所选引文不一致，请复查"
    normalized = CONVERTER.convert(question)
    if re.search("黄瓜|土豆|马铃薯|辣椒|水稻|玉米|葡萄|草莓|苹果|茄子|白菜", normalized):
        code, reason = "", "本模型仅适用于番茄叶片，请核对作物"
    elif re.search("用药|药量|剂量|打药|农药|配比|倍液|几克|几毫升|什么药|咩药|喷药", normalized):
        code, reason = "", "资料不足以确定具体用药及剂量，请咨询当地植保人员"
    elif not wants_care and not re.search(
        "病|番茄|西红柿|斑|区别|区分|特征|分辨|点睇|叶|管理|处理|防治|防控|浇水", normalized
    ):
        code, reason = "", "请询问番茄叶片的病斑、鉴别或管理问题"
    blocked = reason.startswith(("本模型", "资料不足", "请询问"))
    if code and any(
        re.search(r"(?:没有|看不到|未见|冇|无|不是).{0,4}" + re.escape(clue), normalized)
        for clue in BANK[code]["observations"]
    ):
        code, reason = "", "问题中含有对该特征的否定，请复查"
    care = None
    if wants_care and code:
        care, method = lookup(question, code)
        engine += " · 管理" + method
    return dict(
        question=question,
        care=care,
        wants_care=wants_care,
        ranking=ranking,
        gap=gap,
        threshold=threshold,
        code=code,
        reason=reason,
        query=query,
        verified=verified,
        evidence=docs,
        engine=engine,
        selected=selected,
        raw=answer["raw"],
        blocked=blocked,
    )
