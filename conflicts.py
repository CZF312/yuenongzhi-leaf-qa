"""Replay visual errors with synthetic, paraphrased observations and no disease names in the question."""

import argparse
import csv
import json

from leaf import BANK, DATA, ROOT, check, generate, key

CLUES = {
    "early_blight": ["老斑点像靶子，有一圈套一圈的纹路。", "啲斑大咗之後，好似箭靶噉一圈圈。"],
    "late_blight": [
        "大片褐斑的外沿发绿带灰，斑块跨过了叶脉。",
        "塊啡色大斑過咗條葉脈，旁邊綠綠灰灰。",
    ],
    "bacterial_spot": ["斑的正中缺了一块，能从洞里看过去。", "葉上啲斑穿咗窿，中間甩咗。"],
    "leaf_mold": [
        "翻到叶子背面，斑块下面有一层棕绿色的细毛。",
        "反轉塊葉睇，斑下面生咗啲啡綠色嘅幼毛。",
    ],
    "septoria_leaf_spot": [
        "斑点很小，中间颜色浅得发白，周围一圈比较黑。",
        "啲細斑出面一圈好深色，裏面就白白哋。",
    ],
}
CACHE_PATH = DATA / "conflicts.json"


def cases():
    seen = set()
    with (ROOT / "results/test.csv").open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            pair = row["top1"], row["top2"]
            if pair in seen or pair[1] != row["truth"]:
                continue
            seen.add(pair)
            for lang, clue, question in zip(
                ("普通话", "粤语"),
                CLUES[pair[1]],
                ("哪条番茄叶病描述更符合观察？", "邊句最似我見到嘅番茄葉斑？"),
            ):
                yield row, pair, lang, clue + question


def signs(pair):
    return [
        dict(
            next(f for f in BANK[code]["facts"] if f["kind"] == "sign"),
            disease=code,
            source=BANK[code]["url"],
        )
        for code in pair
    ]


def main(collect):
    cache = json.loads(CACHE_PATH.read_text(encoding="utf8")) if CACHE_PATH.exists() else {}
    rows = []
    for row, pair, lang, question in cases():
        digest = key(question, pair)
        docs = signs(pair)
        if digest not in cache:
            if not collect:
                raise ValueError("缺少生成记录，请启用本地模型并加 --collect")
            cache[digest] = dict(
                generate(question, docs), evidence=docs, question=question, codes=pair
            )
            temp = CACHE_PATH.with_suffix(".tmp")
            temp.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf8")
            temp.replace(CACHE_PATH)
            print(len(cache), flush=True)
        record = cache[digest]
        assert docs == record["evidence"]
        idx, valid = check(docs, record["raw"])
        answer = docs[idx] if valid else {}
        rows.append(
            dict(
                image=row["image"],
                gallery=row["gallery"],
                blur=row["blur"],
                first=pair[0],
                second=pair[1],
                truth=row["truth"],
                language=lang,
                question=question,
                request=digest,
                selected=json.loads(record["raw"])["id"],
                verified=valid,
                answer=answer.get("disease", ""),
                zh=answer.get("zh", ""),
                source=answer.get("source", ""),
            )
        )
    with (ROOT / "results/conflicts.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for language in ("普通话", "粤语"):
        group = [r for r in rows if r["language"] == language]
        print(
            language,
            len(group),
            "second",
            sum(r["selected"] == 2 for r in group),
            "verified",
            sum(r["verified"] for r in group),
            "correct",
            sum(r["answer"] == r["truth"] for r in group),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", action="store_true")
    main(parser.parse_args().collect)
