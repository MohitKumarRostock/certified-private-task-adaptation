#!/usr/bin/env python3
"""One-shot, protocol-locked assessment-before-training research continuation.

Only the explicitly requested row indices are indexed from the public-source
cache. Raw selected rows and histograms are internal; the retained outputs are
protected counts and their postprocessing. A started release is never retried.
The fixed-source sampling and privacy claims assume independent ideal uniform
integer draws. Public index randomness is distinct from unpublished DP noise.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as F
import hashlib
import importlib.util
import json
from pathlib import Path
import secrets
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
CAPS = (1, 2, 4)
NAMES = ("score", "ordinary_axis")


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


base = module("prospective_frozen_private", ROOT / "vendor/private_tree_application.py")
public = module("prospective_frozen_public", ROOT / "vendor/public_application.py")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1048576):
            h.update(block)
    return h.hexdigest()


def unpack(value):
    if isinstance(value, dict):
        if set(value) <= {"numerator", "denominator", "decimal"} and "numerator" in value and "denominator" in value:
            return F(value["numerator"], value["denominator"])
        return {key: unpack(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unpack(item) for item in value]
    return value


def read(path):
    return unpack(json.loads(Path(path).read_text()))


def canonical(value):
    return json.dumps(base.pack(value), indent=2, sort_keys=True) + "\n"


def write_once(path, value):
    path = Path(path)
    with path.open("x") as stream:
        stream.write(canonical(value))


def utc():
    return datetime.now(timezone.utc).isoformat()


def clip(value):
    return min(F(1), max(F(0), value))


def locked_files():
    names = ["protocol.json", "prospective_gate.py"]
    names += sorted(str(path.relative_to(ROOT)) for folder in ("vendor", "inputs")
                    for path in (ROOT / folder).iterdir() if path.is_file())
    return {name: digest(ROOT / name) for name in names}


def check_lock():
    lock = read(ROOT / "protocol_lock.json")
    for name, expected in lock["files"].items():
        if digest(ROOT / name) != expected:
            raise RuntimeError("A protocol-locked input changed: " + name)
    return lock


def public_constants():
    protocol = read(ROOT / "protocol.json")
    M, n, p = protocol["pool_n"], protocol["assessment_n"], 32
    s, failure_s = F(187, 50000), F(1, 25)
    rho = 1 - F(n - 1, M)
    x = 2 * n * s * s / rho
    polynomial = base._exp_lower(x, terms=15)
    assert polynomial >= F(2 * p) / failure_s
    noise = base.geometric_noise_bound(F(4, 5), p, F(1, 100))
    assert noise["max_abs_integer_noise"] == 36
    assert 36 + n * s == 410
    return {"M": M, "n": n, "coordinates": p, "serfling_rho": rho,
            "sampling_radius": s, "sampling_failure_requested": failure_s,
            "sampling_failure_certified_upper": F(2 * p) / polynomial,
            "positive_taylor_degree": 15, "taylor_argument": x,
            "taylor_lower_bound": polynomial, "noise": noise,
            "sample_count_width": F(36), "finite_pool_count_width": F(410),
            "finite_pool_frequency_width": F(41, 10000),
            "finite_pool_joint_failure_upper": F(1, 20),
            "grid_bridge": F(1, 400), "requested_gain": F(1, 100)}


def freeze():
    constants = public_constants()
    write_once(ROOT / "protocol_lock.json", {
        "schema": "prospective-finite-pool-local-lock-v1", "time_utc": utc(),
        "files": locked_files(), "public_constants": constants,
        "fresh_role_values_inspected": False, "fresh_partition_drawn": False,
        "scope": "Local execution lock, not externally witnessed preregistration. Original study and retrospective control already inspected."})
    return {"status": "protocol and implementation frozen", "fresh_records_indexed": 0}


def partition():
    import numpy as np
    check_lock()
    if (ROOT / "partition_started.json").exists():
        raise RuntimeError("Partition already started; no redraw.")
    original = public.roles()
    pool = np.asarray(original["unused"], dtype="<i8")
    manifest = read(ROOT / "inputs/role_manifest.json")
    assert hashlib.sha256(pool.tobytes()).hexdigest() == manifest["role_index_sha256"]["unused"]
    protocol = read(ROOT / "protocol.json")
    n, M = protocol["assessment_n"], protocol["pool_n"]
    assert len(pool) == M == 161012 and n == 100000
    write_once(ROOT / "partition_started.json", {"time_utc": utc(),
        "protocol_lock_sha256": digest(ROOT / "protocol_lock.json"),
        "values_accessed": False, "redraw_permitted": False})
    # Partial Fisher--Yates with exact uniform integers: uniform n-subset,
    # independently of all record values. The complement is reserved.
    for i in range(n):
        j = i + secrets.randbelow(M - i)
        pool[i], pool[j] = pool[j], pool[i]
    for name, values in (("assessment", pool[:n]), ("reserved_training", pool[n:])):
        with (ROOT / "public" / (name + "_indices.npy")).open("xb") as stream:
            np.save(stream, values, allow_pickle=False)
    write_once(ROOT / "public/partition_manifest.json", {
        "schema": "uniform-finite-pool-partition-v1", "time_utc": utc(),
        "algorithm": "partial Fisher-Yates; secrets.randbelow(M-i), i=0,...,n-1",
        "randomness_model": "independent ideal uniform integers; no fixed pseudorandom seed",
        "pool_n": M, "assessment_n": n, "reserved_training_n": M - n,
        "pool_original_role_sha256": manifest["role_index_sha256"]["unused"],
        "files": {name: digest(ROOT / "public" / name) for name in
                  ("assessment_indices.npy", "reserved_training_indices.npy")},
        "fresh_record_values_accessed": False, "partition_public": True,
        "DP_noise_seeds_published": False})
    return {"status": "one uniform partition frozen", "assessment_n": n, "reserved_training_n": M - n}


def check_partition():
    check_lock()
    manifest = read(ROOT / "public/partition_manifest.json")
    for name, expected in manifest["files"].items():
        if digest(ROOT / "public" / name) != expected:
            raise RuntimeError("Public index partition changed.")
    return manifest


def routed_role(cache, role):
    """Index only the declared role from the read-only row-addressable cache.

    The source cache is a public acquisition artifact predating this protocol.
    Mapping its header is not an analysis of unrequested records. No entire
    array conversion, raw-data checksum, raw count or row loss is output here.
    """
    import numpy as np
    protocol = read(ROOT / "protocol.json")
    if role not in ("assessment", "reserved_training"):
        raise ValueError("Unknown public role.")
    if role == "reserved_training":
        decision = read(ROOT / "results/gate_decision.json")
        if decision["decision"] != "run":
            raise RuntimeError("Gate prohibits reserved-training access.")
    indices = np.load(ROOT / "public" / (role + "_indices.npy"), allow_pickle=False)
    source = np.load(cache, mmap_mode="r", allow_pickle=False)
    if source.shape != (581012, 55) or source.dtype != np.dtype("int32"):
        raise ValueError("Public source cache schema differs from frozen acquisition.")
    expected = protocol["assessment_n"] if role == "assessment" else protocol["reserved_training_n"]
    assert len(indices) == expected
    public_model = read(ROOT / "inputs/public_models.json")
    # Each selected row is copied once; no reserved row is indexed on stop.
    for start in range(0, expected, 4096):
        selected = source[indices[start:start + 4096]]
        X = selected[:, :54]
        score = public.route(X, public_model["score_tree"], public_model["score_model"])
        axis = public.route(X, public_model["ordinary_tree"], None)
        labels = selected[:, 54] == 2
        for a, b, label in zip(score, axis, labels):
            yield int(a), int(b), int(label)


def assess_once(cache):
    check_partition()
    if (ROOT / "assessment_started.json").exists():
        raise RuntimeError("Assessment already started; never redraw its private noise.")
    write_once(ROOT / "assessment_started.json", {"stage_order": "after partition, before protected assessment",
        "protocol_lock_sha256": digest(ROOT / "protocol_lock.json"),
        "partition_manifest_sha256": digest(ROOT / "public/partition_manifest.json"),
        "release_calls_authorized": 1, "reserved_training_access_authorized": False})
    n = read(ROOT / "protocol.json")["assessment_n"]
    released = base.release(routed_role(cache, "assessment"), n=n,
                            mode="finest", depth=3, tree_count=2, alpha=F(1))
    # Persist the sole release before optimization or reporting can fail.
    write_once(ROOT / "results/assessment_release.json", released)
    return {"status": "one protected assessment release retained", "records_in_assessment": n}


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


def class_risks(released, width):
    # All integrated binary-loss coefficients are nonnegative. Therefore each
    # candidate's box endpoints are its exact risk on shifted signed counts.
    # Existing count optimizer is valid for signed released integers as well.
    assert F(width).denominator == 1
    outputs = {}
    for name, sign in (("lower", -1), ("upper", 1)):
        shifted = {"schema": released["schema"], "public": released["public"],
            "noisy_counts": [[[x + sign * int(width) for x in row] for row in block]
                             for block in released["noisy_counts"]]}
        outputs[name] = [base.select_tree_budgets(shifted, j, leaf_caps=CAPS) for j in (0, 1)]
    return outputs


def all_endpoints():
    check_partition()
    released = read(ROOT / "results/assessment_release.json")
    anchors = read(ROOT / "inputs/public_only_models.json")["trees"]
    constants = public_constants()
    rows = []
    for target, width, failure in (("assessment_sample", F(36), F(1, 100)),
                                    ("full_finite_pool", F(410), F(1, 20))):
        classes = class_risks(released, width)
        for j in (0, 1):
            for cap in CAPS:
                anchor = anchors[j]["models"][str(cap)]
                fitted = individual_risk(released, anchor, width)
                family = {kind: clip(classes[kind][j]["models"][cap]["noisy_risk"]) for kind in ("lower", "upper")}
                paired = paired_maxima(released, anchor, width, cap)
                rows.append({"target": target, "tree": NAMES[j], "tree_index": j, "leaf_cap": cap,
                    "anchor_used_leaves": anchor["used_leaves"], "public_fit_risk": fitted,
                    "finite_class_risk": family, "finite_class_headroom": paired,
                    "continuous_class_risk_lower": clip(family["lower"] - F(1, 400)),
                    "continuous_headroom_upper": clip(paired["upper"] + F(1, 400)),
                    "unpaired_finite_headroom_upper": clip(fitted["upper"] - family["lower"]),
                    "unpaired_continuous_headroom_upper": clip(fitted["upper"] - family["lower"] + F(1, 400)),
                    "count_width": width, "joint_failure_upper": failure})
    return {"schema": "prospective-paired-finite-pool-results-v1", "constants": constants,
        "assessment_release_sha256": digest(ROOT / "results/assessment_release.json"),
        "rows": rows, "primary_target": "full_finite_pool", "primary_tree": "score", "primary_leaf_cap": 4,
        "finite_pool_scope": "Uniform law on the original unused161012records; coverage over the uniform partition and release noise, conditional on the fixed source/public construction.",
        "population_sampling_or_external_transfer_claim": False}


def decide():
    result = all_endpoints()
    write_once(ROOT / "results/assessment_results.json", result)
    primary = next(row for row in result["rows"] if row["target"] == "full_finite_pool" and row["tree_index"] == 0 and row["leaf_cap"] == 4)
    upper = primary["continuous_headroom_upper"]
    decision = "stop" if upper < F(1, 100) else "run"
    write_once(ROOT / "results/gate_decision.json", {
        "schema": "prospective-training-access-decision-v1", "stage_order": "after retained assessment, before any reserved-training access",
        "decision": decision, "primary_target": "full_finite_pool", "primary_tree": "score", "primary_leaf_cap": 4,
        "paired_finite_headroom_upper": primary["finite_class_headroom"]["upper"],
        "continuous_headroom_upper": upper, "requested_gain": F(1, 100),
        "strict_inequality_required": True, "assessment_records_indexed": 100000,
        "reserved_training_records_indexed_before_decision": 0,
        "reserved_training_n": 61012,
        "complete_procedure_alpha_exact": "4*log(5/4)", "complete_procedure_alpha_upper": F(1),
        "joint_finite_pool_failure_upper": F(1, 20),
        "assessment_results_sha256": digest(ROOT / "results/assessment_results.json"),
        "decision_scope": "Exclusion of gain0.01over the frozen public-only fit within this score-tree continuous-summary family; no claim every positive gain is excluded."})
    return {"decision": decision, "continuous_headroom_upper": upper, "reserved_training_records_indexed_so_far": 0}


def complete(cache):
    check_partition()
    decision = read(ROOT / "results/gate_decision.json")
    if (ROOT / "results/completion.json").exists():
        raise RuntimeError("Procedure already completed; use replay.")
    anchors = read(ROOT / "inputs/public_only_models.json")["trees"]
    if decision["decision"] == "stop":
        selected = anchors[0]["models"]["4"]
        training_records = 0
        assert not (ROOT / "training_started.json").exists()
    else:
        if (ROOT / "training_started.json").exists():
            raise RuntimeError("Training already started; never redraw its noise.")
        write_once(ROOT / "training_started.json", {"stage_order": "after run decision, before protected training",
            "gate_decision_sha256": digest(ROOT / "results/gate_decision.json"),
            "predeclared_release_calls": 1, "role": "reserved_training"})
        released = base.release(routed_role(cache, "reserved_training"), n=61012,
                                mode="finest", depth=3, tree_count=2, alpha=F(1))
        write_once(ROOT / "results/training_release.json", released)
        fits = [base.select_tree_budgets(released, j, leaf_caps=CAPS) for j in (0, 1)]
        write_once(ROOT / "results/training_models.json", {"trees": fits})
        selected = fits[0]["models"][4]
        training_records = 61012
    assessment = read(ROOT / "results/assessment_release.json")
    validation = {target: {"risk": individual_risk(assessment, selected, width),
        "gain_over_public_fit": fitted_pair(assessment, anchors[0]["models"]["4"], selected, width)}
        for target, width in (("assessment_sample", F(36)), ("full_finite_pool", F(410)))}
    write_once(ROOT / "results/completion.json", {
        "schema": "prospective-gate-completion-v1", "stage_order": "after the fixed gate branch",
        "decision": decision["decision"], "selected_predictor": selected, "selected_predictor_validation": validation,
        "assessment_records_indexed": 100000, "reserved_training_records_indexed": training_records,
        "total_records_indexed": 100000 + training_records,
        "reserved_training_records_not_indexed": 61012 - training_records,
        "training_release_executed": training_records > 0,
        "old_study_training_records_retroactively_saved": 0,
        "privacy_contract": "Conditional on each public index partition, complete-procedure alpha=4log(5/4)<1; local epsilon=log4 for every released query. Ideal independent uniform-integer primitive.",
        "comparison": "Declared two-role pipeline that unconditionally reads its reserved training role, not a globally data-minimal protocol or an assessment-reuse optimizer.",
        "gate_decision_sha256": digest(ROOT / "results/gate_decision.json")})
    return {"status": "prospective pipeline completed", "decision": decision["decision"], "reserved_training_records_indexed": training_records}


def replay():
    check_partition()
    calculated = all_endpoints()
    retained = read(ROOT / "results/assessment_results.json")
    assert canonical(calculated) == canonical(retained)
    decision = read(ROOT / "results/gate_decision.json")
    completion = read(ROOT / "results/completion.json")
    row = next(row for row in calculated["rows"] if row["target"] == "full_finite_pool" and row["tree_index"] == 0 and row["leaf_cap"] == 4)
    assert decision["decision"] == ("stop" if row["continuous_headroom_upper"] < F(1, 100) else "run")
    assert completion["decision"] == decision["decision"]
    assert completion["reserved_training_records_indexed"] == (0 if decision["decision"] == "stop" else 61012)
    return {"status": "exact retained-output replay passed", "rows": len(calculated["rows"]),
            "new_raw_access_or_noise": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("constants", "freeze", "partition", "assess", "decide", "complete", "replay"))
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    if args.command in ("assess", "complete") and args.cache is None:
        parser.error("--cache is required for an authorized raw-access stage")
    functions = {"constants": public_constants, "freeze": freeze, "partition": partition,
                 "assess": lambda: assess_once(args.cache), "decide": decide,
                 "complete": lambda: complete(args.cache), "replay": replay}
    print(canonical(functions[args.command]()), end="")


if __name__ == "__main__":
    main()
