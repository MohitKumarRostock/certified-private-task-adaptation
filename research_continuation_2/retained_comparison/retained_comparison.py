#!/usr/bin/env python3
"""Retrospective deterministic comparison using one already released histogram.

No raw-record reader, index-array reader, private sampler, or producer entry
point is called. The imported frozen module supplies exact arithmetic only.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as F
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT.parents[1]
GATE = PACKAGE / "research_continuation/prospective_gate"
CAPS = (1, 2, 4)
NAMES = ("score", "ordinary_axis")
BASE_PATH = GATE / "vendor/private_tree_application.py"


def load_arithmetic():
    spec = importlib.util.spec_from_file_location("retained_frozen_arithmetic", BASE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # These functions are never needed by this comparison. Fail closed if a
    # future accidental call tries to sample or process records.
    def forbidden(*args, **kwargs):
        raise RuntimeError("Raw processing and private sampling are prohibited.")
    for name in ("release", "_raw_histograms", "geometric_count", "two_sided_geometric", "sample_private_prediction"):
        setattr(module, name, forbidden)
    return module


base = load_arithmetic()


def unpack(x):
    if isinstance(x, dict):
        if {"numerator", "denominator"} <= set(x) <= {"numerator", "denominator", "decimal"}:
            return F(x["numerator"], x["denominator"])
        return {key: unpack(value) for key, value in x.items()}
    if isinstance(x, list):
        return [unpack(value) for value in x]
    return x


def read(path):
    return unpack(json.loads(Path(path).read_text()))


def canonical(value):
    return json.dumps(base.pack(value), sort_keys=True, indent=2) + "\n"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clip(value):
    return min(F(1), max(F(0), value))


def write_once(path, text):
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(text)


def dependencies():
    return [ROOT / "protocol.json", Path(__file__).resolve(), BASE_PATH,
            GATE / "prospective_gate.py", GATE / "protocol.json",
            GATE / "protocol_lock.json", GATE / "results/assessment_release.json",
            GATE / "inputs/public_only_models.json"]


def freeze():
    files = {str(path.relative_to(PACKAGE)): sha(path) for path in dependencies()}
    record = {"schema": "retrospective-postprocessing-lock-v1",
        "time_utc": datetime.now(timezone.utc).isoformat(), "files": files,
        "original_release_and_outcomes_already_known": True,
        "new_comparison_endpoints_computed": False,
        "raw_records_accessed": 0,
        "scope": "Local retrospective execution lock, not preregistration or fresh validation."}
    write_once(ROOT / "protocol_lock.json", canonical(record))
    return {"status": "retrospective protocol and arithmetic implementation locked", "files": len(files)}


def check_lock():
    lock = read(ROOT / "protocol_lock.json")
    for relative, expected in lock["files"].items():
        if sha(PACKAGE / relative) != expected:
            raise RuntimeError("Locked dependency changed: " + relative)
    return lock


# BEGIN FROZEN PURE POSTPROCESSING FUNCTIONS
# The four functions below are copied verbatim from the protocol-locked
# prospective_gate.py. That producer is never imported or executed here.
def coefficients(model, D):
    den, rows = base._row_coefficients(model["codebook_ticks"], model["q"], model["r"])
    return den, [rows[base._cell_action(model, cell, D)][:2] for cell in range(D)]

def paired_maxima(released, anchor, count_width, leaf_cap, *, q=10, max_outputs=4, r=4):
    """Maximize both signed box endpoints by a separate exact tree recurrence."""
    meta = base.validate_release(released)
    base.validate_model(anchor, meta)
    n, D = meta["n"], meta["finest_cells"]
    tree_index = anchor["tree_index"]
    width = F(count_width)
    ad, ac = coefficients(anchor, D)
    block = released["noisy_counts"][tree_index]
    best = {"lower": None, "upper": None}
    totals = {"codebooks": 0, "finest_action_contrasts": 0, "split_pairs": 0,
              "peak_states_per_sign": 0, "per_codebook_rows_retained": 0}
    for book_id, book in enumerate(base._books(q, max_outputs)):
        bd, bc = base._row_coefficients(book, q, r)
        denominator = ad * bd * width.denominator * n
        totals["codebooks"] += 1
        for kind, sign in (("lower", -1), ("upper", 1)):
            costs, actions = [None] * (2 * D), [None] * (2 * D)
            # Stream candidate actions as well as codebooks. The anchor may
            # vary within a stopped node, so aggregate finest-cell contrasts.
            for action, (b0, b1, _) in enumerate(bc):
                action_costs = [0] * (2 * D)
                for cell in range(D):
                    differences = (ac[cell][0] * bd - b0 * ad,
                                   ac[cell][1] * bd - b1 * ad)
                    linear = sum(differences[y] * block[cell][y] for y in (0, 1))
                    allowance = sum(abs(difference) for difference in differences)
                    action_costs[D + cell] = width.denominator * linear + sign * width.numerator * allowance
                    totals["finest_action_contrasts"] += 1
                for node in range(D - 1, 0, -1):
                    action_costs[node] = action_costs[2 * node] + action_costs[2 * node + 1]
                for node in range(1, 2 * D):
                    if costs[node] is None or action_costs[node] > costs[node]:
                        costs[node], actions[node] = action_costs[node], action
            states = [None] * (2 * D)
            backs = [None] * (2 * D)
            state_count = 0
            for node in range(2 * D - 1, 0, -1):
                cap = min(leaf_cap, D // (1 << (node.bit_length() - 1)))
                states[node], backs[node] = [None] * (cap + 1), [None] * (cap + 1)
                states[node][1] = costs[node]
                backs[node][1] = ("leaf", actions[node])
                state_count += 1
                if node >= D:
                    continue
                for leaves in range(2, cap + 1):
                    splits = []
                    for left in range(1, leaves):
                        right = leaves - left
                        if left < len(states[2 * node]) and right < len(states[2 * node + 1]):
                            a, b = states[2 * node][left], states[2 * node + 1][right]
                            if a is not None and b is not None:
                                splits.append((a + b, left))
                                totals["split_pairs"] += 1
                    if splits:
                        score, left = max(splits, key=lambda pair: (pair[0], -pair[1]))
                        states[node][leaves], backs[node][leaves] = score, ("split", left)
                        state_count += 1
            score, used = max(((score, leaves) for leaves, score in enumerate(states[1]) if score is not None),
                              key=lambda pair: (pair[0], -pair[1]))
            value = F(score, denominator)
            current = best[kind]
            if current is None or (value, -used, -book_id) > (current["unclipped"], -current["witness"]["used_leaves"], -current["witness"]["codebook_id"]):
                def recover(node, leaves):
                    label, index = backs[node][leaves]
                    if label == "leaf":
                        return [(node, index)]
                    return recover(2 * node, index) + recover(2 * node + 1, leaves - index)
                witness = {"tree_index": tree_index, "public_depth": meta["depth"],
                    "codebook_ticks": book, "codebook_id": book_id, "q": q, "r": r,
                    "max_outputs": max_outputs, "max_leaves": leaf_cap,
                    "used_leaves": used, "witness": recover(1, used)}
                best[kind] = {"unclipped": value, "clipped": clip(value), "witness": witness}
            totals["peak_states_per_sign"] = max(totals["peak_states_per_sign"], state_count)
    return {"lower": best["lower"]["clipped"], "upper": best["upper"]["clipped"],
            "lower_attaining_candidate": best["lower"], "upper_attaining_candidate": best["upper"],
            "arithmetic_counts": totals,
            "scope": "Exact maxima of candidate-wise lower/upper endpoints on the unconstrained coordinate box."}

def individual_risk(released, model, width):
    center = base.model_risk(released, model)
    den, cells = coefficients(model, released["public"]["finest_cells"])
    norm = F(sum(a + b for a, b in cells), den)
    allowance = F(width) * norm / released["public"]["n"]
    return {"center": center, "allowance": allowance,
            "lower": clip(center - allowance), "upper": clip(center + allowance)}

def fitted_pair(released, anchor, candidate, width):
    D, n = released["public"]["finest_cells"], released["public"]["n"]
    assert anchor["tree_index"] == candidate["tree_index"]
    ad, ac = coefficients(anchor, D)
    bd, bc = coefficients(candidate, D)
    differences = [[F(ac[l][y], ad) - F(bc[l][y], bd) for y in (0, 1)] for l in range(D)]
    block = released["noisy_counts"][anchor["tree_index"]]
    center = sum(differences[l][y] * block[l][y] for l in range(D) for y in (0, 1)) / n
    allowance = F(width) * sum(abs(x) for pair in differences for x in pair) / n
    return {"center": center, "allowance": allowance,
            "lower": max(F(-1), center - allowance), "upper": min(F(1), center + allowance)}
# END FROZEN PURE POSTPROCESSING FUNCTIONS


def law(model, cell):
    action = base._cell_action(model, cell, 8)
    book = model["codebook_ticks"]
    denominator = len(book) + model["r"] - 1
    weights = {}
    for index, tick in enumerate(book):
        value = F(tick, model["q"])
        weights[value] = weights.get(value, F(0)) + F(model["r"] if index == action else 1, denominator)
    return [{"prediction": value, "probability": weights[value]} for value in sorted(weights)]


def law_comparison(public_model, selected_model):
    rows = [{"finest_cell": cell, "public": law(public_model, cell),
             "assessment": law(selected_model, cell)} for cell in range(8)]
    for row in rows:
        row["equal"] = row["public"] == row["assessment"]
    return {"all_finest_cells_equal": all(row["equal"] for row in rows),
            "differing_finest_cells": [row["finest_cell"] for row in rows if not row["equal"]],
            "scope": "Pointwise decoded output distributions on every finest cell, including empty cells; repeated decoder values are combined.",
            "cells": rows}


def loss_signature(model):
    denominator, rows = coefficients(model, 8)
    return tuple(F(value, denominator) for row in rows for value in row)


def aggregate_counts(entries):
    result = {"solver_calls": len(entries)}
    for counts in entries:
        for key, value in counts.items():
            if key.startswith("peak") or key in ("per_codebook_rows_retained", "diagnostic_book_rows_stored"):
                result[key] = max(result.get(key, 0), value)
            else:
                result[key] = result.get(key, 0) + value
    return result


def margin_identity(released, assessment_model, candidate, width):
    ad, ar = coefficients(assessment_model, 8)
    cd, cr = coefficients(candidate, 8)
    counts = released["noisy_counts"][assessment_model["tree_index"]]
    difference = [[F(cr[l][y], cd) - F(ar[l][y], ad) for y in (0, 1)] for l in range(8)]
    gap = sum(difference[l][y] * counts[l][y] for l in range(8) for y in (0, 1)) / 100000
    distance = sum(abs(value) for row in difference for value in row)
    assert gap >= 0
    return {"candidate_empirical_gap_above_assessment_erm": gap,
            "loss_coefficient_l1_distance": distance,
            "frequency_radius": F(width, 100000),
            "upper_at_candidate": F(width, 100000) * distance - gap}


def compute():
    check_lock()
    protocol = read(ROOT / "protocol.json")
    released = read(GATE / "results/assessment_release.json")
    public_trees = read(GATE / "inputs/public_only_models.json")["trees"]
    meta = base.validate_release(released)
    assert meta["mode"] == "finest" and meta["n"] == 100000 and meta["finest_cells"] == 8
    selected = [base.select_tree_budgets(released, j, leaf_caps=CAPS) for j in (0, 1)]
    selection_counts = [item["arithmetic_counts"] for item in selected]
    equality = {(j, cap): law_comparison(public_trees[j]["models"][str(cap)], selected[j]["models"][cap]) for j in (0, 1) for cap in CAPS}
    paired_cache, diameter_cache = {}, {}
    paired_work, diameter_work, class_work = [], [], []
    rows = []
    for target, width, failure in (("assessment_sample", 36, F(1, 100)), ("full_finite_pool", 410, F(1, 20))):
        classes = {}
        for kind, sign in (("lower", -1), ("upper", 1)):
            shifted = {"schema": released["schema"], "public": released["public"],
                "noisy_counts": [[[x + sign * width for x in row] for row in block] for block in released["noisy_counts"]]}
            classes[kind] = [base.select_tree_budgets(shifted, j, leaf_caps=CAPS) for j in (0, 1)]
            class_work.extend(result["arithmetic_counts"] for result in classes[kind])
        for j in (0, 1):
            for cap in CAPS:
                models = {"public": public_trees[j]["models"][str(cap)], "assessment": selected[j]["models"][cap]}
                family = {kind: clip(classes[kind][j]["models"][cap]["noisy_risk"]) for kind in ("lower", "upper")}
                anchor_results = {}
                for name, model in models.items():
                    signature = loss_signature(model)
                    key = (j, cap, width, signature)
                    if key not in paired_cache:
                        paired_cache[key] = paired_maxima(released, model, width, cap)
                        paired_work.append(paired_cache[key]["arithmetic_counts"])
                    paired = paired_cache[key]
                    fitted = individual_risk(released, model, width)
                    separate = clip(fitted["upper"] - family["lower"])
                    b = paired["upper"]
                    continuous = clip(b + F(1, 400))
                    separate_continuous = clip(separate + F(1, 400))
                    anchor_results[name] = {"risk": fitted, "paired_finite_residual_improvement": paired,
                        "paired_continuous_residual_improvement_upper": continuous,
                        "separate_finite_residual_improvement_upper": separate,
                        "separate_continuous_residual_improvement_upper": separate_continuous,
                        "paired_finite_gate_branch": "stop" if b < F(1, 100) else "run",
                        "paired_continuous_gate_branch": "stop" if continuous < F(1, 100) else "run",
                        "separate_finite_gate_branch": "stop" if separate < F(1, 100) else "run",
                        "separate_continuous_gate_branch": "stop" if separate_continuous < F(1, 100) else "run"}
                assert anchor_results["assessment"]["risk"]["center"] <= anchor_results["public"]["risk"]["center"]
                a = models["assessment"]
                dkey = (j, cap, loss_signature(a))
                if dkey not in diameter_cache:
                    zero = {"schema": released["schema"], "public": {**released["public"], "n": 1},
                        "noisy_counts": [[[0, 0] for _ in range(8)] for _ in (0, 1)]}
                    diameter_run = paired_maxima(zero, a, 1, cap)
                    diameter_cache[dkey] = {"value": diameter_run["upper_attaining_candidate"]["unclipped"],
                        "attaining_candidate": diameter_run["upper_attaining_candidate"]["witness"]}
                    diameter_work.append(diameter_run["arithmetic_counts"])
                diameter = diameter_cache[dkey]
                identity = margin_identity(released, a, anchor_results["assessment"]["paired_finite_residual_improvement"]["upper_attaining_candidate"]["witness"], width)
                assert identity["upper_at_candidate"] == anchor_results["assessment"]["paired_finite_residual_improvement"]["upper_attaining_candidate"]["unclipped"]
                diameter_bound = clip(F(width, 100000) * diameter["value"])
                assert anchor_results["assessment"]["paired_finite_residual_improvement"]["upper"] <= diameter_bound
                winner = "public" if anchor_results["public"]["paired_finite_residual_improvement"]["upper"] <= anchor_results["assessment"]["paired_finite_residual_improvement"]["upper"] else "assessment"
                chosen = anchor_results[winner]
                rows.append({"target": target, "tree_index": j, "tree": NAMES[j], "leaf_cap": cap,
                    "count_width": width, "joint_failure_upper": failure,
                    "decoded_laws_identical": equality[j, cap]["all_finest_cells_equal"],
                    "finite_class_risk": family, "anchors": anchor_results,
                    "public_minus_assessment_risk": fitted_pair(released, models["public"], a, width),
                    "assessment_loss_diameter": diameter, "assessment_diameter_bound": diameter_bound,
                    "assessment_margin_identity_at_upper_witness": identity,
                    "two_anchor": {"selected_anchor": winner, "tie_rule": "public on equal finite paired upper bounds",
                        "paired_finite_residual_improvement_upper": chosen["paired_finite_residual_improvement"]["upper"],
                        "paired_continuous_residual_improvement_upper": chosen["paired_continuous_residual_improvement_upper"],
                        "continuous_gate_branch": chosen["paired_continuous_gate_branch"],
                        "actual_reserved_training_executed": False,
                        "policy_scope": "Retrospective postprocessing calculation; not a newly executed prospective gate."}})
    model_record = {"schema": "retained-release-selected-models-v1",
        "protocol_lock_sha256": sha(ROOT / "protocol_lock.json"),
        "assessment_release_sha256": sha(GATE / "results/assessment_release.json"),
        "selection_basis": "Exact signed released-count risk, with frozen deterministic optimizer ties.",
        "trees": [{"tree_index": j, "tree": NAMES[j], **selected[j]} for j in (0, 1)],
        "decoded_law_comparisons": [{"tree_index": j, "tree": NAMES[j], "leaf_cap": cap, **equality[j, cap]} for j in (0, 1) for cap in CAPS]}
    result = {"schema": "retained-assessment-selection-comparison-v1", "status": protocol["status"],
        "protocol_lock_sha256": sha(ROOT / "protocol_lock.json"),
        "assessment_release_sha256": sha(GATE / "results/assessment_release.json"),
        "primary": {"target": "full_finite_pool", "tree_index": 0, "leaf_cap": 4},
        "coverage": protocol["targets"], "grid_bridge": F(1, 400), "requested_gain": F(1, 100),
        "rows": rows,
        "resources": {"additional_raw_records_accessed": 0, "additional_private_release_calls": 0,
            "additional_privacy_parameter": 0, "additional_confidence_failure_allocation": 0,
            "original_assessment_records": 100000, "original_finite_pool_records": 161012,
            "reserved_training_records_processed": 0, "reserved_training_records_remain_unprocessed": 61012,
            "unconditional_reserved_training_predictor": "unevaluated",
            "assessment_selection": aggregate_counts(selection_counts),
            "class_interval_postprocessing": aggregate_counts(class_work),
            "paired_bounds_postprocessing": aggregate_counts(paired_work),
            "assessment_diameter_diagnostic": aggregate_counts(diameter_work),
            "paired_cache_scope": "Reuses exact coefficient-identical anchors within the same tree, cap and count width.",
            "arithmetic_scope": "Named exact solver evaluations and scalar/backpointer states only; not total runtime, bit complexity, data acquisition, public fitting or original routing."},
        "privacy": protocol["privacy"], "resource_interpretation": protocol["resource_interpretation"],
        "all_six_assessment_models_equal_public_decoded_laws": all(item["all_finest_cells_equal"] for item in equality.values()),
        "no_external_transfer_or_population_iid_claim": True}
    return result, model_record


def decimal(x):
    return format(float(x), ".8f")


def table_csv(result):
    header = "target,tree,leaf_cap,anchor,decoded_equal,noisy_risk,uniform_risk_lower,uniform_risk_upper,paired_finite_upper,paired_continuous_upper,separate_continuous_upper,paired_continuous_branch,separate_continuous_branch,two_anchor_choice,two_anchor_branch\n"
    lines = [header.rstrip()]
    for row in result["rows"]:
        for name, anchor in row["anchors"].items():
            values = [row["target"], row["tree"], row["leaf_cap"], name, row["decoded_laws_identical"],
                decimal(anchor["risk"]["center"]), decimal(anchor["risk"]["lower"]), decimal(anchor["risk"]["upper"]),
                decimal(anchor["paired_finite_residual_improvement"]["upper"]), decimal(anchor["paired_continuous_residual_improvement_upper"]),
                decimal(anchor["separate_continuous_residual_improvement_upper"]), anchor["paired_continuous_gate_branch"],
                anchor["separate_continuous_gate_branch"], row["two_anchor"]["selected_anchor"], row["two_anchor"]["continuous_gate_branch"]]
            lines.append(",".join(str(value) for value in values))
    return "\n".join(lines) + "\n"


def summary_markdown(result):
    all_equal = result["all_six_assessment_models_equal_public_decoded_laws"]
    lines = ["# Retained-assessment selection comparison", "", "## Status and main finding", "",
        "This is retrospective deterministic postprocessing of the original prospective release. Its values and original outcomes were known before the new protocol was frozen. No new data, noise, privacy budget or confidence allocation was used.", "",
        ("All six assessment-release minimizers have exactly the same decoded prediction distributions as the corresponding public-only fits. Consequently their true risks agree on every admissible input/target law, and their paired bounds and gate decisions agree. The two-anchor rule selects the public anchor in every row by its declared tie rule. This comparison supplies no predictive or record-processing advantage for the two-anchor policy over assessment-only selection." if all_equal else "The six decoded-law comparisons include at least one difference. The complete table reports both anchors and the two-anchor decision without selection of favorable settings."), "",
        "## Complete comparison", "", "Each row reports the public and assessment anchors separately. Risk intervals use the uniform count-box event, including for the assessment-selected predictor. Paired and separate upper bounds include the continuous allowance 1/400. Branch labels describe retrospective policy calculations; no reserved training was executed.", "",
        "| Target | Family | Cap | Anchor | Released-count risk | Uniform risk interval | Paired upper | Separate upper | Paired / separate branch |", "|---|---|---:|---|---:|---|---:|---:|---|"]
    for row in result["rows"]:
        for name, a in row["anchors"].items():
            lines.append(f"| {row['target']} | {row['tree']} | {row['leaf_cap']} | {name} | {decimal(a['risk']['center'])} | [{decimal(a['risk']['lower'])}, {decimal(a['risk']['upper'])}] | {decimal(a['paired_continuous_residual_improvement_upper'])} | {decimal(a['separate_continuous_residual_improvement_upper'])} | {a['paired_continuous_gate_branch']} / {a['separate_continuous_gate_branch']} |")
    lines += ["", "## Interpretation and resources", "",
        "The comparison targets the selected 100,000-record sample (99% noise-event coverage) and the full 161,012-record finite pool (95% over partition and noise, conditional on the fixed pool/public construction). It supplies no ecological generalization claim. Exact decoded-law equality, when present, does not depend on either confidence event.", "",
        "All alternatives here use the already retained assessment release. Assessment-only selection needs no reserved training stage and has zero additional raw-record or privacy cost. The certified stopping policy adds a statement about the largest attainable improvement; that certificate must not be presented as data-use dominance over assessment-only selection. The original 61,012-record saving remains a comparison with unconditional execution of the declared reserved stage, whose fitted predictor remains unevaluated.", "",
        "The frozen exact optimizer makes two additional selection passes, one per tree, and supplies caps 1, 2 and 4 together. Detailed named operation counts for selection, both class corners, paired certificates and the diameter diagnostic are retained in the JSON; they are not total machine runtime or bit complexity.", "", "```json", json.dumps(result["resources"], indent=2, sort_keys=True), "```", "",
        "The paired bound for the assessment minimizer was also checked against its margin identity at the attaining candidate and the upper bound (count_width / 100000) D_A. These are algebraic checks of retained statistics, not fresh validation."]
    return "\n".join(lines) + "\n"


def latex_snippet(result):
    primary = next(row for row in result["rows"] if row["target"] == "full_finite_pool" and row["tree_index"] == 0 and row["leaf_cap"] == 4)
    equality = result["all_six_assessment_models_equal_public_decoded_laws"]
    if equality:
        finding = "For all six tree--cap settings, the assessment-selected predictor has exactly the same decoded prediction distribution as the public-only predictor on every finest cell. Their true risks therefore agree on the complete declared domain, without a confidence assumption. The two-anchor rule selects the public predictor in every reported setting by its tie rule."
    else:
        finding = "The complete comparison retains both anchors, their decoded prediction laws and their certificates for all six tree--cap settings."
    p = primary["anchors"]["public"]
    return ("% Retrospective comparison of the original retained assessment release.\n"
        "We also minimize the integrated prediction loss using the original prospective assessment release itself, with the same exact optimizer, catalog and tie rules. This comparison was designed after inspecting that release; it is a retrospective reanalysis, not a new prospective test. " + finding + " "
        "The assessment-selected predictor is evaluated on the original uniform count-box event, which covers assessment-dependent choices within the fixed family. No additional protected records, noise draws or privacy expenditure are required. "
        f"For the primary full-pool comparison, both anchors have continuous-family improvement upper bound ${decimal(p['paired_continuous_residual_improvement_upper'])}$; the separate-interval bound remains ${decimal(p['separate_continuous_residual_improvement_upper'])}$. "
        "The comparison therefore supports the value of the relative certificate, but provides no evidence of lower record use or better prediction than selection directly from the assessment release. The predictor from unconditional reserved training remains unevaluated.\n")


def artifacts(result, models):
    return {"comparison_results.json": canonical(result), "assessment_selected_models.json": canonical(models),
        "comparison_table.csv": table_csv(result), "SUMMARY.md": summary_markdown(result),
        "manuscript_snippet.tex": latex_snippet(result)}


def execute(replay=False):
    result, models = compute()
    outputs = artifacts(result, models)
    output_dir = ROOT / "results"
    if replay:
        for name, expected in outputs.items():
            if (output_dir / name).read_text() != expected:
                raise AssertionError("Replay differs: " + name)
    else:
        output_dir.mkdir(exist_ok=False)
        for name, content in outputs.items():
            write_once(output_dir / name, content)
    return {"status": "exact replay passed" if replay else "retrospective comparison completed",
        "all_six_decoded_laws_equal": result["all_six_assessment_models_equal_public_decoded_laws"],
        "endpoint_rows": len(result["rows"]), "new_raw_records": 0, "new_private_releases": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "replay"))
    args = parser.parse_args()
    result = freeze() if args.action == "freeze" else execute(replay=args.action == "replay")
    print(json.dumps(result, sort_keys=True, indent=2))
