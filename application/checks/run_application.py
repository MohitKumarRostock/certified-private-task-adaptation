#!/usr/bin/env python3
"""Frozen application stages and data-free replay of retained private releases.

`freeze`, `train`, `assess` execute once in that order. `replay` is the default
and never accesses raw records or redraws private noise.
"""
from __future__ import annotations
import argparse
import datetime
from fractions import Fraction as F
import hashlib
import json
from pathlib import Path
import time

import private_tree_application as mechanism
import public_application as public

BASE = Path(__file__).resolve().parents[1]
RESULTS = BASE / "results"
MODES = ("finest", "all_nodes")
CAPS = (1, 2, 4)

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def unpack(obj):
    if isinstance(obj, dict):
        if "numerator" in obj and "denominator" in obj and set(obj) <= {"numerator", "denominator", "decimal"}:
            return F(obj["numerator"], obj["denominator"])
        return {key: unpack(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [unpack(value) for value in obj]
    return obj

def read(path):
    return unpack(json.loads(Path(path).read_text()))

def write_once(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as handle:
        handle.write(json.dumps(mechanism.pack(obj), indent=2, sort_keys=True) + "\n")

def frozen_contract():
    locked = read(BASE / "protected_execution_lock.json")
    for name, expected in locked["files"].items():
        if digest(BASE / name) != expected:
            amendment_path = BASE / "runner_transcript_amendment.json"
            allowed = False
            if name == "checks/run_application.py" and amendment_path.exists():
                amendment = read(amendment_path)
                allowed = (amendment["original_runner_sha256"] == expected
                    and amendment["amended_runner_sha256"] == digest(BASE / name)
                    and amendment["protected_contract_sha256"] == digest(BASE / "protected_execution_lock.json"))
            if not allowed:
                raise RuntimeError("Frozen dependency changed: " + name)
    return locked

def freeze():
    initial = read(BASE / "protocol_lock.json")
    for name, expected in initial["files"].items():
        if digest(BASE / name) != expected:
            raise RuntimeError("Pre-acquisition dependency changed: " + name)
    checked = read(BASE / "checks/private_tree_application_checks.json")
    if checked["status"] != "passed" or checked["source_sha256"] != digest(BASE / "checks/private_tree_application.py"):
        raise RuntimeError("Deterministic mechanism check is missing or stale")
    names = ["protocol.json", "protocol_lock.json", "checks/run_application.py",
             "checks/private_tree_application.py", "checks/public_application.py",
             "public/models.json", "public/role_manifest.json", "public/source_provenance.json"]
    lock = {"schema": "note24-protected-execution-lock-v1",
        "date_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "files": {name: digest(BASE / name) for name in names},
        "protected_training_or_assessment_aggregates_previously_used": False,
        "source_bytes_already_downloaded_and_parsed": True,
        "public_design_rows": 20000,
        "lock_scope": "Local execution record; not externally registered or independently timestamped."}
    write_once(BASE / "protected_execution_lock.json", lock)
    return {"status": "protected execution locked", "sha256": digest(BASE / "protected_execution_lock.json")}

def records(role):
    import numpy as np
    model = read(BASE / "public/models.json")
    data = public.source_array()
    positions = public.roles()[role]
    selected = np.asarray(data[positions])
    X, label = selected[:, :54], (selected[:, 54] == 2).astype(np.int8)
    first = public.route(X, model["score_tree"], model["score_model"])
    second = public.route(X, model["ordinary_tree"])
    # Native Python integers satisfy the exact mechanism's public domain.
    return list(zip(first.tolist(), second.tolist(), label.tolist()))

def bound_release(role, mode, raw_records=None):
    path = RESULTS / f"{role}_{mode}_release.json"
    if path.exists():
        result = read(path)
        mechanism.validate_release(result["release"])
        if result["contract_sha256"] != digest(BASE / "protected_execution_lock.json"):
            raise RuntimeError("Retained release belongs to a different frozen contract")
        return result["release"]
    if raw_records is None:
        raise RuntimeError("A new release requires the explicitly selected protected role")
    result = mechanism.release(raw_records, n=200000, mode=mode, depth=3, tree_count=2, alpha=F(1, 2))
    write_once(path, {"contract_sha256": digest(BASE / "protected_execution_lock.json"),
        "role": role, "mode": mode, "release": result,
        "observable_scope": "Noisy counts and public metadata only; no seed or raw count."})
    return result

def train():
    frozen_contract()
    if (RESULTS / "training_lock.json").exists():
        raise RuntimeError("Training already completed; use replay instead of drawing new noise")
    need_raw = any(not (RESULTS / f"training_{mode}_release.json").exists() for mode in MODES)
    raw = records("training") if need_raw else None
    fits = {}
    for mode in MODES:
        released = bound_release("training", mode, raw)
        start = time.perf_counter()
        selected = [mechanism.select_tree_budgets(released, j, leaf_caps=CAPS, q=10, max_outputs=4, r=4) for j in range(2)]
        fits[mode] = {"trees": selected, "postprocessing_seconds": time.perf_counter() - start}
    del raw
    write_once(RESULTS / "training_models.json", fits)
    names = [f"training_{mode}_release.json" for mode in MODES] + ["training_models.json"]
    write_once(RESULTS / "training_lock.json", {"public_protocol_date": read(BASE / "protocol.json")["date"],
        "frozen_before_assessment": True, "files": {name: digest(RESULTS / name) for name in names},
        "contract_sha256": digest(BASE / "protected_execution_lock.json")})
    return {"status": "training completed and frozen", "assessment_outcomes_used": False,
            "models": 12, "releases": 2, "noise_redrawn_on_resume": False}

def load_training():
    lock = read(RESULTS / "training_lock.json")
    for name, expected in lock["files"].items():
        if digest(RESULTS / name) != expected:
            raise RuntimeError("Frozen training artifact changed")
    fits = read(RESULTS / "training_models.json")
    for mode in MODES:
        for tree in fits[mode]["trees"]:
            tree["models"] = {int(cap): model for cap, model in tree["models"].items()}
    return fits

def decisions(certificate):
    by_key = {(row["tree_index"], row["leaf_cap"]): row for row in certificate["families"]}
    output = {"same_budget": [], "cap2_to_cap4": [], "absolute_risk": []}
    gamma, target = F(1, 100), F(23, 100)
    for cap in CAPS:
        baseline, enhanced = by_key[1, cap], by_key[0, cap]
        finite = mechanism.comparisons(certificate, baseline_index=1, enhancement_index=0,
                                      requested_gain=gamma, leaf_cap=cap)
        continuous_feasible = baseline["continuous_private_summary_lower_if_bridge_applies"] - enhanced["fitted_upper"]
        continuous_class_upper = baseline["family_upper"] - enhanced["continuous_private_summary_lower_if_bridge_applies"]
        output["same_budget"].append({**finite,
            "baseline": "ordinary_axis", "enhancement": "score_or_matched_native_G",
            "continuous_baseline_feasible_gain_lower": continuous_feasible,
            "continuous_class_gain_upper": continuous_class_upper,
            "accept_continuous_baseline_feasible_gain": continuous_feasible >= gamma,
            "exclude_continuous_summary_gain": continuous_class_upper < gamma})
        for j, family in [(0, "score_or_matched_native_G"), (1, "ordinary_axis")]:
            row = by_key[j, cap]
            output["absolute_risk"].append({"family": family, "leaf_cap": cap, "target": target,
                "upper": row["fitted_upper"], "accept": row["fitted_upper"] <= target})
    for j, family in [(0, "score_or_matched_native_G"), (1, "ordinary_axis")]:
        small, large = by_key[j, 2], by_key[j, 4]
        grid_upper = small["family_upper"] - large["family_lower"]
        continuous_upper = small["family_upper"] - large["continuous_private_summary_lower_if_bridge_applies"]
        output["cap2_to_cap4"].append({"family": family, "requested_gain": gamma,
            "finite_class_gain_upper": grid_upper, "continuous_class_gain_upper": continuous_upper,
            "exclude_finite_gain": grid_upper < gamma, "exclude_continuous_gain": continuous_upper < gamma,
            "scope": "same public tree; expanding allowed pruning cap2 to4; not another tree or arbitrary summary"})
    return output

def postprocess(fits, assess_releases):
    certificates = {}
    for mode in MODES:
        trained = [tree["models"] for tree in fits[mode]["trees"]]
        start = time.perf_counter()
        finite = mechanism.assess_budgets(assess_releases[mode], trained, leaf_caps=CAPS,
                                         q=10, max_outputs=4, r=4, failure_noise=F(1, 200))
        elapsed = time.perf_counter() - start
        conditional = mechanism.conditional_iid_endpoints(finite, failure_class_tail=F(1, 900), failure_fixed_tail=F(1, 900))
        certificates[mode] = {"finite_benchmark": finite, "conditional_iid": conditional,
            "finite_decisions": decisions(finite), "conditional_decisions": decisions(conditional),
            "assessment_postprocessing_seconds": elapsed}
    return {"schema": "note24-application-result-v1", "protocol_sha256": digest(BASE / "protocol.json"),
        "public_models_sha256": digest(BASE / "public/models.json"),
        "protected_contract_sha256": digest(BASE / "protected_execution_lock.json"),
        "certificates": certificates,
        "confidence": {"finite_benchmark_joint_failure": F(1, 100), "conditional_iid_joint_failure": F(1, 20),
            "finite_target": "uniform law of the200000fixed assessment records",
            "population_sampling_established": False},
        "privacy": {"protected_unit": "one complete feature/target row in a fixed role",
            "each_mode_role_nominal_alpha": F(1, 2), "complete_offline_nominal_alpha": F(1),
            "complete_offline_exact_alpha": "4log(9/8)+16log(33/32)<1",
            "query_epsilon": "log4", "public_development_rows_not_protected": 20000,
            "randomness_model": "ideal independent uniform integers implemented with secrets.randbelow",
            "scope_excludes": "raw records, private routing/timing, seeds, sampler calls and hardware side channels"},
        "matched_control": {"native_G_and_ordinary_score_family_identical": True,
            "basis": "proved global strict monotonicity and identical compiled integer predicates",
            "additional_private_release": False, "exclusive_geometric_class_gain": F(0)},
        "sampling_or_releases_repeated_for_success": False}

def assess():
    frozen_contract()
    fits = load_training()
    if (RESULTS / "application_result.json").exists():
        raise RuntimeError("Assessment already completed; replay retained releases instead")
    need_raw = any(not (RESULTS / f"assessment_{mode}_release.json").exists() for mode in MODES)
    raw = records("assessment") if need_raw else None
    released = {mode: bound_release("assessment", mode, raw) for mode in MODES}
    del raw
    result = postprocess(fits, released)
    write_once(RESULTS / "application_result.json", result)
    return {"status": "one protected assessment completed", "result_sha256": digest(RESULTS / "application_result.json"),
            "finite_joint_confidence": "99%", "population_claim": "conditional on additional unverified iid sampling", "new_noise_releases": 2}

def strip_times(obj):
    if isinstance(obj, dict):
        return {key: strip_times(value) for key, value in obj.items() if not key.endswith("seconds")}
    if isinstance(obj, (list, tuple)):
        return [strip_times(value) for value in obj]
    return obj

def replay():
    frozen_contract()
    fits = load_training()
    for mode in MODES:
        released = bound_release("training", mode)
        for j in range(2):
            again = mechanism.select_tree_budgets(released, j, leaf_caps=CAPS, q=10, max_outputs=4, r=4)
            if mechanism.pack(again) != mechanism.pack(fits[mode]["trees"][j]):
                raise AssertionError("Training replay differs from retained model")
    assess_releases = {mode: bound_release("assessment", mode) for mode in MODES}
    result = postprocess(fits, assess_releases)
    retained = read(RESULTS / "application_result.json")
    if mechanism.pack(strip_times(result)) != mechanism.pack(strip_times(retained)):
        raise AssertionError("Assessment replay differs from retained certificate")
    return {"status": "passed", "training_models_replayed": 12,
            "assessment_family_rows_replayed": 12, "raw_data_accessed": False,
            "new_noise_drawn": False, "retained_results_changed": False,
            "result_sha256": digest(RESULTS / "application_result.json")}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?", default="replay", choices=["freeze", "train", "assess", "replay"])
    args = parser.parse_args()
    print(json.dumps(mechanism.pack(globals()[args.command]()), indent=2))
