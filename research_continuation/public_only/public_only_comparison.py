#!/usr/bin/env python3
"""Retrospective public-only comparator inside the original frozen families.

No protected record is parsed, routed or aggregated. Fit reads only the fixed
public-development rows. Assess/replay read only retained private releases.
No randomness is sampled, and original artifacts are never written.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as F
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
CAPS = (1, 2, 4)
TREES = ("score", "ordinary_axis")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = load_module("frozen_private_primitives", ROOT / "vendor/private_tree_application.py")
public = load_module("frozen_public_primitives", ROOT / "vendor/public_application.py")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while block := f.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()


def unpack(obj):
    if isinstance(obj, dict):
        if "numerator" in obj and "denominator" in obj and set(obj) <= {"numerator", "denominator", "decimal"}:
            return F(obj["numerator"], obj["denominator"])
        return {k: unpack(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [unpack(v) for v in obj]
    return obj


def read(path):
    return unpack(json.loads(Path(path).read_text()))


def canonical(obj):
    return json.dumps(base.pack(obj), sort_keys=True, indent=2) + "\n"


def write_once(path, obj):
    path = Path(path)
    if path.exists():
        raise RuntimeError(f"Refusing to overwrite {path.name}; use replay.")
    path.write_text(canonical(obj))


def utc():
    return datetime.now(timezone.utc).isoformat()


def locked_files():
    names = ["protocol.json", "public_only_comparison.py"]
    names += sorted(str(p.relative_to(ROOT)) for directory in ("vendor", "inputs") for p in (ROOT / directory).glob("*") if p.is_file())
    return {name: digest(ROOT / name) for name in names}


def freeze():
    protocol = read(ROOT / "protocol.json")
    assert protocol["retrospective"] is True
    write_once(ROOT / "protocol_lock.json", {
        "schema": "public-only-retrospective-local-lock-v1",
        "time_utc": utc(), "files": locked_files(),
        "original_assessment_results_already_inspected": True,
        "new_public_fit_completed": False,
        "new_assessment_endpoints_computed": False,
        "lock_scope": "Local chronology record, not independent preregistration or a fresh test.",
    })
    return {"status": "comparison protocol and dependencies frozen"}


def check_lock():
    lock = read(ROOT / "protocol_lock.json")
    for name, expected in lock["files"].items():
        if digest(ROOT / name) != expected:
            raise RuntimeError(f"Frozen input or implementation changed: {name}")
    return lock


def public_rows(source):
    """Scan public source bytes; parse fields only at declared public indices."""
    import numpy as np
    provenance = read(ROOT / "inputs/source_provenance.json")
    if digest(source) != provenance["compressed_sha256"]:
        raise RuntimeError("Compressed source does not match original acquisition.")
    manifest = read(ROOT / "inputs/role_manifest.json")
    indices = public.roles()["public_development"]
    index_hash = hashlib.sha256(np.asarray(indices, dtype="<i8").tobytes()).hexdigest()
    if index_hash != manifest["role_index_sha256"]["public_development"]:
        raise RuntimeError("Public role assignment differs from original.")
    positions = {int(index): i for i, index in enumerate(indices)}
    rows = np.empty((len(indices), 55), dtype=np.int32)
    filled = 0
    total = 0
    with gzip.open(source, "rb") as stream:
        for index, line in enumerate(stream):
            total += 1
            if index not in positions:
                continue
            values = [int(token) for token in line.split(b",")]
            if len(values) != 55:
                raise ValueError("Malformed public-development record")
            rows[positions[index]] = values
            filled += 1
    if filled != 20000 or total != 581012:
        raise ValueError("Source/role length differs from frozen provenance.")
    return rows, index_hash


def fit(source):
    import numpy as np
    check_lock()
    if (ROOT / "results/public_only_models.json").exists():
        raise RuntimeError("Public comparator already fitted; no overwrite.")
    rows, index_hash = public_rows(source)
    model = read(ROOT / "inputs/public_models.json")
    X, y = rows[:, :54], (rows[:, 54] == 2).astype(np.int8)
    histograms = []
    for tree, score in ((model["score_tree"], model["score_model"]), (model["ordinary_tree"], None)):
        route = public.route(X, tree, score)
        histograms.append(np.bincount(2 * route + y, minlength=16).reshape(8, 2).tolist())
    del rows, X, y
    # The unchanged optimizer accepts this schema. The values are PUBLIC exact
    # counts, not a protected release; no call to release() or any sampler occurs.
    solver_input = {
        "schema": base.SCHEMA,
        "public": base._contract(20000, 3, 2, "finest", F(1, 2)),
        "noisy_counts": histograms,
    }
    selected = [base.select_tree_budgets(solver_input, j, leaf_caps=CAPS, q=10, max_outputs=4, r=4) for j in range(2)]
    for tree in selected:
        for fitted in tree["models"].values():
            fitted["public_empirical_risk"] = fitted.pop("noisy_risk")
    result = {
        "schema": "matched-public-only-fit-v1",
        "training_source": "Original 20000 public-development records only; frozen representation, score and trees.",
        "public_labels": 20000, "additional_protected_training_records": 0,
        "public_role_index_sha256": index_hash,
        "source_compressed_sha256": digest(source),
        "source_access": "Compressed source scanned by index; only public-development rows parsed into features/targets. No protected or unused row is parsed, routed or aggregated.",
        "public_histograms": histograms,
        "trees": selected,
        "private_training_models_refit": False,
        "new_randomness_or_private_release": False,
        "fit_is_post_assessment_development": True,
        "protocol_sha256": digest(ROOT / "protocol.json"),
    }
    write_once(ROOT / "results/public_only_models.json", result)
    write_once(ROOT / "public_fit_lock.json", {
        "schema": "public-comparator-fit-lock-v1", "time_utc": utc(),
        "files": {"results/public_only_models.json": digest(ROOT / "results/public_only_models.json")},
        "comparison_protocol_lock_sha256": digest(ROOT / "protocol_lock.json"),
        "new_endpoints_computed_before_this_lock": False,
        "original_results_previously_inspected": True,
        "fresh_assessment_or_new_noise": False,
    })
    return {"status": "public-only fits frozen", "models": 6, "protected_records_processed": 0}


def check_fit():
    check_lock()
    lock = read(ROOT / "public_fit_lock.json")
    for name, expected in lock["files"].items():
        if digest(ROOT / name) != expected:
            raise RuntimeError("Frozen public comparator changed")
    return read(ROOT / "results/public_only_models.json")


def coefficients(model, D=8):
    denominator, rows = base._row_coefficients(model["codebook_ticks"], model["q"], model["r"])
    return [[F(rows[base._cell_action(model, cell, D)][target], denominator) for target in (0, 1)] for cell in range(D)]


def distribution(model, cell):
    ticks = model["codebook_ticks"]
    action = base._cell_action(model, cell, 8)
    den = len(ticks) + model["r"] - 1
    result = {}
    for j, tick in enumerate(ticks):
        pred = F(tick, model["q"])
        result[pred] = result.get(pred, F(0)) + F(model["r"] if j == action else 1, den)
    return result


def inner(a, b):
    return sum(a[l][y] * b[l][y] for l in range(8) for y in (0, 1))


def fitted_interval(counts, coeff, t, n):
    center = inner(coeff, counts) / n
    radius = F(t, n) * sum(sum(row) for row in coeff)
    return {"center": center, "radius": radius,
            "lower": max(F(0), center - radius), "upper": min(F(1), center + radius)}


def calculate():
    public_fits = check_fit()
    assessment = read(ROOT / "inputs/assessment_finest_release.json")["release"]
    meta = base.validate_release(assessment)
    original = read(ROOT / "inputs/application_result.json")
    coarse = original["certificates"]["finest"]["finite_benchmark"]
    t, n = coarse["noise_bound"]["max_abs_integer_noise"], meta["n"]
    assert (t, n) == (74, 200000)
    assert coarse["noise_bound"] == base.geometric_noise_bound(meta["beta"], 32, F(1, 200))
    old_fits = read(ROOT / "inputs/training_models.json")
    refined = read(ROOT / "inputs/post_assessment_box_refinement.json")["finite_benchmark"]
    class_rows = {(row["tree_index"], row["leaf_cap"]): row for row in refined["families"]}
    fitted_rows, comparisons = [], []
    for j, name in enumerate(TREES):
        counts = assessment["noisy_counts"][j]
        for cap in CAPS:
            pub = public_fits["trees"][j]["models"][str(cap)]
            base.validate_model(pub, meta)
            pc = coefficients(pub)
            pi = fitted_interval(counts, pc, t, n)
            classes = class_rows[j, cap]
            fitted_rows.append({
                "tree": name, "tree_index": j, "leaf_cap": cap,
                "public_only_risk": pi,
                "shared_finite_class_lower": classes["family_lower"],
                "shared_finite_class_upper": classes["family_upper"],
                "class_risk_changes_with_training_procedure": False,
                "public_only_class_regret_lower": max(F(0), pi["lower"] - classes["family_upper"]),
                "public_only_class_regret_upper": min(F(1), max(F(0), pi["upper"] - classes["family_lower"])),
                "class_regret_bound_method": "Conservative subtraction U(public fit)-L(shared finite class); not a paired class bound.",
                "absolute_risk_target": F(23, 100),
                "certifies_absolute_risk_target": pi["upper"] <= F(23, 100),
            })
            for mode in ("finest", "all_nodes"):
                private = old_fits[mode]["trees"][j]["models"][str(cap)]
                base.validate_model(private, meta)
                qc = coefficients(private)
                qi = fitted_interval(counts, qc, t, n)
                delta = [[pc[l][y] - qc[l][y] for y in (0, 1)] for l in range(8)]
                center = inner(delta, counts) / n
                radius = F(t, n) * sum(abs(v) for row in delta for v in row)
                lower, upper = max(F(-1), center - radius), min(F(1), center + radius)
                identical_loss = all(v == 0 for row in delta for v in row)
                identical_dist = all(distribution(pub, l) == distribution(private, l) for l in range(8))
                comparisons.append({
                    "tree": name, "tree_index": j, "leaf_cap": cap,
                    "private_training_mode": mode,
                    "primary": j == 0 and cap == 4 and mode == "finest",
                    "comparison": "Risk(public-only fitted predictor)-Risk(original private fitted predictor)",
                    "positive_direction": "Improvement due to the particular private fitted predictor over this public-only comparator.",
                    "public_risk": pi, "private_risk_on_finest_assessment": qi,
                    "paired_center": center, "paired_radius": radius,
                    "paired_lower": lower, "paired_upper": upper,
                    "certifies_strict_private_improvement": lower > 0,
                    "certifies_strict_public_improvement": upper < 0,
                    "certifies_private_improvement_at_least_0_01": lower >= F(1, 100),
                    "excludes_private_improvement_0_01": upper < F(1, 100),
                    "identical_integrated_binary_loss_on_every_finest_cell": identical_loss,
                    "identical_prediction_distribution_on_every_finest_cell": identical_dist,
                    "interpretation": "algebraic risk equality for every law on the declared binary target domain" if identical_loss else "finite-benchmark interval on the original simultaneous noise event",
                    "comparison_is_class_gain": False,
                })
    return {
        "schema": "public-only-retrospective-comparison-v1",
        "protocol_sha256": digest(ROOT / "protocol.json"),
        "public_fit_sha256": digest(ROOT / "results/public_only_models.json"),
        "scope": "Retrospective comparison on the uniform law of the original 200000 assessment records.",
        "confidence": {"finest_noise_event_failure_bound": F(1, 200),
                       "joint_with_original_all_node_event_failure_bound": F(1, 100),
                       "new_failure_allocation": F(0),
                       "simultaneous_for_all_listed_fits_and_pairs": True,
                       "sampling_assumption": "None for finite-benchmark target; no population claim."},
        "noise_bound": t, "assessment_n": n,
        "additional_privacy_budget": F(0), "new_randomness": False,
        "new_protected_record_access": False,
        "original_primary_results_changed": False,
        "fresh_validation": False,
        "public_only_fitted_risks_and_class_headroom": fitted_rows,
        "paired_program_comparisons": comparisons,
    }


def assess():
    result = calculate()
    write_once(ROOT / "results/assessment_results.json", result)
    return {"status": "retrospective comparison computed", "paired_comparisons": 12,
            "public_only_risk_rows": 6, "new_privacy_budget": 0,
            "primary_comparison": next(row for row in result["paired_program_comparisons"] if row["primary"])}


def replay():
    actual = calculate()
    expected = read(ROOT / "results/assessment_results.json")
    if canonical(actual) != canonical(expected):
        raise AssertionError("Replay differs from recorded results")
    return {"status": "byte-canonical replay agrees", "comparisons": 12, "new_randomness": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("freeze", "fit", "assess", "replay"))
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.command == "fit" and args.source is None:
        parser.error("fit requires the original compressed source via --source")
    result = {"freeze": freeze, "fit": lambda: fit(args.source), "assess": assess, "replay": replay}[args.command]()
    print(canonical(result))
