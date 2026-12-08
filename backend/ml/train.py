"""Rebuild data-only models and an honest held-out evaluation. Run as python -m ml.train."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import urllib.request
import zipfile

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC
from threadpoolctl import threadpool_limits

from app.detection.features import DIM, URL_FEATURES, sms_counts, template, url_numbers
from app.detection.messages import normalize
from app.detection.urls import parse
from app.detection.statistical import margin

DIR = Path(__file__).resolve().parent
SEED = 4103
SOURCES = {
    "sms": (
        "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip",
        "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3",
        "SMSSpamCollection",
    ),
    "url": (
        "https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip",
        "0a639fd03aea6308c5b1c10c92aa23c2ce1505447a9137271865cd0badc9a59a",
        "PhiUSIIL_Phishing_URL_Dataset.csv",
    ),
}


def acquire(kind, cache):
    url, expected, member = SOURCES[kind]
    path = cache / (kind + ".zip")
    if not path.exists():
        with urllib.request.urlopen(url, timeout=60) as r:
            blob = r.read(32 * 1024**2 + 1)
        if len(blob) > 32 * 1024**2 or sha256(blob).hexdigest() != expected:
            raise ValueError("Unexpected source archive")
        path.write_bytes(blob)
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Dataset checksum mismatch")
    with zipfile.ZipFile(path) as z:
        return z.read(member).decode("utf-8-sig")


def groups_for_sms(rows):
    # Deterministic union of exact redacted templates and highly similar word-bigram sets.
    templates = [template(text) for text, _ in rows]
    parent = list(range(len(rows)))
    first = {}
    inverted = defaultdict(list)
    seen = []

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        a, b = root(i), root(j)
        parent[max(a, b)] = min(a, b)

    for i, t in enumerate(templates):
        if t in first:
            join(i, first[t])
        else:
            first[t] = i
        words = t.split()
        grams = set(zip(words, words[1:]))
        seen.append(grams)
        if len(grams) < 5:
            continue
        candidates = set(j for g in grams for j in inverted[g])
        for j in candidates:
            other = seen[j]
            if min(len(grams), len(other)) >= 0.8 * max(len(grams), len(other)) and len(
                grams & other
            ) >= 0.8 * len(grams | other):
                join(i, j)
        for g in grams:
            inverted[g].append(i)
    return [templates[root(i)] for i in range(len(rows))]


def partition(group):
    n = (
        int.from_bytes(sha256((str(SEED) + "|" + group).encode()).digest()[:8], "big")
        % 100
    )
    return 0 if n < 70 else 1 if n < 85 else 2


def prepare(kind, data):
    unique = {}
    conflicts = set()
    raw = invalid = duplicates = 0
    if kind == "sms":
        records = (
            (line.split("\t", 1)[1], line.split("\t", 1)[0])
            for line in data.splitlines()
            if "\t" in line
        )
    else:
        records = ((r["URL"], r["label"]) for r in csv.DictReader(io.StringIO(data)))
    for content, label in records:
        raw += 1
        try:
            if kind == "sms":
                key = normalize(content)
                y = {"ham": 0, "spam": 1}[label]
                group = ""
                if not key:
                    raise ValueError()
            else:
                a = parse(content)
                key = a.canonical
                y = {"1": 0, "0": 1}[label]
                group = a.domain or a.host
            if key in unique:
                duplicates += 1
                if unique[key][1] != y:
                    conflicts.add(key)
            else:
                unique[key] = (content, y, group)
        except (ValueError, KeyError, UnicodeError):
            invalid += 1
    records = [v for k, v in sorted(unique.items()) if k not in conflicts]
    rows = [(t, y) for t, y, g in records]
    groups = groups_for_sms(rows) if kind == "sms" else [g for t, y, g in records]
    split = np.array([partition(g) for g in groups])
    gs = [{g for g, s in zip(groups, split) if s == k} for k in (0, 1, 2)]
    assert not (gs[0] & gs[1] or gs[0] & gs[2] or gs[1] & gs[2])
    meta = {
        "source_rows": raw,
        "invalid": invalid,
        "duplicate_rows": duplicates,
        "conflicting_keys_removed": len(conflicts),
        "usable": len(rows),
        "distinct_groups": len(set(groups)),
        "groups_per_split": [len(v) for v in gs],
        "overlap": 0,
    }
    return rows, split, meta


def matrix(kind, rows):
    if kind == "url":
        return np.asarray([url_numbers(t) for t, _ in rows], dtype=float)
    values = []
    cols = []
    indptr = [0]
    for t, _ in rows:
        for col, n in sorted(sms_counts(t).items()):
            cols.append(col)
            values.append(n)
        indptr.append(len(cols))
    return csr_matrix((values, cols, indptr), shape=(len(rows), DIM), dtype=float)


def metrics(y, p, names):
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel().tolist()
    return {
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "false_positive_rate": fp / (tn + fp),
        "false_negative_rate": fn / (fn + tp),
        "report": classification_report(
            y, p, labels=[0, 1], target_names=names, output_dict=True, zero_division=0
        ),
    }


def candidates():
    return {
        "logistic": LogisticRegression(C=4, max_iter=400, random_state=SEED),
        "linear_svm": LinearSVC(C=1, dual="auto", max_iter=2000, random_state=SEED),
    }


def train(kind, cache, out):
    rows, split, meta = prepare(kind, acquire(kind, cache))
    x = matrix(kind, rows)
    y = np.array([label for _, label in rows])
    train_mask, valid, test = [split == k for k in (0, 1, 2)]
    pool = ~test

    def transformer():
        return (
            TfidfTransformer(sublinear_tf=True) if kind == "sms" else StandardScaler()
        )

    transform = transformer()
    tr = transform.fit_transform(x[train_mask])
    va = transform.transform(x[valid])
    names = ["ham", "spam"] if kind == "sms" else ["legitimate", "phishing"]
    comparison = {}
    for name, model in candidates().items():
        model.fit(tr, y[train_mask])
        comparison[name] = metrics(y[valid], model.predict(va), names)
    selected = max(
        comparison, key=lambda n: comparison[n]["report"]["macro avg"]["f1-score"]
    )
    transform = transformer()
    fitter = candidates()[selected]
    fitter.fit(transform.fit_transform(x[pool]), y[pool])
    pred = fitter.predict(transform.transform(x[test]))
    heldout = metrics(y[test], pred, names)
    artifact = {
        "format": 1,
        "kind": kind,
        "version": "2026.12-v1",
        "model": selected,
        "coef": fitter.coef_[0].tolist(),
        "intercept": float(fitter.intercept_[0]),
    }
    if kind == "sms":
        artifact["idf"] = transform.idf_.tolist()
    else:
        artifact.update(
            mean=transform.mean_.tolist(),
            scale=transform.scale_.tolist(),
            features=URL_FEATURES,
        )
    checks = np.flatnonzero(test)
    # Every held-out prediction must be reproduced without scikit-learn.
    assert all(
        (margin(kind, rows[i][0], artifact) >= 0) == p for i, p in zip(checks, pred)
    )
    blob = json.dumps(artifact, separators=(",", ":"), allow_nan=False).encode()
    (out / (kind + ".json")).write_bytes(blob)
    result = {
        **meta,
        "labels": names,
        "validation_candidates": comparison,
        "selected": selected,
        "test": heldout,
        "seed": SEED,
        "source_url": SOURCES[kind][0],
        "archive_sha256": SOURCES[kind][1],
        "version": artifact["version"],
        "split_class_counts": {
            n: np.bincount(y[split == i], minlength=2).tolist()
            for i, n in enumerate(["train", "validation", "test"])
        },
        "artifact_bytes": len(blob),
        "artifact_sha256": sha256(blob).hexdigest(),
        "inference_parity_cases": len(checks),
    }
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    a.output.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=1):
        results = {}
        for kind in SOURCES:
            results[kind] = train(kind, a.cache, a.output)
            print(
                kind,
                results[kind]["selected"],
                results[kind]["test"]["confusion_matrix"],
                flush=True,
            )
    (a.output / "evaluation.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        "Trusted release SHA-256 pins:",
        {k: v["artifact_sha256"] for k, v in results.items()},
    )


if __name__ == "__main__":
    main()
