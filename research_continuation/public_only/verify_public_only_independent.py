#!/usr/bin/env python3
"""Independent exact check; imports neither producer nor frozen primitives.

Public optimality uses exhaustive pruning enumeration and direct randomized
prediction distributions. Assessment uses only retained private outputs.
Optional source replay parses/routs only predeclared public-development rows.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as F
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
assertions = 0


def check(condition):
    global assertions
    assertions += 1
    if not condition:
        raise AssertionError(f"Independent check failed at assertion {assertions}")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def unpack(value):
    if isinstance(value, dict):
        if set(value) <= {"numerator", "denominator", "decimal"} and "numerator" in value and "denominator" in value:
            return F(value["numerator"], value["denominator"])
        return {k: unpack(v) for k, v in value.items()}
    if isinstance(value, list):
        return [unpack(v) for v in value]
    return value


def read(path):
    return unpack(json.loads(Path(path).read_text()))


def law(model, cell):
    # Find the unique declared retained ancestor, independently of producer.
    covering = []
    for node, action in model["witness"]:
        depth = node.bit_length() - 1
        width = 8 >> depth
        start = (node - (1 << depth)) * width
        if start <= cell < start + width:
            covering.append(action)
    check(len(covering) == 1)
    action = covering[0]
    weights = {}
    k = len(model["codebook_ticks"])
    for j, tick in enumerate(model["codebook_ticks"]):
        output = F(tick, model["q"])
        weight = F(model["r"] if j == action else 1, model["r"] + k - 1)
        weights[output] = weights.get(output, F(0)) + weight
    check(sum(weights.values()) == 1)
    return weights


def losses(weights):
    return tuple(sum(probability * (F(y) - prediction) ** 2 for prediction, probability in weights.items()) for y in (0, 1))


def model_losses(model):
    return [losses(law(model, l)) for l in range(8)]


def integrate(coefficients, counts, n):
    return sum(coefficients[l][y] * counts[l][y] for l in range(8) for y in (0, 1)) / n


def interval(coefficients, counts, t=74, n=200000):
    center = integrate(coefficients, counts, n)
    radius = F(t, n) * sum(value for row in coefficients for value in row)
    return dict(center=center, radius=radius, lower=max(F(0), center-radius), upper=min(F(1), center+radius))


def prunings(node=1):
    result = [(node,)]
    if node < 8:
        result += [left + right for left in prunings(2*node) for right in prunings(2*node+1)]
    return result


def best_public_keys(counts):
    allowed = [p for p in prunings() if len(p) <= 4]
    node_counts = {}
    for node in range(1, 16):
        depth = node.bit_length() - 1
        width = 8 >> depth
        start = (node - (1 << depth)) * width
        node_counts[node] = [sum(counts[l][y] for l in range(start, start+width)) for y in (0, 1)]
    minima = {cap: None for cap in (1, 2, 4)}
    books = itertools.chain.from_iterable(itertools.combinations_with_replacement(range(11), k) for k in range(1, 5))
    evaluated = 0
    for book_id, ticks in enumerate(books):
        k = len(ticks)
        row_losses = []
        for selected in range(k):
            row_losses.append(tuple(sum(F(4 if j == selected else 1, k+3) * (F(y)-F(tick,10))**2 for j,tick in enumerate(ticks)) for y in (0,1)))
        costs = {node: min(sum(row[y]*cnt[y] for y in (0,1)) for row in row_losses) for node,cnt in node_counts.items()}
        for pruning in allowed:
            risk = sum(costs[node] for node in pruning) / 20000
            key = (risk, len(pruning), book_id)
            for cap in (1, 2, 4):
                if len(pruning) <= cap and (minima[cap] is None or key < minima[cap]):
                    minima[cap] = key
            evaluated += 1
    check(book_id + 1 == 1364)
    return minima, evaluated, len(allowed)


def verify_public_source(source, expected_counts):
    import numpy as np
    provenance = read(ROOT / "inputs/source_provenance.json")
    check(sha(source) == provenance["compressed_sha256"])
    indices = np.random.Generator(np.random.PCG64(2401)).permutation(581012)[:20000]
    manifest = read(ROOT / "inputs/role_manifest.json")
    check(hashlib.sha256(np.asarray(indices, dtype="<i8").tobytes()).hexdigest() == manifest["role_index_sha256"]["public_development"])
    chosen = set(int(x) for x in indices)
    models = read(ROOT / "inputs/public_models.json")
    score = models["score_model"]
    counts = [[[0, 0] for _ in range(8)] for _ in range(2)]
    parsed = 0
    with gzip.open(source, "rb") as stream:
        for index, line in enumerate(stream):
            if index not in chosen:
                continue
            row = [int(x) for x in line.split(b",")]
            check(len(row) == 55)
            s = 0.0
            for j in range(54):
                s = s + ((float(row[j])-score["means"][j])/score["scales"][j])*score["coef"][j]
            s = s + score["intercept"]
            if not math.isfinite(s):
                s = 0.0
            ticks = round(min(1048576.0, max(-1048576.0, s*4096)))
            target = int(row[54] == 2)
            for j, tree in enumerate((models["score_tree"], models["ordinary_tree"])):
                node = 0
                for _ in range(3):
                    rule = tree["nodes"][node]
                    value = ticks if j == 0 else row[max(0, rule["feature"])]
                    left = rule["always_left"] or value <= rule["threshold"]
                    node = 2*node + (1 if left else 2)
                counts[j][node-7][target] += 1
            parsed += 1
    check(parsed == 20000)
    check(counts == expected_counts)
    return {"public_rows_parsed_and_routed": parsed, "protected_or_unused_records_parsed": 0,
            "independent_scalar_score_and_routing": True}


def run(source=None):
    for lock_name in ("protocol_lock.json", "public_fit_lock.json"):
        lock = read(ROOT / lock_name)
        for filename, expected in lock["files"].items():
            check(sha(ROOT / filename) == expected)
    fits = read(ROOT / "results/public_only_models.json")
    retained = read(ROOT / "inputs/training_models.json")
    assessment = read(ROOT / "inputs/assessment_finest_release.json")["release"]
    results = read(ROOT / "results/assessment_results.json")
    refined = read(ROOT / "inputs/post_assessment_box_refinement.json")["finite_benchmark"]
    classes = {(r["tree_index"],r["leaf_cap"]):r for r in refined["families"]}
    class_rows = {(r["tree_index"],r["leaf_cap"]):r for r in results["public_only_fitted_risks_and_class_headroom"]}
    comparison_rows = {(r["tree_index"],r["leaf_cap"],r["private_training_mode"]):r for r in results["paired_program_comparisons"]}
    enumeration = []
    equality_rows = []
    for j in (0,1):
        counts = fits["public_histograms"][j]
        check(sum(sum(row) for row in counts) == 20000)
        minima, evaluated, partitions = best_public_keys(counts)
        enumeration.append({"tree_index":j,"prunings":partitions,"codebook_pruning_evaluations":evaluated})
        for cap in (1,2,4):
            pub = fits["trees"][j]["models"][str(cap)]
            pc = model_losses(pub)
            check(integrate(pc,counts,20000) == pub["public_empirical_risk"])
            check((pub["public_empirical_risk"],pub["used_leaves"],pub["codebook_id"]) == minima[cap])
            pi = interval(pc,assessment["noisy_counts"][j])
            check(pi == class_rows[j,cap]["public_only_risk"])
            check(max(F(0),pi["upper"]-classes[j,cap]["family_lower"]) == class_rows[j,cap]["public_only_class_regret_upper"])
            used = {"public_only":pub["used_leaves"]}
            equal = {}
            for mode in ("finest","all_nodes"):
                fitted = retained[mode]["trees"][j]["models"][str(cap)]
                qc = model_losses(fitted)
                row = comparison_rows[j,cap,mode]
                used[mode] = fitted["used_leaves"]
                same = all(law(pub,l) == law(fitted,l) for l in range(8))
                equal[mode] = same
                check(same == row["identical_prediction_distribution_on_every_finest_cell"])
                check((pc == qc) == row["identical_integrated_binary_loss_on_every_finest_cell"])
                check(interval(qc,assessment["noisy_counts"][j]) == row["private_risk_on_finest_assessment"])
                delta = [[pc[l][y]-qc[l][y] for y in (0,1)] for l in range(8)]
                center = integrate(delta,assessment["noisy_counts"][j],200000)
                radius = F(74,200000)*sum(abs(v) for pair in delta for v in pair)
                check(center == row["paired_center"])
                check(radius == row["paired_radius"])
                check(max(F(-1),center-radius) == row["paired_lower"])
                check(min(F(1),center+radius) == row["paired_upper"])
            equality_rows.append({"tree_index":j,"leaf_cap":cap,"used_leaves":used,"same_decoded_output_distribution":equal})
    # Independent exact corner enumeration validates signed paired envelopes,
    # including nonzero signed coefficients and cancellation cases.
    corner_checks = 0
    for difference in ((F(1,5),F(-1,10),F(0),F(3,10)), (F(0),)*4, (F(-1),F(1),F(-1,2),F(1,2))):
        corners = [sum(a*s for a,s in zip(difference,signs)) for signs in itertools.product((-1,1),repeat=4)]
        radius = sum(abs(a) for a in difference)
        check(min(corners) == -radius)
        check(max(corners) == radius)
        corner_checks += len(corners)
    source_result = verify_public_source(source,fits["public_histograms"]) if source else None
    return {
        "status":"passed", "assertions":assertions,
        "producer_modules_imported":False,
        "public_source_routing":source_result,
        "public_optimality_method":"Exhaustive pruning enumeration and exact direct randomized-response losses; no dynamic-program import.",
        "enumeration":enumeration,
        "equality_rows":equality_rows,
        "all_12_prediction_distribution_equalities_verified":all(all(r["same_decoded_output_distribution"].values()) for r in equality_rows),
        "synthetic_signed_corner_evaluations":corner_checks,
        "scope":"Exact fitting, distribution equality and retained-output arithmetic; no claim of fresh validation or population sampling.",
        "new_noise_or_private_release":False,
        "source_sha256":sha(Path(__file__)),
        "inputs_sha256":{str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/"inputs").glob("*.json"))},
        "public_models_sha256":sha(ROOT/"results/public_only_models.json"),
        "assessment_results_sha256":sha(ROOT/"results/assessment_results.json"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source",type=Path)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    result = run(args.source)
    text = json.dumps(result,sort_keys=True,indent=2)+"\n"
    if args.output:
        if args.output.exists():
            raise RuntimeError("Independent audit already exists; refusing overwrite.")
        args.output.write_text(text)
    print(text)
