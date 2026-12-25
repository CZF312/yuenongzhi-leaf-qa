"""Export blinded sheets, replay each reviewer and compare paired judgments."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import random

from conflicts import signs
from evaluate import summarize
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
    observations = Counter()
    for row in read(path):
        idx = row["编号"]
        if idx not in ids:
            raise ValueError(f"{idx} 编号重复或未知")
        value = row["观察"].strip()
        parts = {v.strip() for v in value.split("、")}
        if value not in ("看不清", "均未见") and not parts.issubset(clues):
            raise ValueError(f"{idx} 缺少观察或用词不在选项中")
        labels[str(ids.pop(idx))] = clues.get(value, "")
        observations[value] += 1
    if ids:
        raise ValueError(f"缺少 {len(ids)} 张叶片的观察")
    rows = read(ROOT / "results/test.csv")
    flow = Counter()
    for row in rows:
        row["direct"] = row["checked"] = row["joint"]
        if row["joint"]:
            continue
        pair = row["top1"], row["top2"]
        clue = labels[row["image"]]
        if not clue:
            flow["无单一线索"] += 1
        elif clue not in pair:
            flow["不在前二"] += 1
        else:
            row["direct"] = clue
            if followup(pair, clue)[3]:
                row["checked"] = clue
                flow["通过核验"] += 1
            else:
                flow["未通过核验"] += 1
    added = [r for r in rows if r["checked"] and not r["joint"]]
    return {
        "观察分布": observations,
        "单一明确观察叶片数": sum(bool(x) for x in labels.values()),
        "首轮暂缓去向": flow,
        "核验新增作答涉及叶片数": len({r["image"] for r in added}),
        "核验新增作答中纠正错误首选": sum(r["top1"] != r["truth"] == r["checked"] for r in added),
        "策略": summarize(rows, ("joint", "direct", "checked")),
    }


def tally(total, row):
    total["总题数"] += 1
    total[row["综合等级"]] += 1
    for k in RATINGS[1:5]:
        if row[k] == "1":
            total[k] += 1


def score(groups, path):
    pending = set(groups)
    unique = defaultdict(Counter)
    counts = defaultdict(dict)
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
        tally(unique["合计"], row)
        tally(unique[row["任务"]], row)
        for _, _, setting, mode in groups[idx][1]:
            tally(counts[setting].setdefault(mode, Counter()), row)
    if pending:
        raise ValueError(f"缺少 {len(pending)} 条评分")
    return {"去重题面": unique, "原实验分组": counts}


def agreement(pairs):
    """Unweighted Cohen's kappa for paired, nominal judgments, keyed by item ID."""
    n = len(pairs)
    first = Counter(a for a, _ in pairs.values())
    second = Counter(b for _, b in pairs.values())
    matrix = defaultdict(Counter)
    differences = []
    for idx, (a, b) in pairs.items():
        matrix[a][b] += 1
        if a != b:
            differences.append(idx)
    matches = n - len(differences)
    expected = sum(first[k] * second[k] for k in first)
    denominator = n * n - expected
    return {
        "配对数": n,
        "一致数": matches,
        "一致率": matches / n if n else None,
        "期望一致率": expected / (n * n) if n else None,
        "kappa": (matches * n - expected) / denominator if denominator else None,
        "交叉表（行甲列乙）": matrix,
        "分歧编号": sorted(differences),
    }


def observation_key(value):
    """A multi-select answer is one unordered combination per photograph."""
    return "、".join(sorted({part.strip() for part in value.split("、")}))


def compare(first, second):
    # Both sets have passed the ID, question and field validation in report().
    result = {}
    for filename, fields in [("observations.csv", ["观察"]), ("ratings.csv", RATINGS[:-1])]:
        second_rows = {r["编号"]: r for r in read(second / filename)}
        first_rows = read(first / filename)
        for field in fields:
            pairs = {}
            for row in first_rows:
                idx = row["编号"]
                left, right = row[field].strip(), second_rows[idx][field].strip()
                if field == "观察":
                    left, right = observation_key(left), observation_key(right)
                elif left in ("", "NA") and right in ("", "NA"):
                    continue
                pairs[idx] = (left, right)
            result[field] = agreement(pairs)
            if field == "综合等级":
                result["已答项等级"] = agreement({i: p for i, p in pairs.items() if p[0] != "O"})
    return result


def report():
    first = FOLDER / "submitted"
    second = FOLDER / "submitted_b"
    groups = pool()
    reports = {}
    for folder, name in [(first, "blind.json"), (second, "blind_b.json")]:
        reports[name] = {
            "叶片观察": replay_observations(folder / "observations.csv"),
            "文本评分": score(groups, folder / "ratings.csv"),
        }
    reports["agreement.json"] = compare(first, second)
    for name, result in reports.items():
        dest = ROOT / "results" / name
        temp = dest.with_suffix(".tmp")
        temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
        temp.replace(dest)
        print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--score", type=Path)
    options.add_argument("--photos", nargs=2, type=Path, metavar=("INDEX", "DIRECTORY"))
    options.add_argument("--observations", type=Path)
    options.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        report()
    elif args.score:
        print(json.dumps(score(pool(), args.score), ensure_ascii=False, indent=2))
    elif args.photos:
        prepare_photos(*args.photos)
    elif args.observations:
        print(json.dumps(replay_observations(args.observations), ensure_ascii=False, indent=2))
    else:
        export(pool())
