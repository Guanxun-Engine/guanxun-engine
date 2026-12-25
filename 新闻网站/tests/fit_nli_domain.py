"""Fit a small symmetric classification head on frozen mDeBERTa logits; keep test cases out of fitting."""

import csv
import json
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import local_nli as nli


def main():
    with (
        Path(__file__)
        .with_name("nli_domain_cases.tsv")
        .open(encoding="utf-8-sig") as stream
    ):
        rows = list(csv.DictReader(stream, delimiter="\t"))
    x, y = [], []
    labels = ["aligned", "opposite", "unclear"]
    for row in rows:
        if row["split"] != "fit":
            continue
        premise, pair, known = nli.domain_input(row["metric"], "平台", row["text"])
        assert known, row["metric"]
        features, _, _ = nli.infer(premise, *pair)
        label = labels.index(row["label"])
        x.extend([features, features[[2, 3, 0, 1]]])
        y.extend([label, 1 - label if label < 2 else 2])
    x = np.asarray(x)
    truth = np.eye(3)[y]
    w = np.zeros((4, 3))
    bias = np.zeros(3)
    for _ in range(1000):
        score = x @ w + bias
        prob = np.exp(score - score.max(axis=1, keepdims=True))
        error = prob / prob.sum(axis=1, keepdims=True) - truth
        w -= 0.2 * (x.T @ error / len(x) + 0.012 * w)
        bias -= 0.2 * error.mean(axis=0)
    config = dict(
        version="domain-head-v1",
        model_revision=nli.REVISION,
        fit_cases=len(x) // 2,
        weights=w.tolist(),
        bias=bias.tolist(),
        minimum=0.54,
        min_entailment=0.23,
    )
    nli.CALIBRATION.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    for split in ["fit", "test"]:
        cases = [r for r in rows if r["split"] == split]
        matches = 0
        issued = 0
        correct_calls = 0
        for r in cases:
            status = nli.judge(r["text"], r["metric"], "平台", 1)["status"]
            matches += status == r["label"]
            issued += status != "unclear"
            correct_calls += status != "unclear" and status == r["label"]
            if split == "test" and status != r["label"]:
                print("miss", r["metric"], r["label"], status)
        print(split, len(cases), matches, issued, correct_calls)


if __name__ == "__main__":
    main()
