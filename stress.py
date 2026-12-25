"""Evaluate one-document retrieval conditional on a disease and replay management requests."""

import argparse
import csv
import json
from collections import Counter

from leaf import BANK, ROOT
from retrieval import CORPUS, lookup, save_vectors

RESULTS = ROOT / "results"
QUESTIONS = [
    ("普通话", "鉴别", "番茄叶片有斑，哪些特征能帮助鉴别？"),
    ("粤语", "鉴别", "番茄葉有斑，仲要睇邊啲特徵先分得清？"),
    ("普通话", "管理", "番茄叶片有斑，管理上应该怎么处理？"),
    ("粤语", "管理", "番茄葉有斑，平時可以點打理？"),
]
MODES = ("hybrid", "transfer", "hybrid_guard", "guard")
LOW = {"bacterial_spot", "leaf_mold", "septoria_leaf_spot"}


def relevant(d, code, intent):
    return (
        d["disease"] == code and d["crop"] == "番茄" and (d["kind"] == "care") == (intent == "管理")
    )


def cases():
    for code in BANK:
        for lang, intent, q in QUESTIONS:
            for setting in ("完整", "缺项", "低覆盖"):
                if setting == "完整":
                    docs = CORPUS
                elif setting == "缺项":
                    docs = [d for d in CORPUS if not relevant(d, code, intent)]
                else:
                    docs = [d for d in CORPUS if d["crop"] != "番茄" or d["disease"] not in LOW]
                available = any(relevant(d, code, intent) for d in docs)
                for mode in MODES:
                    doc, _ = lookup(q, code, mode, docs, offline=True)
                    if not doc:
                        outcome = "漏答" if available else "恰当暂缓"
                    elif doc["crop"] != "番茄":
                        outcome = "跨作物"
                    else:
                        outcome = "命中" if relevant(doc, code, intent) else "意图不符"
                    doc = doc or {}
                    yield dict(
                        setting=setting,
                        code=code,
                        language=lang,
                        intent=intent,
                        question=q,
                        mode=mode,
                        available=available,
                        outcome=outcome,
                        **{
                            k: doc.get(k, "")
                            for k in ("crop", "disease", "kind", "zh", "quote", "source", "score")
                        }
                    )


def management_replay():
    # The management question uses the same visual and symptom adjudication as the web app.
    with (RESULTS / "test.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    question = QUESTIONS[2][2]
    evidence = {c: lookup(question, c, offline=True)[0] for c in BANK}
    counts = {}
    for strategy in ("joint", "second_turn", "noisy"):
        outcomes = Counter()
        for row in rows:
            doc = evidence.get(row[strategy])
            if not doc:
                outcomes["暂缓"] += 1
            elif relevant(doc, row["truth"], "管理"):
                outcomes["同病种"] += 1
            else:
                outcomes["错病种"] += 1
        counts[strategy] = dict(outcomes)
    return counts


def main(encode):
    if encode:
        save_vectors((q, c) for _, _, q in QUESTIONS for c in BANK)
    rows = list(cases())
    with (RESULTS / "stress.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    summary = {}
    for setting in ("完整", "缺项", "低覆盖"):
        summary[setting] = {
            mode: dict(
                Counter(r["outcome"] for r in rows if r["setting"] == setting and r["mode"] == mode)
            )
            for mode in MODES
        }
    summary["管理回放"] = management_replay()
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    (RESULTS / "stress.json").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--encode", action="store_true")
    main(parser.parse_args().encode)
