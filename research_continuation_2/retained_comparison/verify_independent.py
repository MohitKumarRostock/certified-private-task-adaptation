#!/usr/bin/env python3
"""Independent exhaustive verification of the retained-release comparison.

Does not import the comparison producer, its optimizer, or the prospective
producer. Reads retained public/released artifacts only. No random draws.
"""
from __future__ import annotations

import argparse
import ast
from fractions import Fraction as F
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT.parents[1]
GATE = PACKAGE / "research_continuation/prospective_gate"
PRIMITIVES = PACKAGE / "research_continuation/prospective_audit/paired_headroom_independent.py"
spec = importlib.util.spec_from_file_location("retained_independent_enumerator", PRIMITIVES)
independent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(independent)
CAPS = (1, 2, 4)
assertions = 0


def check(condition, message):
    global assertions
    assertions += 1
    if not condition:
        raise AssertionError(message)


def read(path):
    return independent.unpack(json.loads(Path(path).read_text()))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(independent.pack(value), indent=2, sort_keys=True) + "\n"


def structure(partition, node=1):
    if node in partition:
        return (0,)
    left = [v for v in partition if set(independent.descendants(v, 8)) <= set(independent.descendants(2 * node, 8))]
    right = [v for v in partition if set(independent.descendants(v, 8)) <= set(independent.descendants(2 * node + 1, 8))]
    return (len(left), structure(left, 2 * node), structure(right, 2 * node + 1))


def enumerate_minima(counts, n=100000):
    partitions = independent.prunings(1, 8, 4)
    shapes = {p: structure(p) for p in partitions}
    totals = {v: [sum(counts[l][y] for l in independent.descendants(v, 8)) for y in (0, 1)] for v in range(1, 16)}
    best = {cap: None for cap in CAPS}
    evaluations = 0
    for book_id, ticks in enumerate(itertools.chain.from_iterable(itertools.combinations_with_replacement(range(11), k) for k in range(1, 5))):
        den, coefficients = independent.loss_rows(ticks, 10, 4)
        node = {}
        for v, pair in totals.items():
            action = min(range(len(ticks)), key=lambda a: (sum(coefficients[a][y] * pair[y] for y in (0, 1)), a))
            node[v] = (sum(coefficients[action][y] * pair[y] for y in (0, 1)), action)
        for partition in partitions:
            value = F(sum(node[v][0] for v in partition), den * n)
            key = (value, len(partition), book_id, shapes[partition])
            for cap in CAPS:
                if len(partition) <= cap and (best[cap] is None or key < best[cap]["key"]):
                    best[cap] = {"key": key, "value": value, "used_leaves": len(partition),
                        "codebook_id": book_id, "codebook_ticks": list(ticks),
                        "witness": [[v, node[v][1]] for v in partition]}
            evaluations += 1
    check(book_id + 1 == 1364, "full catalog")
    return best, evaluations


def decoded_law(model, cell):
    actions = [a for node, a in model["witness"] if cell in independent.descendants(node, 8)]
    check(len(actions) == 1, "complete disjoint cell action")
    weights = {}
    book = model["codebook_ticks"]
    for output, tick in enumerate(book):
        prediction = F(tick, model["q"])
        weights[prediction] = weights.get(prediction, F(0)) + F(model["r"] if output == actions[0] else 1, len(book) + model["r"] - 1)
    check(sum(weights.values()) == 1, "decoded probabilities sum to one")
    return [{"prediction": value, "probability": weights[value]} for value in sorted(weights)]


def loss_cells(model):
    return [tuple(sum(item["probability"] * (F(y) - item["prediction"]) ** 2 for item in decoded_law(model, cell)) for y in (0, 1)) for cell in range(8)]


def risk_interval(counts, cells, width):
    center = sum(cells[l][y] * counts[l][y] for l in range(8) for y in (0, 1)) / 100000
    allowance = F(width, 100000) * sum(sum(row) for row in cells)
    return {"center": center, "allowance": allowance,
            "lower": independent.clipped(center - allowance), "upper": independent.clipped(center + allowance)}


def model_valid(model, cap, j):
    check(model["tree_index"] == j and model["max_leaves"] == cap, "declared model family")
    check(model["q"] == 10 and model["r"] == 4 and model["public_depth"] == 3, "model query/catalog contract")
    check(model["used_leaves"] <= cap and len(model["witness"]) == model["used_leaves"], "model cap")
    check(1 <= len(model["codebook_ticks"]) <= 4 and model["codebook_ticks"] == sorted(model["codebook_ticks"]), "sorted catalog book")
    check(all(type(x) is int and 0 <= x <= 10 for x in model["codebook_ticks"]), "catalog grid")


def audit():
    lock = read(ROOT / "protocol_lock.json")
    for path, expected in lock["files"].items():
        check(sha(PACKAGE / path) == expected, "locked file " + path)
    check(lock["original_release_and_outcomes_already_known"] is True and lock["new_comparison_endpoints_computed"] is False, "retrospective local chronology")
    protocol = read(ROOT / "protocol.json")
    result = read(ROOT / "results/comparison_results.json")
    saved = read(ROOT / "results/assessment_selected_models.json")
    release = read(GATE / "results/assessment_release.json")
    public = read(GATE / "inputs/public_only_models.json")["trees"]
    check(result["protocol_lock_sha256"] == sha(ROOT / "protocol_lock.json"), "results bind lock")
    check(result["assessment_release_sha256"] == sha(GATE / "results/assessment_release.json"), "results bind retained release")
    check(saved["assessment_release_sha256"] == result["assessment_release_sha256"], "selected models bind release")
    check(result["status"] == protocol["status"], "retrospective status unchanged")
    constants = independent.verify_design_constants()
    check(constants["noise_threshold"] == 36 and constants["combined_count_width"] == 410, "original calibration exact")
    check(release["public"]["n"] == 100000 and len(release["noisy_counts"]) == 2, "retained release size")
    check(all(len(block) == 8 for block in release["noisy_counts"]), "eight finest cells")
    selections = [tree["models"] for tree in saved["trees"]]
    min_work = paired_work = diameter_work = 0
    all_equal = True
    saved_equal = {(item["tree_index"], item["leaf_cap"]): item for item in saved["decoded_law_comparisons"]}
    cells = {}
    for j in (0, 1):
        minima, work = enumerate_minima(release["noisy_counts"][j])
        min_work += work
        for cap in CAPS:
            a = selections[j][str(cap)]
            p = public[j]["models"][str(cap)]
            model_valid(a, cap, j)
            model_valid(p, cap, j)
            expected = minima[cap]
            for key in ("codebook_ticks", "codebook_id", "used_leaves", "witness"):
                check(a[key] == expected[key], "independent ERM and exact tie rule " + key)
            check(a["noisy_risk"] == expected["value"], "ERM noisy objective")
            equal = True
            for cell in range(8):
                law_p, law_a = decoded_law(p, cell), decoded_law(a, cell)
                equal = equal and law_p == law_a
                item = saved_equal[j, cap]["cells"][cell]
                check(item["public"] == law_p and item["assessment"] == law_a, "saved decoded laws")
                check(item["equal"] == (law_p == law_a), "cell equality flag")
            check(saved_equal[j, cap]["all_finest_cells_equal"] == equal, "complete-domain equality flag")
            all_equal = all_equal and equal
            cells[j, cap, "public"] = loss_cells(p)
            cells[j, cap, "assessment"] = loss_cells(a)
    rows = {(row["target"], row["tree_index"], row["leaf_cap"]): row for row in result["rows"]}
    check(len(rows) == len(result["rows"]) == 12, "complete twelve-row comparison")
    paired_cache, diameter_cache = {}, {}
    row_summaries = []
    for target, width, failure in (("assessment_sample", 36, F(1, 100)), ("full_finite_pool", 410, F(1, 20))):
        for j in (0, 1):
            counts = release["noisy_counts"][j]
            corners = {}
            for kind, sign in (("lower", -1), ("upper", 1)):
                corners[kind], work = enumerate_minima([[x + sign * width for x in pair] for pair in counts])
                min_work += work
            for cap in CAPS:
                row = rows[target, j, cap]
                check(row["count_width"] == width and row["joint_failure_upper"] == failure, "uniform event scope")
                check(row["decoded_laws_identical"] == saved_equal[j, cap]["all_finest_cells_equal"], "row equality binding")
                family = {kind: independent.clipped(corners[kind][cap]["value"]) for kind in ("lower", "upper")}
                check(row["finite_class_risk"] == family, "class interval independently enumerated")
                for name, model in (("public", public[j]["models"][str(cap)]), ("assessment", selections[j][str(cap)])):
                    actual = row["anchors"][name]
                    coefficients = cells[j, cap, name]
                    fitted = risk_interval(counts, coefficients, width)
                    check(actual["risk"] == fitted, "uniform selected/frozen risk interval")
                    key = (j, width, tuple(coefficients))
                    if key not in paired_cache:
                        paired_cache[key] = independent.exhaustive_extrema(counts, model, width, 100000)
                        paired_work += paired_cache[key]["signed_codebook_pruning_evaluations"]
                    expected = paired_cache[key]["bounds"][cap]
                    observed = actual["paired_finite_residual_improvement"]
                    for kind, offset in (("lower", 0), ("upper", 1)):
                        check(observed[kind] == expected[kind], "exhaustive paired " + kind)
                        attained = observed[kind + "_attaining_candidate"]
                        check(attained["unclipped"] == expected[kind + "_raw"], "unclipped paired " + kind)
                        model_valid(attained["witness"], cap, j)
                        endpoints = independent.candidate_difference(counts, model, attained["witness"], width, 100000, 8)
                        check(endpoints[offset] == attained["unclipped"], "paired witness attains endpoint")
                    separate = independent.clipped(fitted["upper"] - family["lower"])
                    paired_cont = independent.clipped(expected["upper"] + F(1, 400))
                    separate_cont = independent.clipped(separate + F(1, 400))
                    check(actual["paired_continuous_residual_improvement_upper"] == paired_cont, "continuous paired bridge")
                    check(actual["separate_finite_residual_improvement_upper"] == separate and actual["separate_continuous_residual_improvement_upper"] == separate_cont, "separate interval comparison")
                    for prefix, value in (("paired_finite", expected["upper"]), ("paired_continuous", paired_cont), ("separate_finite", separate), ("separate_continuous", separate_cont)):
                        check(actual[prefix + "_gate_branch"] == ("stop" if value < F(1, 100) else "run"), "strict gate " + prefix)
                a = selections[j][str(cap)]
                dkey = (j, tuple(cells[j, cap, "assessment"]))
                if dkey not in diameter_cache:
                    diameter_cache[dkey] = independent.exhaustive_extrema([[0, 0] for _ in range(8)], a, 1, 1)
                    diameter_work += diameter_cache[dkey]["signed_codebook_pruning_evaluations"]
                diameter = diameter_cache[dkey]["bounds"][cap]["upper_raw"]
                check(row["assessment_loss_diameter"]["value"] == diameter, "independent maximum loss distance")
                witness = row["assessment_loss_diameter"]["attaining_candidate"]
                _, hi, _ = independent.candidate_difference([[0, 0] for _ in range(8)], a, witness, 1, 1, 8)
                check(hi == diameter, "diameter witness")
                check(row["assessment_diameter_bound"] == independent.clipped(F(width, 100000) * diameter), "ERM diameter bound")
                upper = row["anchors"]["assessment"]["paired_finite_residual_improvement"]
                _, candidate_hi, difference = independent.candidate_difference(counts, a, upper["upper_attaining_candidate"]["witness"], width, 100000, 8)
                gap = -sum(difference[l][y] * counts[l][y] for l in range(8) for y in (0, 1)) / 100000
                distance = sum(abs(v) for pair in difference for v in pair)
                identity = row["assessment_margin_identity_at_upper_witness"]
                check(gap >= 0, "ERM nonnegative candidate gap")
                check(identity["candidate_empirical_gap_above_assessment_erm"] == gap and identity["loss_coefficient_l1_distance"] == distance, "margin decomposition terms")
                check(identity["upper_at_candidate"] == F(width, 100000) * distance - gap == candidate_hi, "ERM margin identity")
                check(upper["upper"] <= row["assessment_diameter_bound"], "ERM diameter inequality")
                pcoeff, acoeff = cells[j, cap, "public"], cells[j, cap, "assessment"]
                difference = [[pcoeff[l][y] - acoeff[l][y] for y in (0, 1)] for l in range(8)]
                center = sum(difference[l][y] * counts[l][y] for l in range(8) for y in (0, 1)) / 100000
                radius = F(width, 100000) * sum(abs(v) for pair in difference for v in pair)
                check(row["public_minus_assessment_risk"] == {"center": center, "allowance": radius, "lower": max(F(-1), center - radius), "upper": min(F(1), center + radius)}, "direct paired anchor comparison")
                pb = row["anchors"]["public"]["paired_finite_residual_improvement"]["upper"]
                ab = row["anchors"]["assessment"]["paired_finite_residual_improvement"]["upper"]
                chosen = "public" if pb <= ab else "assessment"
                check(row["two_anchor"]["selected_anchor"] == chosen, "minimum bound and public tie")
                check(row["two_anchor"]["paired_finite_residual_improvement_upper"] == min(pb, ab), "two-anchor upper")
                check(row["two_anchor"]["paired_continuous_residual_improvement_upper"] == independent.clipped(min(pb, ab) + F(1, 400)), "two-anchor continuous bridge")
                check(row["two_anchor"]["actual_reserved_training_executed"] is False, "counterfactual branch not executed")
                row_summaries.append({"target": target, "tree_index": j, "leaf_cap": cap, "decoded_laws_identical": row["decoded_laws_identical"], "selected_anchor": chosen, "paired_continuous_upper": row["two_anchor"]["paired_continuous_residual_improvement_upper"]})
    check(result["all_six_assessment_models_equal_public_decoded_laws"] == all_equal, "overall equality conclusion")
    resources = result["resources"]
    for key in ("additional_raw_records_accessed", "additional_private_release_calls", "additional_privacy_parameter", "additional_confidence_failure_allocation", "reserved_training_records_processed"):
        check(resources[key] == 0, "zero additional data/release cost " + key)
    check(resources["reserved_training_records_remain_unprocessed"] == 61012 and resources["unconditional_reserved_training_predictor"] == "unevaluated", "unconditional training remains unevaluated")
    selection = resources["assessment_selection"]
    check(selection["solver_calls"] == 2 and selection["codebooks"] == 2728 and selection["node_action_evaluations"] == 150150 and selection["split_pair_evaluations"] == 49104 and selection["peak_scalar_backpointer_states"] == 28, "reported assessment-selection operations")
    source = (ROOT / "retained_comparison.py").read_text()
    tree = ast.parse(source)
    attribute_calls = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
    check(not attribute_calls.intersection({"release", "_raw_histograms", "two_sided_geometric", "geometric_count", "sample_private_prediction", "randbelow"}), "producer calls no raw processing or sampler")
    check("np.load" not in source and "gzip" not in source and "routed_role(" not in source, "no raw/index accessor in producer")
    check("def forbidden" in source and "Raw processing and private sampling are prohibited" in source, "imported private/raw entry points disabled")
    original = read(GATE / "results/assessment_results.json")
    originals = {(r["target"], r["tree_index"], r["leaf_cap"]): r for r in original["rows"]}
    for key, row in rows.items():
        prior = originals[key]
        check(row["anchors"]["public"]["risk"] == prior["public_fit_risk"], "original public risk preserved")
        check(row["anchors"]["public"]["paired_finite_residual_improvement"]["upper"] == prior["finite_class_headroom"]["upper"], "original public paired bound preserved")
    return {"status": "passed", "assertions": assertions,
        "selected_models_checked": 6, "decoded_laws_checked": 48, "endpoint_rows_checked": 12,
        "paired_attaining_candidates_checked": 48, "diameter_witnesses_checked": 12,
        "minimum_codebook_pruning_evaluations": min_work,
        "paired_signed_codebook_pruning_evaluations": paired_work,
        "diameter_signed_codebook_pruning_evaluations": diameter_work,
        "original_calibration_constants_verified": True,
        "all_six_decoded_laws_equal": all_equal, "raw_record_reads": 0, "random_draws": 0,
        "comparison_producer_imported": False, "original_optimizer_imported": False,
        "method": "Direct randomized-output probabilities, exhaustive pruning/codebook enumeration, independent deterministic tie reconstruction and frozen independent paired-extrema primitives.",
        "primitive_source_sha256": sha(PRIMITIVES), "comparison_source_sha256": sha(ROOT / "retained_comparison.py"),
        "results_sha256": sha(ROOT / "results/comparison_results.json"), "rows": row_summaries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="Create the audit record once; otherwise verify against it if present.")
    args = parser.parse_args()
    output = audit()
    destination = ROOT / "results/independent_audit.json"
    content = canonical(output)
    if args.record:
        with destination.open("x") as stream:
            stream.write(content)
    elif destination.exists():
        if destination.read_text() != content:
            raise AssertionError("Independent audit replay differs")
    print(json.dumps({key: value for key, value in output.items() if key not in ("rows",)}, sort_keys=True, indent=2))
