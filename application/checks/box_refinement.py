#!/usr/bin/env python3
"""Post-assessment, same-event refinement of retained finest-leaf certificates.

Default/--checks uses public synthetic fixtures only. --refine-retained reads
only the retained release, trained models and original certificate JSON. It
never loads source records, draws noise or changes the original result.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as F
import hashlib
import itertools
import json
from pathlib import Path

import private_tree_application as base


def clip(x):
    return min(F(1), max(F(0), x))


def unpack(obj):
    if isinstance(obj, dict):
        if "numerator" in obj and "denominator" in obj and set(obj) <= {"numerator", "denominator", "decimal"}:
            return F(obj["numerator"], obj["denominator"])
        return {k: unpack(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [unpack(v) for v in obj]
    return obj


def shifted_finest(released, shift):
    meta = base.validate_release(released)
    if meta["mode"] != "finest":
        raise ValueError("The refinement covers only consistent finest-leaf histograms.")
    if type(shift) is not int:
        raise TypeError("An exact integer count shift is required.")
    result = deepcopy(released)
    for block in result["noisy_counts"]:
        for pair in block:
            pair[0] += shift
            pair[1] += shift
    # This is a deterministic solver input, not a newly sampled mechanism.
    return result


def refine_budgets(released, trained_models, coarse, *, leaf_caps=(1, 2, 4),
                   q=10, max_outputs=4, r=4):
    """Refine exactly the original finite certificate on its original box event."""
    meta = base.validate_release(released)
    if meta["mode"] != "finest" or coarse["scope"] != "finite_benchmark":
        raise ValueError("Require a finest release and its finite-benchmark certificate.")
    if coarse["n"] != meta["n"] or len(trained_models) != meta["tree_count"]:
        raise ValueError("Mismatched retained sample or models.")
    caps = tuple(sorted(set(leaf_caps)))
    old = {(x["tree_index"], x["leaf_cap"]): x for x in coarse["families"]}
    if set(old) != {(j, cap) for j in range(meta["tree_count"]) for cap in caps}:
        raise ValueError("Keep exactly the original family rows and leaf caps.")
    noise = coarse["noise_bound"]
    expected = base.geometric_noise_bound(meta["beta"], meta["coordinate_count"], noise["failure_requested"])
    if noise != expected or coarse["joint_failure_upper"] != noise["failure_requested"]:
        raise ValueError("The original simultaneous noise event does not match the release.")
    if coarse["grid_correction"] < F(1, 4*q*q):
        raise ValueError("The retained grid correction is too small.")
    t = noise["max_abs_integer_noise"]
    minus, plus = shifted_finest(released, -t), shifted_finest(released, t)
    rows, counts = [], []
    for j in range(meta["tree_count"]):
        lo = base.select_tree_budgets(minus, j, leaf_caps=caps, q=q, max_outputs=max_outputs, r=r)
        hi = base.select_tree_budgets(plus, j, leaf_caps=caps, q=q, max_outputs=max_outputs, r=r)
        counts.append({"lower_corner": lo["arithmetic_counts"], "upper_corner": hi["arithmetic_counts"]})
        for cap in caps:
            prior, frozen = old[j, cap], trained_models[j][cap]
            base.validate_model(frozen, meta)
            if (frozen["tree_index"], frozen["max_leaves"], frozen["q"], frozen["max_outputs"], frozen["r"]) != (j, cap, q, max_outputs, r):
                raise ValueError("The predictor or family differs from the original contract.")
            if base.model_risk(released, frozen) != prior["noisy_fitted_risk"]:
                raise ValueError("The original fitted-risk record does not match.")
            eta = F(meta["finest_cells"]*t, meta["n"])
            if prior["uniform_noise_allowance"] != eta:
                raise ValueError("Unexpected original coarse noise allowance.")
            aminus, aplus = lo["models"][cap]["noisy_risk"], hi["models"][cap]["noisy_risk"]
            fminus, fplus = base.model_risk(minus, frozen), base.model_risk(plus, frozen)
            row = dict(prior)
            row.update({
                "family_lower": clip(aminus), "family_upper": clip(aplus),
                "fitted_lower": clip(fminus), "fitted_upper": clip(fplus),
                "continuous_private_summary_lower_if_bridge_applies": clip(aminus-coarse["grid_correction"]) if prior["grid_bridge_validated"] else None,
                "box_class_lower_unclipped": aminus, "box_class_upper_unclipped": aplus,
                "box_fitted_lower_unclipped": fminus, "box_fitted_upper_unclipped": fplus,
                "box_lower_minimizer": lo["models"][cap], "box_upper_minimizer": hi["models"][cap],
                "coarse_endpoints": {k: prior[k] for k in ("family_lower", "family_upper", "fitted_lower", "fitted_upper", "continuous_private_summary_lower_if_bridge_applies")},
                "class_upper_scope": "finite assessment law; not a pointwise population upper bound",
                "fitted_predictor_changed": False,
            })
            assert aminus <= aplus and fminus <= fplus
            assert row["family_lower"] >= prior["family_lower"]
            assert row["family_upper"] <= prior["family_upper"]
            assert row["fitted_lower"] >= prior["fitted_lower"]
            assert row["fitted_upper"] <= prior["fitted_upper"]
            rows.append(row)
    return {**coarse, "scope": "finite_benchmark_box_refinement", "families": rows,
            "derivation_stage": "post-assessment verified calibration; not the preregistered primary endpoint",
            "noise_event": "exactly the original simultaneous finest-count box",
            "additional_confidence_allocation": F(0), "additional_privacy_budget": F(0),
            "additional_exact_solver_counts": counts, "original_primary_result_changed": False,
            "negative_shifted_counts_permitted": True}


def conditional_iid_refinement(refined, original_iid):
    """Reuse the original fixed-family and frozen-predictor sampling events."""
    if refined["scope"] != "finite_benchmark_box_refinement" or original_iid["scope"] != "iid_conditional":
        raise ValueError("Require the finite refinement and original conditional-iid certificate.")
    if original_iid["n"] != refined["n"] or original_iid["noise_bound"] != refined["noise_bound"]:
        raise ValueError("The population certificate must refer to the same assessment release.")
    rc, rf = original_iid["class_lower_sampling_radius"], original_iid["frozen_predictor_sampling_radius"]
    for proof, radius in [(original_iid["class_radius_proof"], rc), (original_iid["fitted_radius_proof"], rf)]:
        if base.hoeffding_radius(refined["n"], proof["failure_requested"], proof["multiplicity"]) != proof or proof["radius"] != radius:
            raise ValueError("Original sampling radius proof does not match.")
    prior = {(x["tree_index"], x["leaf_cap"]): x for x in original_iid["families"]}
    if set(prior) != {(x["tree_index"], x["leaf_cap"]) for x in refined["families"]}:
        raise ValueError("The original sampling events must cover exactly these families.")
    rows = []
    for source in refined["families"]:
        row = dict(source)
        old = prior[row["tree_index"], row["leaf_cap"]]
        if (old["noisy_family_minimum"], old["noisy_fitted_risk"]) != (row["noisy_family_minimum"], row["noisy_fitted_risk"]):
            raise ValueError("The original class or frozen predictor changed.")
        row["family_lower"] = clip(row["box_class_lower_unclipped"]-rc)
        row["fitted_lower"] = clip(row["box_fitted_lower_unclipped"]-rf)
        row["fitted_upper"] = clip(row["box_fitted_upper_unclipped"]+rf)
        row["family_upper"] = row["fitted_upper"]
        row["class_upper_scope"] = "population upper bound supplied by the original frozen predictor"
        row["continuous_private_summary_lower_if_bridge_applies"] = clip(row["box_class_lower_unclipped"]-rc-refined["grid_correction"]) if row["grid_bridge_validated"] else None
        assert row["family_lower"] >= old["family_lower"]
        assert row["family_upper"] <= old["family_upper"]
        assert row["fitted_lower"] >= old["fitted_lower"]
        assert row["fitted_upper"] <= old["fitted_upper"]
        rows.append(row)
    return {**refined, "scope": "iid_conditional_box_refinement", "families": rows,
            "class_lower_sampling_radius": rc, "frozen_predictor_sampling_radius": rf,
            "class_radius_proof": original_iid["class_radius_proof"], "fitted_radius_proof": original_iid["fitted_radius_proof"],
            "joint_failure_upper": original_iid["joint_failure_upper"],
            "sampling_hypothesis": original_iid["sampling_hypothesis"],
            "sampling_events": "same original fixed-family and original frozen-predictor events"}


def decisions(certificate):
    rows = {(x["tree_index"], x["leaf_cap"]): x for x in certificate["families"]}
    result = {"same_budget": [], "cap2_to_cap4": [], "absolute_risk": []}
    for cap in (1, 2, 4):
        b, e = rows[1, cap], rows[0, cap]
        finite = base.comparisons(certificate, baseline_index=1, enhancement_index=0, requested_gain=F(1, 100), leaf_cap=cap)
        gain_lower = b["continuous_private_summary_lower_if_bridge_applies"]-e["fitted_upper"]
        gain_upper = b["family_upper"]-e["continuous_private_summary_lower_if_bridge_applies"]
        result["same_budget"].append({**finite, "baseline": "ordinary_axis", "enhancement": "score_or_matched_native_G",
            "continuous_baseline_feasible_gain_lower": gain_lower, "continuous_class_gain_upper": gain_upper,
            "accept_continuous_baseline_feasible_gain": gain_lower >= F(1, 100), "exclude_continuous_summary_gain": gain_upper < F(1, 100)})
        for j, name in [(0, "score_or_matched_native_G"), (1, "ordinary_axis")]:
            row = rows[j, cap]
            result["absolute_risk"].append({"family": name, "leaf_cap": cap, "target": F(23, 100),
                "upper": row["fitted_upper"], "accept": row["fitted_upper"] <= F(23, 100)})
    for j, name in [(0, "score_or_matched_native_G"), (1, "ordinary_axis")]:
        small, large = rows[j, 2], rows[j, 4]
        grid = small["family_upper"]-large["family_lower"]
        continuous = small["family_upper"]-large["continuous_private_summary_lower_if_bridge_applies"]
        result["cap2_to_cap4"].append({"family": name, "requested_gain": F(1, 100),
            "finite_class_gain_upper": grid, "continuous_class_gain_upper": continuous,
            "exclude_finite_gain": grid < F(1, 100), "exclude_continuous_gain": continuous < F(1, 100),
            "scope": "same public tree; pruning caps two to four; original frozen families"})
    return result


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def refine_retained(directory):
    """Read only retained outputs; write one separate refinement artifact."""
    directory = Path(directory)
    paths = {"original_result": directory/"results/application_result.json",
             "retained_release": directory/"results/assessment_finest_release.json",
             "trained_models": directory/"results/training_models.json"}
    output = directory/"results/post_assessment_box_refinement.json"
    if output.exists():
        raise RuntimeError("Refinement already exists; preserve it and do not overwrite.")
    hashes = {name: _digest(path) for name, path in paths.items()}
    objects = {name: unpack(json.loads(path.read_text())) for name, path in paths.items()}
    original = objects["original_result"]
    models = [{int(cap): model for cap, model in tree["models"].items()}
              for tree in objects["trained_models"]["finest"]["trees"]]
    release = objects["retained_release"]["release"]
    finite = refine_budgets(release, models, original["certificates"]["finest"]["finite_benchmark"])
    population = conditional_iid_refinement(finite, original["certificates"]["finest"]["conditional_iid"])
    result = {"schema": "note24-post-assessment-box-refinement-v1", "source_sha256": _digest(__file__),
        "derivation_stage": "after assessment; same-event verified calibration; original endpoints remain primary",
        "inputs_sha256": hashes, "finite_benchmark": finite, "conditional_iid": population,
        "finite_decisions": decisions(finite), "conditional_decisions": decisions(population),
        "original_joint_confidence_with_unchanged_all_node_results": original["confidence"],
        "new_private_release": False, "new_noise_drawn": False, "raw_records_accessed": False,
        "fitted_predictors_or_families_changed": False, "original_result_changed": False,
        "additional_privacy_budget": F(0), "additional_confidence_allocation": F(0),
        "new_independent_assessment": False, "preregistered_endpoint": False}
    assert hashes == {name: _digest(path) for name, path in paths.items()}
    with output.open("x") as handle:
        handle.write(json.dumps(base.pack(result), indent=2, sort_keys=True)+"\n")
    return {"status": "written separately", "output": str(output), "output_sha256": _digest(output),
            "original_inputs_unchanged": True, "raw_records_accessed": False, "new_noise_drawn": False}


def deterministic_checks():
    """Public exact fixtures only, including direct-loss enumeration."""
    assertions = 0
    def check(condition):
        nonlocal assertions
        if not condition:
            raise AssertionError("Box-refinement fixture check failed.")
        assertions += 1
    def direct(block, ticks, actions, q=2, r=4):
        k = len(ticks)
        total = F(0)
        for cell, action in enumerate(actions):
            for y in (0, 1):
                for z, tick in enumerate(ticks):
                    total += block[cell][y]*F(r if z == action else 1, k+r-1)*(F(tick, q)-y)**2
        return total
    records = [(0, 1, 0), (0, 1, 1), (1, 0, 1), (1, 1, 0), (1, 0, 1), (0, 0, 0)]*100
    truth = base._fixture_release(records, depth=1)
    n = len(records)
    books = list(base._books(2, 2))
    saw_strict = False
    for offset_kind in (0, 1, 2):
        released = deepcopy(truth)
        tail = base.geometric_noise_bound(released["public"]["beta"], released["public"]["coordinate_count"], F(1, 200))
        t = tail["max_abs_integer_noise"]
        for j, block in enumerate(released["noisy_counts"]):
            for cell, pair in enumerate(block):
                for y in (0, 1):
                    pair[y] += 0 if offset_kind == 0 else (t if (j+cell+y+offset_kind) % 2 else -t)
        before = deepcopy(released)
        models = [base.select_tree_budgets(truth, j, leaf_caps=(1, 2), q=2, max_outputs=2)["models"] for j in (0, 1)]
        coarse = base.assess_budgets(released, models, leaf_caps=(1, 2), q=2, max_outputs=2)
        refined = refine_budgets(released, models, coarse, leaf_caps=(1, 2), q=2, max_outputs=2)
        pop_old = base.conditional_iid_endpoints(coarse)
        pop_new = conditional_iid_refinement(refined, pop_old)
        check(released == before)
        check(refined["joint_failure_upper"] == coarse["joint_failure_upper"])
        check(pop_new["joint_failure_upper"] == pop_old["joint_failure_upper"])
        lower, upper = shifted_finest(released, -t), shifted_finest(released, t)
        for row, old in zip(refined["families"], coarse["families"]):
            j, cap = row["tree_index"], row["leaf_cap"]
            exact, lo_min, hi_min = None, None, None
            for ticks in books:
                for a0 in range(len(ticks)):
                    for a1 in range(len(ticks)):
                        if cap == 1 and a0 != a1:
                            continue
                        act = (a0, a1)
                        risk = direct(truth["noisy_counts"][j], ticks, act)/n
                        lo = direct(lower["noisy_counts"][j], ticks, act)/n
                        hi = direct(upper["noisy_counts"][j], ticks, act)/n
                        center = direct(released["noisy_counts"][j], ticks, act)/n
                        check(lo <= risk <= hi)
                        check(center-F(2*t, n) <= lo <= hi <= center+F(2*t, n))
                        exact = risk if exact is None else min(exact, risk)
                        lo_min = lo if lo_min is None else min(lo_min, lo)
                        hi_min = hi if hi_min is None else min(hi_min, hi)
            check(row["box_class_lower_unclipped"] == lo_min)
            check(row["box_class_upper_unclipped"] == hi_min)
            check(row["family_lower"] <= exact <= row["family_upper"])
            fixed = base.model_risk(truth, models[j][cap])
            check(row["fitted_lower"] <= fixed <= row["fitted_upper"])
            check(row["family_lower"] >= old["family_lower"] and row["family_upper"] <= old["family_upper"])
            check(row["fitted_lower"] >= old["fitted_lower"] and row["fitted_upper"] <= old["fitted_upper"])
            saw_strict |= row["fitted_upper"] < old["fitted_upper"]
        for pop in pop_new["families"]:
            check(pop["family_upper"] == pop["fitted_upper"])
    check(saw_strict)
    # Negative corners and larger ancestor shifts are intentional and valid.
    zero = base._fixture_release([(0, 0, 0)]*100, depth=2)
    negative = shifted_finest(zero, -7)
    check(any(v < 0 for block in negative["noisy_counts"] for pair in block for v in pair))
    orig_nodes, _ = base.node_counts(zero, 0)
    neg_nodes, _ = base.node_counts(negative, 0)
    check(neg_nodes[1] == tuple(v-4*7 for v in orig_nodes[1]))
    check(neg_nodes[2] == tuple(v-2*7 for v in orig_nodes[2]))
    fitted = [base.select_tree_budgets(zero, j, leaf_caps=(1, 2, 4), q=2, max_outputs=4)["models"] for j in (0, 1)]
    coarse = base.assess_budgets(zero, fitted, q=2, max_outputs=4)
    refined = refine_budgets(zero, fitted, coarse, q=2, max_outputs=4)
    check(all(row["family_lower"] == 0 and row["family_upper"] >= 0 for row in refined["families"]))
    rejected = 0
    try:
        shifted_finest(base._fixture_release(records, depth=1, mode="all_nodes"), -1)
    except ValueError:
        rejected += 1
    bad = deepcopy(coarse)
    bad["noise_bound"]["max_abs_integer_noise"] += 1
    try:
        refine_budgets(zero, fitted, bad, q=2, max_outputs=4)
    except ValueError:
        rejected += 1
    check(rejected == 2)
    return {"status": "passed", "assertions": assertions, "targeted_rejections": rejected,
            "strict_improvement_on_public_fixture": saw_strict, "no_noise_drawn": True,
            "no_application_results_read": True, "no_raw_records_read": True,
            "source_sha256": _digest(__file__)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checks", action="store_true")
    parser.add_argument("--refine-retained", action="store_true")
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="Optional path for a public-fixture check report only.")
    args = parser.parse_args()
    if args.checks and args.refine_retained:
        parser.error("Choose public fixture checks or retained-output refinement.")
    if args.refine_retained:
        if args.output:
            parser.error("Retained refinement has one fixed separate output filename.")
        result = refine_retained(args.base_dir)
    else:
        result = deterministic_checks()
        if args.output:
            with args.output.open("x") as handle:
                handle.write(json.dumps(base.pack(result), indent=2, sort_keys=True)+"\n")
    print(json.dumps(base.pack(result), indent=2, sort_keys=True))
