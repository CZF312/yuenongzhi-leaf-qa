"""First-turn retrieval uses predictions. Simulated follow-ups use label-derived clues."""

import csv
import json
from collections import Counter
from functools import lru_cache

import numpy as np
from leaf import (
    BANK,
    CACHE,
    CLASSES,
    DEMO,
    OBS_CACHE,
    QUESTION,
    ROOT,
    X,
    check,
    decision,
    key,
    rank,
    followup,
)

RESULTS = ROOT / "results"
STRATEGIES = [
    "top1",
    "single",
    "dual",
    "quote",
    "margin",
    "joint",
    "simulated",
    "second_turn",
    "direct_noisy",
    "noisy",
]


def split_data():
    excluded = set(DEMO.flatten()) | set(X["queries"])
    assert len(excluded) == 85 and len(set(X["group"])) == 500
    rng = np.random.default_rng(20261225)
    by_class = []
    for code in CLASSES:
        available = [i for i, label in enumerate(X["label"]) if label == code and i not in excluded]
        assert len(available) == 83
        by_class.append(rng.permutation(available))
    ids = np.array(by_class)
    return (
        ids[:, :25].reshape(5, 5, 5).transpose(1, 0, 2),
        ids[:, 25:43].flatten(),
        ids[:, 43:].flatten(),
    )


def visual(ids, galleries):
    for g, gallery in enumerate(galleries):
        for blurred in (False, True):
            distances, order = rank(X["clean"][ids], gallery, blurred)
            for i, index in enumerate(ids):
                first, second = order[i, :2]
                yield dict(
                    gallery=g,
                    blur=int(blurred),
                    image=int(index),
                    truth=str(X["label"][index]),
                    top1=CLASSES[first],
                    top2=CLASSES[second],
                    gap=float(distances[i, second] - distances[i, first]),
                )


@lru_cache(maxsize=25)
def cached(codes):
    digest = key(QUESTION, codes)
    data = CACHE[digest]
    docs = data["evidence"]
    assert all(
        d["disease"] in codes
        and any(
            f["zh"] == d["zh"] and f["quote"] == d["quote"] for f in BANK[d["disease"]]["facts"]
        )
        for d in docs
    )
    index, verified = check(docs, data["raw"])
    return digest, docs[index]["disease"], verified


def interventions(row, threshold, noise):
    pair = row["top1"], row["top2"]
    gap = row["gap"]
    row["single_request"], row["single"], row["single_verified"] = cached(pair[:1])
    row["dual_request"], row["dual"], row["verified"] = cached(pair)
    row["quote"] = row["dual"] if row["verified"] else ""
    row["margin"] = pair[0] if gap >= threshold else ""
    args = pair, gap, threshold, row["dual"], row["verified"]
    row["joint"], row["reason"] = decision(*args)
    # Simulations use a privileged class-specific observation only after deferral.
    # They are never combined with measured first-turn results.
    row["noisy_observation"] = noise
    for label, direct, observation in [
        ("second_turn", "simulated", row["truth"]),
        ("noisy", "direct_noisy", noise),
    ]:
        row[direct] = row["joint"] or decision(*args, observation=observation)[0]
        row[label] = row["joint"]
        if not row["joint"] and observation in pair and followup(pair, observation)[3]:
            row[label] = observation


def summarize(rows, strategies=STRATEGIES):
    wrong = sum(r["top1"] != r["truth"] for r in rows)
    result = {
        "n": len(rows),
        "wrong_first": wrong,
        "top2_hits": sum(r["truth"] in (r["top1"], r["top2"]) for r in rows),
    }
    for name in strategies:
        answered = sum(bool(r[name]) for r in rows)
        correct = sum(r[name] == r["truth"] for r in rows)
        propagated = sum(r[name] == r["top1"] != r["truth"] for r in rows)
        result[name] = dict(
            correct=correct,
            errors=answered - correct,
            deferred=len(rows) - answered,
            propagated=propagated,
            accuracy_answered=correct / answered if answered else None,
            coverage=answered / len(rows),
            propagation=propagated / wrong if wrong else None,
        )
    return result


def paired(rows):
    groups = {(r["gallery"], r["image"]): r for r in rows if not r["blur"]}
    changes = Counter()
    for r in rows:
        if r["blur"]:
            before = groups[r["gallery"], r["image"]]["top1"]
            after, correct = r["top1"], r["truth"]
            if before == after:
                changes["stable_right" if before == correct else "stable_wrong"] += 1
            elif before == correct:
                changes["lost"] += 1
            elif after == correct:
                changes["gained"] += 1
            else:
                changes["switched_wrong"] += 1
    return dict(changes)


def write_csv(name, rows):
    with (RESULTS / name).open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    if len(OBS_CACHE) != 40 or len(CACHE) != 25:
        raise ValueError("需先备齐 25 份首轮和 40 份追问记录。")
    RESULTS.mkdir(exist_ok=True)
    galleries, dev, test = split_data()
    validation = list(visual(dev, galleries))
    threshold = float(np.quantile([r["gap"] for r in validation], 0.30))
    rows = list(visual(test, galleries))
    rng = np.random.default_rng(502)
    noise = {}
    for image in test:
        truth = X["label"][image]
        noise[image] = (
            rng.choice([c for c in CLASSES if c != truth]) if rng.random() < 0.2 else truth
        )
    for row in rows:
        interventions(row, threshold, noise[row["image"]])
    write_csv("test.csv", rows)
    write_csv("validation.csv", validation)
    demo = list(visual(X["queries"], [DEMO]))
    write_csv("demo.csv", demo)
    summary = {
        "threshold": threshold,
        "galleries": galleries.tolist(),
        "demo": paired(demo),
        "changes": paired(rows),
        "overall": summarize(rows),
        "noisy_leaf_count": int(sum(noise[i] != X["label"][i] for i in test)),
        "by_blur": [summarize([r for r in rows if r["blur"] == i]) for i in range(2)],
        "by_disease": {c: summarize([r for r in rows if r["truth"] == c]) for c in CLASSES},
        "by_gallery": [summarize([r for r in rows if r["gallery"] == g]) for g in range(5)],
    }
    (RESULTS / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(json.dumps([threshold, summary["changes"], summary["overall"]], indent=2))


if __name__ == "__main__":
    main()
