#!/usr/bin/env python3
"""Public acquisition/design for the frozen Note24 Covertype application.

This module is outside the protected mechanism. Its public design uses only
the designated development rows. Raw source bytes and role arrays stay in the
local work area; public model parameters and source provenance are deliverable.
"""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import math
import time
import urllib.request
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
RAW = BASE / "local_data"
PUBLIC = BASE / "public"
SOURCE_URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/covtype/covtype.data.gz"
EXPECTED_COMPRESSED_SHA256 = "614360d0257557dd1792834a85a1cdebfadc3c4f30b011d56afee7ffb5b15771"
N_SOURCE = 581012
SEED = 2401
DEPTH = 3
SCORE_SCALE = 4096
SCORE_LIMIT = 1048576

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def dump(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")

def roles():
    order = np.random.Generator(np.random.PCG64(SEED)).permutation(N_SOURCE)
    return {"public_development": order[:20000],
            "training": order[20000:220000],
            "assessment": order[220000:420000],
            "unused": order[420000:]}

def acquire():
    if not (BASE / "protocol_lock.json").exists():
        raise RuntimeError("Protocol must be locked before source-body acquisition")
    RAW.mkdir(parents=True, exist_ok=True)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    target = RAW / "covtype.data.gz"
    if not target.exists():
        with urllib.request.urlopen(SOURCE_URL, timeout=60) as response:
            with target.open("wb") as out:
                while block := response.read(1024 * 1024):
                    out.write(block)
    digest = sha(target)
    if digest != EXPECTED_COMPRESSED_SHA256:
        raise RuntimeError("Source checksum differs from the independently pinned archive")
    provenance = {"source_url": SOURCE_URL, "compressed_sha256": digest,
        "compressed_bytes": target.stat().st_size,
        "source_doi": "10.24432/C50K5N", "source_license": "CC BY 4.0 (UCI metadata)",
        "dataset": "Covertype", "records": N_SOURCE, "features": 54,
        "source_hash_scope": "Public acquisition provenance; not a hash released by the protected-record mechanism.",
        "sampling_scope": "Spatial benchmark; source does not establish iid ecological sampling."}
    dump(PUBLIC / "source_provenance.json", provenance)
    return provenance

def source_array():
    cache = RAW / "covtype_int32.npy"
    if not cache.exists():
        with gzip.open(RAW / "covtype.data.gz", "rt") as handle:
            arr = np.loadtxt(handle, delimiter=",", dtype=np.int32)
        if arr.shape != (N_SOURCE, 55):
            raise RuntimeError("Public source has an unexpected schema")
        np.save(cache, arr, allow_pickle=False)
    return np.load(cache, mmap_mode="r", allow_pickle=False)

def score_ticks(X, model):
    """Frozen, row-separable floating score followed by declared integer rounding."""
    X = np.asarray(X)
    score = np.zeros(len(X), dtype=np.float64)
    means, scales, coef = model["means"], model["scales"], model["coef"]
    # Fixed feature order; no batch-size-dependent BLAS reduction.
    for j in range(54):
        score += ((X[:, j].astype(np.float64) - means[j]) / scales[j]) * coef[j]
    score += model["intercept"]
    score = np.where(np.isfinite(score), score, 0.0)
    score = np.clip(score * SCORE_SCALE, -SCORE_LIMIT, SCORE_LIMIT)
    return np.rint(score).astype(np.int64)

def heap_tree(estimator, name):
    """Export integer-threshold tests; public empty extensions always go left."""
    tree = estimator.tree_
    rows = []
    def visit(src, heap, depth):
        if depth == DEPTH:
            return
        if src < 0 or tree.children_left[src] < 0:
            row = {"heap": heap, "feature": -1, "threshold": 0, "always_left": True}
            left = right = -1
        else:
            row = {"heap": heap, "feature": int(tree.feature[src]),
                   "threshold": math.floor(float(tree.threshold[src])), "always_left": False}
            left, right = int(tree.children_left[src]), int(tree.children_right[src])
        rows.append(row)
        visit(left, 2 * heap + 1, depth + 1)
        visit(right, 2 * heap + 2, depth + 1)
    visit(0, 0, 0)
    rows.sort(key=lambda x: x["heap"])
    assert len(rows) == 2 ** DEPTH - 1
    return {"name": name, "depth": DEPTH, "finest_cells": 2 ** DEPTH,
            "nodes": rows, "query_tie": "integer value <= threshold goes left"}

def route(X, tree, score_model=None):
    values = score_ticks(X, score_model).reshape(-1, 1) if score_model is not None else np.asarray(X)
    rows = tree["nodes"]
    features = np.array([max(0, row["feature"]) for row in rows], dtype=np.int64)
    thresholds = np.array([row["threshold"] for row in rows], dtype=np.int64)
    always = np.array([row["always_left"] for row in rows], dtype=bool)
    nodes = np.zeros(len(values), dtype=np.int64)
    indices = np.arange(len(values))
    for _ in range(tree["depth"]):
        go_left = always[nodes] | (values[indices, features[nodes]] <= thresholds[nodes])
        nodes = 2 * nodes + 1 + (~go_left).astype(np.int64)
    return nodes - (2 ** tree["depth"] - 1)

def fit_public():
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier
    from threadpoolctl import threadpool_limits
    import sklearn
    if (PUBLIC / "models.json").exists():
        raise RuntimeError("Public models already frozen; do not overwrite")
    data = source_array()
    role = roles()
    dev = np.asarray(data[role["public_development"]])
    X, y = dev[:, :54], (dev[:, 54] == 2).astype(np.int8)
    start = time.perf_counter()
    with threadpool_limits(limits=1):
        scaler = StandardScaler().fit(X)
        Z = scaler.transform(X)
        fit = LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000,
            tol=1e-8, random_state=SEED, fit_intercept=True).fit(Z, y)
        if np.max(fit.n_iter_) >= 1000:
            raise RuntimeError("Public logistic fit reached the predeclared iteration cap")
        score = {"means": scaler.mean_.tolist(), "scales": scaler.scale_.tolist(),
                 "coef": fit.coef_[0].tolist(), "intercept": float(fit.intercept_[0]),
                 "score_scale": SCORE_SCALE, "score_limit": SCORE_LIMIT,
                 "rounding": "nearest integer, ties to even after clipping",
                 "evaluation": "float64, fixed left-to-right feature loop, intercept last"}
        if not all(math.isfinite(v) for key in ["means", "scales", "coef"] for v in score[key]):
            raise RuntimeError("Nonfinite public parameters")
        ticks = score_ticks(X, score).reshape(-1, 1)
        scalar = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=100,
            criterion="gini", random_state=SEED).fit(ticks, y)
        ordinary = DecisionTreeClassifier(max_depth=DEPTH, min_samples_leaf=100,
            criterion="gini", random_state=SEED).fit(X, y)
    model = {"schema": "note24-public-trees-v1", "fixed_encoder": "identity on 54 integer fields",
        "public_development_n": len(X), "score_model": score,
        "score_tree": heap_tree(scalar, "public_logistic_score"),
        "ordinary_tree": heap_tree(ordinary, "all_coordinate_cart"),
        "native_G_control": {"references": [0, 1], "encoded_dimension": 1,
            "native_covariance": "1/2", "native_gaussian_c": 1,
            "native_ridge": "lambda_star = e_hat + 1 > 0, as defined in G",
            "predicate": "A_lambda_star(score_ticks/4096) <= A_lambda_star(threshold/4096)",
            "compiled_predicate": "score_ticks <= threshold",
            "justification": "strict monotonicity for every positive ridge; no numerical fixed-point solve required for this predicate",
            "scope": "native reconstruction-threshold predicate, not a discrepancy or affinity"},
        "public_design_cost": {"elapsed_seconds": time.perf_counter() - start,
            "logistic_iterations": int(fit.n_iter_[0]), "labelled_rows": len(X),
            "sklearn": sklearn.__version__, "numpy": np.__version__, "thread_limit": 1},
        "protected_rows_used": False}
    # Public-only scalar/batch replay. This check does not inspect protected rows.
    assert np.array_equal(score_ticks(X[:32], score), np.array([score_ticks(row[None, :], score)[0] for row in X[:32]]))
    for tr, sm in [(model["score_tree"], score), (model["ordinary_tree"], None)]:
        assert np.all((route(X, tr, sm) >= 0) & (route(X, tr, sm) < 8))
    dump(PUBLIC / "models.json", model)
    dump(PUBLIC / "role_manifest.json", {"generator": "numpy.Generator(PCG64)", "seed": SEED,
        "source_row_index": "zero based", "source_n": N_SOURCE,
        "role_counts": {k: len(v) for k, v in role.items()},
        "role_index_sha256": {k: hashlib.sha256(np.asarray(v, dtype='<i8').tobytes()).hexdigest() for k, v in role.items()},
        "stratification": "none", "source_historical_split_used": False,
        "identities": "fixed public row slots; replacing protected feature/target values does not change roles"})
    return {"public_models_sha256": sha(PUBLIC / "models.json"),
            "public_development_rows": len(X), "protected_rows_used_by_design": False,
            "public_design_seconds": model["public_design_cost"]["elapsed_seconds"]}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["acquire", "fit-public"])
    args = parser.parse_args()
    print(json.dumps(acquire() if args.command == "acquire" else fit_public(), indent=2))
