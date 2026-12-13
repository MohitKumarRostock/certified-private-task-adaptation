#!/usr/bin/env python3
"""Independently audit retained public synthetic outputs without new draws.

No producer import or execution. Fractions reconstruct every randomized-loss
row; Python integer enumeration recomputes every fit, certificate and policy.
NumPy is used only to read the public retained NPZ container.
"""
from __future__ import annotations

import argparse
import ast
import csv
from fractions import Fraction as F
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
SYN = ROOT.parent / "synthetic"
M, CD, SCALE = 100000, 500, 1000000
RD = M * CD
POP = (32500, 17500, 17500, 32500)
GAMMA, BRIDGE = F(1, 200), F(1, 400)
CONT = F(2419, 10000)
ASSERTIONS = 0


def check(condition, description):
    global ASSERTIONS
    ASSERTIONS += 1
    if not condition:
        raise AssertionError(description)


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frac(value):
    return F(value["numerator"], value["denominator"])


def csv_rows(name):
    with (SYN / "results" / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


def approximately(actual, expected, label, *, tolerance=2e-12):
    check(abs(float(actual) - float(expected)) <= tolerance, label)


def statistics(integers, denominator=1):
    count = len(integers)
    total = sum(integers)
    mean = F(total, count * denominator)
    # SE^2 = (sum(x^2)-sum(x)^2/N)/(N*(N-1)), after scaling.
    variance_of_mean = F(count * sum(x * x for x in integers) - total * total,
                         count * count * (count - 1) * denominator * denominator)
    check(variance_of_mean >= 0, "nonnegative exact Monte Carlo variance")
    return mean, math.sqrt(float(variance_of_mean))


def clip_integer(value, denominator):
    return max(0, min(denominator, value))


def direct_catalog():
    books = [(a,) for a in range(11)] + list(itertools.combinations_with_replacement(range(11), 2))
    descriptors, coefficients = [], []
    for book in books:
        for cells in (1, 2):
            for assignment in itertools.product(range(len(book)), repeat=cells):
                routed = (assignment[0], assignment[0]) if cells == 1 else assignment
                losses = []
                for action in routed:
                    for target in (0, 1):
                        value = sum(F(4 if output == action else 1, len(book) + 3) * (F(target) - F(tick, 10)) ** 2
                                    for output, tick in enumerate(book))
                        check((value * CD).denominator == 1, "integer representation of direct probability loss")
                        losses.append(int(value * CD))
                descriptors.append({"model_id": len(descriptors), "codebook_tenths": list(book),
                    "retained_cells": cells, "assignments": list(assignment),
                    "loss_coefficient_numerators": losses, "loss_coefficient_denominator": CD})
                coefficients.append(tuple(losses))
    return descriptors, coefficients


def verify_design(protocol, models, coefficients):
    check(models == read(SYN / "models.json"), "all frozen model descriptions and tie order")
    check(len(models) == 418 and protocol["sorted_codebooks"] == 77, "catalog sizes")
    check(protocol["population_size"] == M and protocol["population_counts"] == list(POP), "fixed finite law")
    check(protocol["assessment_sizes"] == [50, 200, 1000, 5000, 20000, 50000], "all fixed sample sizes")
    check(protocol["replicates_per_size"] == 1000, "fixed replicate count")
    check(frac(protocol["gamma"]) == GAMMA and frac(protocol["continuous_grid_allowance"]) == BRIDGE, "fixed gain and bridge")
    check(frac(protocol["geometric_beta"]) == F(2, 3), "noise parameter")
    # The two equally likely H values have target means .35 and .65.
    check(F(POP[1], POP[0] + POP[1]) == F(7, 20), "H0 target mean")
    check(F(POP[3], POP[2] + POP[3]) == F(13, 20), "H1 target mean")
    lo, hi = F(7, 20) + F(3, 10) * F(1, 5), F(7, 20) + F(3, 10) * F(4, 5)
    check((lo, hi) == (F(41, 100), F(59, 100)), "posterior target-mean endpoints")
    continuous = F(1, 2) - (lo ** 2 + hi ** 2) / 2
    check(continuous == CONT == frac(protocol["continuous_optimum"]), "exact continuous optimum")
    # Directly integrate the attaining randomized response with posterior decoders.
    attained = sum(F(POP[2 * h + y], M) * F(4 if z == h else 1, 5) * (F(y) - (lo, hi)[z]) ** 2
                   for h in range(2) for y in range(2) for z in range(2))
    check(attained == CONT, "continuous optimum attained by a valid log4 channel")
    true_num = [sum(c * p for c, p in zip(row, POP)) for row in coefficients]
    check(F(min(true_num), RD) == F(121, 500) == frac(protocol["grid_optimum"]), "full catalog grid optimum")
    anchors = {name: entry["model_id"] for name, entry in protocol["anchors"].items()}
    check(set(anchors) == {"weak_constant", "good_rr"}, "both fixed anchor contexts")
    for name, mid in anchors.items():
        entry = protocol["anchors"][name]
        check(F(true_num[mid], RD) == frac(entry["true_risk"]), "public true risk")
        check(F(true_num[mid], RD) - CONT == frac(entry["true_continuous_headroom"]), "public true continuous headroom")
    check(F(true_num[anchors["weak_constant"]], RD) - CONT == F(81, 10000) > GAMMA, "weak anchor genuinely permits requested gain")
    check(F(true_num[anchors["good_rr"]], RD) - CONT == F(1, 10000) < GAMMA, "good anchor near continuous optimum")
    # The count-sensitivity parameter implies exp(alpha)=(3/2)^2<e.
    check(F(9, 4) < sum(F(1, math.factorial(k)) for k in range(5)), "central privacy parameter below one")
    beta, t = F(2, 3), 15
    check(8 * beta ** (t + 1) / (1 + beta) <= F(1, 100) < 8 * beta ** t / (1 + beta), "exact four-coordinate noise union tail")
    exponential_lower = sum(F(53, 10) ** k / math.factorial(k) for k in range(101))
    check(exponential_lower > 200, "log200 below 5.3")
    for radius in protocol["radii"]:
        n = radius["assessment_n"]
        s = F(radius["sampling_radius_numerator"], radius["sampling_radius_denominator"])
        target = F(M - n + 1, M) * F(53, 10) / (2 * n)
        check(s * s >= target and (s - F(1, SCALE)) ** 2 < target, "minimal outward micro-grid sampling radius")
        check(radius["noise_radius"] == t and radius["omega_numerator"] == t * SCALE + n * radius["sampling_radius_numerator"], "combined count width")
        check(radius["certificate_denominator"] == CD * n * SCALE and radius["training_n"] == M - n, "normalization and complement size")
    return true_num, anchors


def inspect_sampling_source(lock):
    source = (SYN / "public_synthetic_comparison.py").read_text()
    nodes = {node.name: node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}
    rng = ast.get_source_segment(source, nodes["rng_for"])
    run = ast.get_source_segment(source, nodes["run"])
    failure = ast.get_source_segment(source, nodes["failure_counts"])
    noise = ast.get_source_segment(source, nodes["noise"])
    check("SeedSequence([SEED,n,rep,stream])" in rng and "PCG64" in rng, "separate indexed public PRNG streams")
    check('rng_for(n,rep,0).multivariate_hypergeometric(POP,n,method="marginals")' in run, "without-replacement count-space sampler")
    check("noise(rng_for(n,rep,1))" in run and "noise(rng_for(n,rep,2))" in run, "separate assessment and training noise streams")
    check("T=POP[None,:]-A" in run, "training role is complement rather than independent replacement draw")
    check("rng.integers(0,3,size=len(active),dtype=np.int64) != 0" in failure, "geometric failures with success 1/3")
    check("failure_counts(rng,4)-failure_counts(rng,4)" in noise, "two independent one-sided geometric draws")
    check(run.index('for name,key in') < run.index('A[rep]=rng_for'), "locked hashes checked before random outcomes")
    check('if receipt.exists()' in run and 'no overwrite or second run' in run, "one-attempt guard")
    check(lock["random_outcomes_generated"] is False, "local lock precedes random outcomes")
    return {"sampling": "Count-space multivariate hypergeometric sampling; exact complementary training counts.",
        "streams": "Distinct SeedSequence identifiers for count sampling and both noise vectors; public seeded PCG64 simulation, not a proof of independent physical entropy.",
        "producer_imported_or_executed_by_audit": False, "new_random_draws": 0}


def theorem_toys():
    # Three genuine constant-prediction loss rows on two finest cells.
    coeff = [tuple((g - y) ** 2 for _ in range(2) for y in (0, 1)) for g in (F(0), F(1, 2), F(1))]
    p = (F(19, 40), F(1, 40), F(19, 40), F(1, 40))
    cases = [((F(0),) * 4, F(19, 40)), (p, F(1, 100)), ((F(-1), F(2), F(0), F(0)), F(1, 10))]
    toy_checks = 0
    strict_boundary_checked = False
    for phat, u in cases:
        scores = [sum(a * b for a, b in zip(c, phat)) for c in coeff]
        erm = min(range(3), key=lambda i: (scores[i], i))
        B = [min(F(1), max(F(0), max(sum((ca - cb) * z for ca, cb, z in zip(a, b, phat)) + u * sum(abs(ca - cb) for ca, cb in zip(a, b)) for b in coeff))) for a in coeff]
        event = all(abs(x - y) <= u for x, y in zip(phat, p))
        risks = [sum(a * b for a, b in zip(c, p)) for c in coeff]
        for public in range(3):
            selected = public if B[public] <= B[erm] else erm
            for gamma in (F(1, 10), F(1, 2), F(19, 20), F(99, 100)):
                stop_old, stop_new = B[public] < gamma, B[selected] < gamma
                check(not (stop_old and not stop_new), "toy pathwise run inclusion even off event")
                toy_checks += 1
                for training in range(3):
                    old = public if stop_old else training
                    new = selected if stop_new else training
                    if event:
                        check(risks[new] <= risks[old] + gamma and risks[new] <= risks[training] + gamma, "toy event risk comparison")
                        toy_checks += 1
            if B[selected] > 0:
                check(not (B[selected] < B[selected]), "strict stop boundary must run on equality")
                strict_boundary_checked = True
        if phat == (F(0),) * 4:
            check(B[1] < B[erm] and risks[1] > risks[erm], "smaller certificate need not mean smaller true risk")
            toy_checks += 1
    return {"checks": toy_checks, "strict_stop_boundary_checked": strict_boundary_checked,
        "fixtures": "Actual constant-prediction losses; zero, ordinary and signed released vectors; event and off-event cases; all public/training choices; smaller certificate with worse true risk."}


def audit():
    protocol, lock = read(SYN / "protocol.json"), read(SYN / "protocol_lock.json")
    for name, key in (("protocol.json", "protocol_sha256"), ("models.json", "models_sha256"),
                      ("analytic_preflight.json", "analytic_preflight_sha256"), ("public_synthetic_comparison.py", "code_sha256")):
        check(sha(SYN / name) == lock[key], "frozen source/input " + name)
    models, C = direct_catalog()
    true_num, anchors = verify_design(protocol, models, C)
    sampling_review = inspect_sampling_source(lock)
    toys = theorem_toys()
    reps = protocol["replicates_per_size"]
    summary = {(int(r["assessment_n"]), r["anchor"], r["policy"]): r for r in csv_rows("policy_summary.csv")}
    contrasts = {(int(r["assessment_n"]), r["anchor"], r["left_policy"], r["right_policy"]): r for r in csv_rows("paired_comparisons.csv")}
    ablations = {(int(r["assessment_n"]), r["anchor"], r["method"], r["anchor_rule"]): r for r in csv_rows("certificate_ablation.csv")}
    coverage = {(int(r["assessment_n"]), r["anchor"]): r for r in csv_rows("coverage_diagnostics.csv")}
    invariants = {(r["assessment_n"], r["anchor"]): r for r in read(SYN / "results/invariant_checks.json")}
    groups = {}
    for row in csv_rows("policy_outcomes.csv"):
        key = (int(row["assessment_n"]), row["anchor"], row["policy"])
        groups.setdefault(key, []).append(row)
    check(len(groups) == 60 and all(len(rows) == reps for rows in groups.values()), "all sixty thousand principal policy rows")
    for rows in groups.values():
        check([int(row["replicate"]) for row in rows] == list(range(reps)), "complete replicate order")
    check(len(summary) == 60 and len(contrasts) == 60 and len(ablations) == 72 and len(coverage) == 12, "all aggregate rows retained")
    data = np.load(SYN / "results/draws_and_bounds.npz", allow_pickle=False)
    check(data["population_counts"].tolist() == list(POP), "saved population")
    check(data["model_coefficients"].tolist() == [list(c) for c in C], "saved direct coefficients")
    check(data["true_risk_numerators"].tolist() == true_num, "saved true risks")
    differences = {}
    for anchor in range(len(C)):
        differences[anchor] = [(tuple(a - b for a, b in zip(C[anchor], candidate)), sum(abs(a - b) for a, b in zip(C[anchor], candidate))) for candidate in C]
    sums = [sum(c) for c in C]
    actual_checks = []
    kernel_evaluations = 0
    for radius in protocol["radii"]:
        n, W, den, snum = (radius[k] for k in ("assessment_n", "omega_numerator", "certificate_denominator", "sampling_radius_numerator"))
        prefix = f"n{n}_"
        A, ZA, T, ZT = [data[prefix + key].tolist() for key in ("assessment_counts", "assessment_noise", "training_counts", "training_noise")]
        for array in (A, ZA, T, ZT):
            check(len(array) == reps and all(len(row) == 4 for row in array), "full count/noise shape")
        expected = {anchor: {name: [] for name in protocol["policies"]} for anchor in anchors}
        collect = {anchor: {"noise": [], "training_noise": [], "sampling": [], "joint": [], "envelope": [], "cover_A": [], "cover_P": [], "cover_two": [], "choose_public": [], "public_stop": [], "two_stop": [], "B_P": [], "B_A": [], "S_P": [], "S_A": [], "id_A": [], "id_T": []} for anchor in anchors}
        for rep in range(reps):
            a, za, t, zt = A[rep], ZA[rep], T[rep], ZT[rep]
            check(sum(a) == n and all(0 <= a[i] <= POP[i] for i in range(4)), "hypergeometric count support")
            check(t == [POP[i] - a[i] for i in range(4)] and sum(t) == M - n, "exact complementary role")
            x, xt = [a[i] + za[i] for i in range(4)], [t[i] + zt[i] for i in range(4)]
            score_A = [sum(c[i] * x[i] for i in range(4)) for c in C]
            score_T = [sum(c[i] * xt[i] for i in range(4)) for c in C]
            id_A, id_T = min(range(len(C)), key=lambda j: (score_A[j], j)), min(range(len(C)), key=lambda j: (score_T[j], j))
            check(id_A == int(data[prefix + "assessment_erm_ids"][rep]) and id_T == int(data[prefix + "training_erm_ids"][rep]), "independent exact fits and catalog ties")
            low = clip_integer(min(SCALE * score_A[j] - W * sums[j] for j in range(len(C))), den)
            def bound(mid):
                values = [SCALE * sum(d[i] * x[i] for i in range(4)) + W * norm for d, norm in differences[mid]]
                witness = max(range(len(C)), key=lambda j: (values[j], -j))
                return clip_integer(values[witness], den), witness
            def separate(mid):
                high = clip_integer(SCALE * score_A[mid] + W * sums[mid], den)
                return clip_integer(high - low, den)
            BA, wa = bound(id_A)
            SA = separate(id_A)
            check(BA == int(data[prefix + "erm_paired_B_numerator"][rep]) and wa == int(data[prefix + "erm_paired_witness"][rep]), "independent assessment-anchor bound and witness")
            check(SA == int(data[prefix + "erm_separate_B_numerator"][rep]), "assessment separate bound")
            noise_event = max(map(abs, za)) <= 15
            training_noise_event = max(map(abs, zt)) <= 15
            sampling_event = max(abs(a[i] * M - POP[i] * n) for i in range(4)) * SCALE <= snum * n * M
            joint = noise_event and sampling_event
            envelope = max(abs(x[i] * M - POP[i] * n) for i in range(4)) * SCALE <= W * M
            check(not joint or envelope, "component events imply coordinate envelope")
            check(bool(data[prefix + "joint_event"][rep]) == joint and bool(data[prefix + "envelope_event"][rep]) == envelope, "saved confidence events")
            scaled_bridge, scaled_gamma = den // 400, den // 200
            check(den % 400 == 0 and den % 200 == 0 and den % RD == 0, "exact comparison denominators")
            scale_risk = den // RD
            cont_num, gamma_num = int(CONT * RD), int(GAMMA * RD)
            for anchor_name, public_id in anchors.items():
                BP, wp = bound(public_id)
                SP = separate(public_id)
                check(BP == int(data[prefix + anchor_name + "_public_B_numerator"][rep]) and wp == int(data[prefix + anchor_name + "_public_B_witness"][rep]), "public bound and witness")
                check(SP == int(data[prefix + anchor_name + "_public_separate_B_numerator"][rep]), "public separate endpoint comparator")
                choose_public = BP <= BA
                chosen = public_id if choose_public else id_A
                stop_P, stop_A, stop_two = BP + scaled_bridge < scaled_gamma, BA + scaled_bridge < scaled_gamma, min(BP, BA) + scaled_bridge < scaled_gamma
                returned_P, returned_two = public_id if stop_P else id_T, chosen if stop_two else id_T
                check(not (stop_P and not stop_two), "pathwise revised run set contained in old run set")
                check(int(data[prefix + anchor_name + "_two_selected_ids"][rep]) == chosen, "selected anchor and public tie")
                check(bool(data[prefix + anchor_name + "_public_gate_stop"][rep]) == stop_P and bool(data[prefix + anchor_name + "_two_gate_stop"][rep]) == stop_two, "strict stop threshold and decoder allowance")
                if envelope:
                    check((true_num[id_A] - cont_num) * scale_risk <= BA + scaled_bridge, "ERM continuous headroom on coordinate event")
                    check((true_num[public_id] - cont_num) * scale_risk <= BP + scaled_bridge, "public continuous headroom on coordinate event")
                    check((true_num[chosen] - cont_num) * scale_risk <= min(BP, BA) + scaled_bridge, "selected anchor continuous headroom on coordinate event")
                    check(true_num[returned_two] <= true_num[returned_P] + gamma_num and true_num[returned_two] <= true_num[id_T] + gamma_num, "event risk/resource theorem")
                    if stop_two:
                        check(true_num[chosen] - cont_num < gamma_num, "stop is relative to selected anchor")
                        check(true_num[returned_two] < true_num[returned_P] + gamma_num and true_num[returned_two] < true_num[id_T] + gamma_num, "strict stop-branch risk comparisons")
                    if anchor_name == "weak_constant":
                        check(not stop_P, "weak public anchor cannot validly exclude its real gain")
                elif stop_two:
                    pass  # Record frequencies below; do not claim conditional validity off E.
                policy = {
                    "public_only_unassessed": (public_id, 0, 0, 0, 0, "not_assessed"),
                    "assessment_erm": (id_A, 0, n, int(stop_A), 2, "assessment_erm"),
                    "public_anchor_gate": (returned_P, int(not stop_P), n if stop_P else M, int(stop_P), 1 + int(not stop_P), "public_anchor"),
                    "two_anchor_gate": (returned_two, int(not stop_two), n if stop_two else M, int(stop_two), 3 + int(not stop_two), "selected_anchor"),
                    "unconditional_two_role": (id_T, 1, M, 0, 1, "not_computed_for_training_output")}
                for name, (mid, train, cost, cert, passes, subject) in policy.items():
                    row = groups[n, anchor_name, name][rep]
                    facts = {"returned_model_id": mid, "true_risk_numerator": true_num[mid], "true_risk_denominator": RD,
                        "reserved_training_run": train, "policy_role_records": cost, "joint_event": int(joint),
                        "certified_no_requested_gain": cert, "assessment_erm_model_id": id_A,
                        "potential_training_model_id": id_T, "public_paired_B_numerator": BP,
                        "erm_paired_B_numerator": BA, "certificate_denominator": den}
                    for key, value in facts.items():
                        check(int(row[key]) == value, "individual policy outcome " + key)
                    check(row["certificate_subject"] == subject, "certificate subject is explicit")
                    expected[anchor_name][name].append((true_num[mid], train, cost, cert, passes))
                col = collect[anchor_name]
                for key, value in {"noise": noise_event, "training_noise": training_noise_event, "sampling": sampling_event,
                    "joint": joint, "envelope": envelope, "cover_A": (true_num[id_A] - cont_num) * scale_risk <= BA + scaled_bridge,
                    "cover_P": (true_num[public_id] - cont_num) * scale_risk <= BP + scaled_bridge,
                    "cover_two": (true_num[chosen] - cont_num) * scale_risk <= min(BP, BA) + scaled_bridge,
                    "choose_public": choose_public, "public_stop": stop_P, "two_stop": stop_two,
                    "B_P": BP, "B_A": BA, "S_P": SP, "S_A": SA, "id_A": id_A, "id_T": id_T}.items():
                    col[key].append(int(value))
            kernel_evaluations += len(C) * 5  # two minima and three distinct paired maxima
        for anchor_name, public_id in anchors.items():
            col = collect[anchor_name]
            for name, values in expected[anchor_name].items():
                row = summary[n, anchor_name, name]
                risk_mean, risk_se = statistics([v[0] for v in values], RD)
                cost_mean, cost_se = statistics([v[2] for v in values])
                approximately(row["mean_true_risk"], risk_mean, "risk mean")
                approximately(row["risk_mc_se"], risk_se, "risk MC SE")
                approximately(row["mean_policy_role_records"], cost_mean, "policy-implied record mean", tolerance=2e-8)
                approximately(row["role_records_mc_se"], cost_se, "record MC SE", tolerance=2e-8)
                approximately(row["reserved_training_rate"], F(sum(v[1] for v in values), reps), "training rate")
                approximately(row["certified_no_requested_gain_rate"], F(sum(v[3] for v in values), reps), "certificate rate")
                approximately(row["mean_logical_optimization_passes"], F(sum(v[4] for v in values), reps), "policy-implied logical passes")
                fixed_passes = {"public_only_unassessed": (0, 0), "assessment_erm": (1, 1), "public_anchor_gate": (0, 1), "two_anchor_gate": (1, 2), "unconditional_two_role": (0, 0)}[name]
                check(int(row["assessment_erm_passes"]) == fixed_passes[0] and int(row["paired_certificate_passes"]) == fixed_passes[1], "fitting and optional certificate computation costs")
                approximately(row["mean_training_erm_passes"], F(sum(v[1] for v in values), reps), "training pass cost")
                check(row["declared_central_budget"] == ("0" if name == "public_only_unassessed" else "2log(3/2)"), "declared complete budget does not shrink after stopping")
                if name == "two_anchor_gate":
                    approximately(row["two_anchor_selects_public_rate"], F(sum(col["choose_public"]), reps), "selected-public rate")
                    approximately(row["two_anchor_stops_with_public_rate"], F(sum(a * b for a, b in zip(col["two_stop"], col["choose_public"])), reps), "stop-with-public rate")
            for left, right in protocol["paired_contrasts"]:
                lhs, rhs = expected[anchor_name][left], expected[anchor_name][right]
                risk_mean, risk_se = statistics([a[0] - b[0] for a, b in zip(lhs, rhs)], RD)
                cost_mean, cost_se = statistics([a[2] - b[2] for a, b in zip(lhs, rhs)])
                row = contrasts[n, anchor_name, left, right]
                approximately(row["mean_paired_risk_difference"], risk_mean, "paired risk mean")
                approximately(row["paired_risk_se"], risk_se, "paired risk SE uses within-replicate contrasts")
                approximately(row["mean_paired_role_record_difference"], cost_mean, "paired record mean", tolerance=2e-8)
                approximately(row["paired_role_record_se"], cost_se, "paired record SE", tolerance=2e-8)
            cover = coverage[n, anchor_name]
            mapping = {"assessment_noise_event_rate": "noise", "training_noise_event_rate_diagnostic_only": "training_noise",
                "sampling_event_rate": "sampling", "joint_component_event_rate": "joint", "combined_coordinate_envelope_rate": "envelope",
                "erm_continuous_headroom_coverage_rate": "cover_A", "public_continuous_headroom_coverage_rate": "cover_P", "selected_anchor_continuous_headroom_coverage_rate": "cover_two"}
            for field, key in mapping.items():
                approximately(cover[field], F(sum(col[key]), reps), "coverage diagnostic " + field)
            for method, bp, ba in (("paired", col["B_P"], col["B_A"]), ("separate_clipped_endpoints", col["S_P"], col["S_A"])):
                for rule in ("public_anchor", "assessment_erm", "two_anchor_min"):
                    stops, risks, costs, bounds = [], [], [], []
                    for rep in range(reps):
                        if rule == "public_anchor":
                            b, mid = bp[rep], public_id
                        elif rule == "assessment_erm":
                            b, mid = ba[rep], col["id_A"][rep]
                        else:
                            b = min(bp[rep], ba[rep])
                            mid = public_id if bp[rep] <= ba[rep] else col["id_A"][rep]
                        stop = b + den // 400 < den // 200
                        stops.append(int(stop)); bounds.append(b)
                        risks.append(true_num[mid if stop else col["id_T"][rep]])
                        costs.append(n if stop else M)
                    row = ablations[n, anchor_name, method, rule]
                    mean, se = statistics(stops)
                    approximately(row["stop_rate"], mean, "ablation stop rate")
                    approximately(row["stop_rate_mc_se"], se, "ablation stop SE")
                    mean, se = statistics(risks, RD)
                    approximately(row["mean_true_risk_if_training_on_nonstop"], mean, "ablation conditional-training risk")
                    approximately(row["risk_mc_se"], se, "ablation risk SE")
                    approximately(row["mean_policy_role_records"], F(sum(costs), reps), "ablation policy-implied costs", tolerance=2e-8)
                    approximately(row["mean_finite_certificate_B"], F(sum(bounds), reps * den), "ablation mean bound")
            for key, value in invariants[n, anchor_name].items():
                if key.endswith("violations") or key.endswith("at_least_gamma"):
                    check(value == 0, "producer invariant agrees with independent checks")
            actual_checks.append({"assessment_n": n, "anchor": anchor_name, "replicates": reps,
                "coordinate_envelope_replicates": sum(col["envelope"]), "component_joint_replicates": sum(col["joint"]),
                "public_gate_stops": sum(col["public_stop"]), "two_anchor_stops": sum(col["two_stop"]),
                "two_anchor_public_selections": sum(col["choose_public"]),
                "risk_tradeoff_violations_on_coordinate_event": 0, "pathwise_run_inclusion_violations": 0})
        print(f"Independently verified retained n={n}, all {reps} replicates and both anchor contexts", flush=True)
    run = read(SYN / "results/run_record.json")
    check(run["status"] == "completed" and run["replicates"] == 6000 and run["policy_outcomes"] == 60000, "single completed run")
    check(run["code_sha256"] == lock["code_sha256"] and run["protocol_sha256"] == lock["protocol_sha256"], "execution binds pre-outcome lock")
    check(lock["executor_wall_clock_utc"] <= run["started_executor_utc"] <= run["completed_executor_utc"], "local chronology")
    artifacts = [SYN / "protocol.json", SYN / "protocol_lock.json", SYN / "models.json", SYN / "analytic_preflight.json", SYN / "public_synthetic_comparison.py"] + sorted((SYN / "results").glob("*"))
    return {"status": "passed", "assertions": ASSERTIONS, "replicates_checked": 6000, "principal_policy_rows_checked": 60000,
        "model_descriptions_checked": 418, "direct_fraction_loss_coefficients_checked": 1672,
        "enumerated_candidate_objectives": kernel_evaluations,
        "aggregate_summary_rows_checked": 60, "paired_contrast_rows_checked": 60, "ablation_rows_checked": 72,
        "coverage_rows_checked": 12, "producer_imported": False, "new_random_draws": 0,
        "raw_external_or_protected_records_read": 0, "sampling_review": sampling_review,
        "exact_continuous_optimum": "2419/10000", "exact_grid_optimum": "121/500",
        "theorem_toy_checks": toys, "rows": actual_checks,
        "interpretation": "Exact scientific arithmetic and policy mapping checked for retained public simulations. Record costs are policy-implied; the simulator generated potential training draws for all replicates. Coverage frequencies are diagnostics, not a proof of coverage or physical RNG independence.",
        "audited_file_sha256": {str(path.relative_to(SYN)): sha(path) for path in artifacts if path.is_file()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = audit()
    content = json.dumps(result, indent=2, sort_keys=True) + "\n"
    destination = ROOT / "synthetic_independent_audit.json"
    if args.record:
        with destination.open("x") as stream:
            stream.write(content)
    elif destination.exists():
        check(destination.read_text() == content, "exact audit replay")
    print(json.dumps({key: value for key, value in result.items() if key not in ("rows", "audited_file_sha256")}, indent=2, sort_keys=True))
