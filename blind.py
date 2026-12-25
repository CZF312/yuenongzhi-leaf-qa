"""Export blinded response sheets and validate one completed copy at a time."""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
import random

from conflicts import signs
from leaf import BANK, ROOT, X, followup
from retrieval import CORPUS
from stress import LOW

FOLDER = ROOT / "blind"
FIELDS = ["编号", "任务", "问题", "可用资料", "回答", "原文摘录", "出处"]
RATINGS = ["综合等级", "回答所问", "引文支持", "作物适用", "暂缓恰当", "备注"]


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        writer.writerows(rows)


def material(row):
    code = row["code"]
    docs = [d for d in CORPUS if d["disease"] == code]
    if row["setting"] == "缺项":
        docs = [
            d
            for d in docs
            if d["crop"] != "番茄" or (d["kind"] == "care") != (row["intent"] == "管理")
        ]
    elif row["setting"] == "低覆盖" and code in LOW:
        docs = [d for d in docs if d["crop"] != "番茄"]
    return " / ".join(d["crop"] + " · " + d["zh"] for d in docs) or "无同病名资料"


def pool():
    groups = defaultdict(list)
    for n, row in enumerate(read(ROOT / "results/stress.csv"), start=2):
        question = "指定番茄" + BANK[row["code"]]["name"] + "。" + row["question"]
        entry = ("检索", question, material(row), row["zh"] or "暂缓", row["quote"], row["source"])
        groups[entry].append(("stress.csv", n, row["setting"], row["mode"]))
    for n, row in enumerate(read(ROOT / "results/conflicts.csv"), start=2):
        docs = signs(sorted([row["first"], row["second"]]))
        choices = " / ".join(BANK[d["disease"]]["name"] + " · " + d["zh"] for d in docs)
        doc = next((d for d in docs if d["disease"] == row["answer"]), None)
        answer = BANK[row["answer"]]["name"] + " · " + row["zh"] if doc else "暂缓"
        entry = (
            "观察匹配",
            row["question"],
            choices,
            answer,
            doc["quote"] if doc else "",
            row["source"],
        )
        groups[entry].append(("conflicts.csv", n, row["language"], "qwen"))
    entries = list(groups)
    random.Random(641).shuffle(entries)
    return {f"R{i:03d}": (entry, groups[entry]) for i, entry in enumerate(entries, 1)}


def export(groups):
    FOLDER.mkdir(exist_ok=True)
    sheet = FOLDER / "ratings.csv"
    if sheet.exists() and any(row.get(k) for row in read(sheet) for k in RATINGS):
        raise ValueError("请先另存并移出已经填写的 ratings.csv")
    write(
        sheet,
        FIELDS + RATINGS,
        ([idx, *entry, *([""] * len(RATINGS))] for idx, (entry, _) in groups.items()),
    )
    write(
        FOLDER / "key.csv",
        ["编号", "结果文件", "行号", "条件", "方法"],
        ([idx, *item] for idx, (_, items) in groups.items() for item in items),
    )
    print("去重后待评", len(groups))


def image_ids():
    images = sorted({int(r["image"]) for r in read(ROOT / "results/test.csv")})
    random.Random(502).shuffle(images)
    return {f"L{i:03d}": image for i, image in enumerate(images, 1)}


def prepare_photos(index, target):
    from PIL import Image

    source = read(index)
    ids = image_ids()
    for image in ids.values():
        if source[image]["group"] != X["group"][image]:
            raise ValueError("照片索引与期末实验分组不一致")
    target.mkdir(parents=True, exist_ok=False)
    for idx, image in ids.items():
        with Image.open(index.parent / source[image]["path"]) as photo:
            photo.convert("RGB").save(target / f"{idx}.png")
    write(target / "observations.csv", ["编号", "观察", "备注"], ([idx, "", ""] for idx in ids))
    (target / "说明.txt").write_text(
        "请在查看模型输出和病名之前，独立打开编号相同的照片，填写 observations.csv 的观察列。\n"
        "仅记录照片中能看见的特征，可填同心轮纹、灰绿色边缘、中心脱落、绒状霉层、灰白色中心。"
        "多项用顿号分隔，也可以填看不清或均未见。其他细节写入备注。请保留编号并以 UTF-8 保存。\n"
        "图像来自 David P. Hughes 和 Marcel Salathé 的 PlantVillage，已重新编号并转存 PNG。\n"
        "https://github.com/spMohanty/PlantVillage-Dataset  CC BY-SA 3.0\n"
        "https://creativecommons.org/licenses/by-sa/3.0/\n",
        encoding="utf-8-sig",
    )


def replay_observations(path):
    ids = image_ids()
    clues = {item["observations"][0]: code for code, item in BANK.items()}
    labels = {}
    for row in read(path):
        idx = row["编号"]
        if idx not in ids:
            raise ValueError(f"{idx} 编号重复或未知")
        value = row["观察"].strip()
        parts = {v.strip() for v in value.split("、")}
        if value not in ("看不清", "均未见") and not parts.issubset(clues):
            raise ValueError(f"{idx} 缺少观察或用词不在选项中")
        labels[str(ids.pop(idx))] = clues.get(value, "")
    if ids:
        raise ValueError(f"缺少 {len(ids)} 张叶片的观察")
    counts = Counter()
    for row in read(ROOT / "results/test.csv"):
        answer = row["joint"]
        pair = row["top1"], row["top2"]
        clue = labels[row["image"]]
        if not answer and clue in pair and followup(pair, clue)[3]:
            answer = clue
        if not answer:
            counts["暂缓"] += 1
        else:
            counts["答对" if answer == row["truth"] else "答错"] += 1
    print("单一明确观察叶片数", sum(bool(x) for x in labels.values()), dict(counts))


def score(groups, path):
    pending = set(groups)
    counts = defaultdict(Counter)
    for row in read(path):
        idx = row["编号"]
        if idx not in pending or tuple(row[k] for k in FIELDS[1:]) != groups[idx][0]:
            raise ValueError(f"{idx} 编号重复、未知或题面已变动")
        pending.remove(idx)
        deferred = row["回答"] == "暂缓"
        grade = row["综合等级"]
        if grade not in (["O"] if deferred else ["C", "P", "H"]):
            raise ValueError(f"{idx} 缺少等级或与作答状态不符")
        for k in RATINGS[1:5]:
            applies = deferred == (k == "暂缓恰当")
            if row[k] not in (["0", "1"] if applies else ["", "NA"]):
                raise ValueError(f"{idx} 请检查 {k}")
        for _, _, setting, mode in groups[idx][1]:
            total = counts[setting, mode]
            total["总题数"] += 1
            total[grade] += 1
            for k in RATINGS[1:5]:
                if row[k] == "1":
                    total[k] += 1
    if pending:
        raise ValueError(f"缺少 {len(pending)} 条评分")
    for key, values in sorted(counts.items()):
        print(*key, dict(values))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--score", type=Path)
    options.add_argument("--photos", nargs=2, type=Path, metavar=("INDEX", "DIRECTORY"))
    options.add_argument("--observations", type=Path)
    args = parser.parse_args()
    if args.score:
        score(pool(), args.score)
    elif args.photos:
        prepare_photos(*args.photos)
    elif args.observations:
        replay_observations(args.observations)
    else:
        export(pool())
