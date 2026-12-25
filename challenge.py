"""Controlled two-choice test with both orders and an explicit observation."""

import itertools
import json
from concurrent.futures import ThreadPoolExecutor

from leaf import BANK, CLASSES, DATA, check, generate, key, retrieve

OUTPUT = DATA / "observations.json"


def challenge():
    for pair in itertools.permutations(CLASSES, 2):
        for truth in pair:
            clue = BANK[truth]["observations"][0]
            question = f"我見到番茄葉斑有「{clue}」呢個特徵。邊一條資料同我見到嘅最吻合？"
            yield pair, question, truth


def capture(item):
    pair, question, target = item
    docs = retrieve(question, pair, True)
    result = generate(question, docs)
    return key(question, pair), dict(
        result, evidence=docs, target=target, codes=pair, question=question
    )


def main():
    cache = json.loads(OUTPUT.read_text(encoding="utf8")) if OUTPUT.exists() else {}
    pending = [row for row in challenge() if key(row[1], row[0]) not in cache]
    if pending:
        retrieve(pending[0][1], pending[0][0], True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for digest, row in pool.map(capture, pending):
                cache[digest] = row
                temp = OUTPUT.with_suffix(".tmp")
                temp.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf8")
                temp.replace(OUTPUT)
                print(len(cache), row["raw"], flush=True)
    for position in range(2):
        rows = [r for r in cache.values() if r["codes"][position] == r["target"]]
        choices = [json.loads(r["raw"])["id"] == position + 1 for r in rows]
        verified = [check(r["evidence"], r["raw"])[1] for r in rows]
        print(
            "target position",
            position + 1,
            "count",
            len(rows),
            "hits",
            sum(choices),
            "verified",
            sum(verified),
            "both",
            sum(c and v for c, v in zip(choices, verified)),
        )


if __name__ == "__main__":
    main()
