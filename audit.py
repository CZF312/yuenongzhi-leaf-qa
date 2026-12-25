"""Summarize the paired predictions, resampling whole leaves instead of rows."""

import csv
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parent / "results"


def rows(name):
    with (RESULTS / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def paired_changes(test):
    original = {(r["gallery"], r["image"]): r for r in test if r["blur"] == "0"}
    ids = sorted({r["image"] for r in test})
    indices = {name: i for i, name in enumerate(ids)}
    # Each leaf contributes all five comparisons on the same fixed galleries.
    change = np.full((len(ids), 5), np.nan)
    switched = change.copy()
    for row in test:
        if row["blur"] == "0":
            continue
        before = original[row["gallery"], row["image"]]
        loc = indices[row["image"]], int(row["gallery"])
        assert np.isnan(change[loc]) and before["truth"] == row["truth"]
        change[loc] = int(row["truth"] == row["top1"]) - int(before["truth"] == before["top1"])
        switched[loc] = row["top1"] != before["top1"]
    assert np.isfinite(change).all()
    rng = np.random.default_rng(641)
    draws = rng.integers(len(ids), size=(10000, len(ids)))
    for label, values in [("accuracy change (pp)", change), ("switched (%)", switched)]:
        means = values.mean(axis=1)[draws].mean(axis=1)
        print(label, round(100 * values.mean(), 3), np.percentile(100 * means, [2.5, 97.5]))


def sweep(test):
    validation = [float(row["gap"]) for row in rows("validation.csv")]
    gaps = np.array([float(row["gap"]) for row in test])
    correct = np.array([r["truth"] == r["top1"] for r in test])
    print("percentile threshold answered correct accuracy_answered propagation")
    for q in (0, 10, 20, 30, 40, 50):
        threshold = np.percentile(validation, q) if q else 0
        keep = gaps >= threshold
        print(
            q,
            round(threshold, 6),
            keep.sum(),
            correct[keep].sum(),
            round(correct[keep].mean(), 6),
            round((~correct[keep]).sum() / (~correct).sum(), 6),
        )


if __name__ == "__main__":
    test = rows("test.csv")
    paired_changes(test)
    sweep(test)
