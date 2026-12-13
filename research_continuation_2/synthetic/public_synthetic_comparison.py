#!/usr/bin/env python3
"""Public finite-pool comparison. No external data or protected-record access.

--prepare freezes the protocol, model catalog and this code before random outcomes.
--run refuses to overwrite an earlier attempt. All selection/stop comparisons are
integer/rational; floating point is used only for Monte Carlo summaries.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import platform
import sys
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent
M = 100_000
POP = np.array([32_500, 17_500, 17_500, 32_500], dtype=np.int64)
NS = (50, 200, 1000, 5000, 20_000, 50_000)
REPS = 1000
SEED = 2026121306
D = 1_000_000
CD = 500
RD = CD * M
GAMMA = Fraction(1, 200)
BRIDGE = Fraction(1, 400)
CONT = Fraction(2419, 10_000)
BET = Fraction(2, 3)
DELTA_Z = Fraction(1, 100)
DELTA_S = Fraction(1, 25)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def save_csv(path, rows):
    if not rows:
        return
    with Path(path).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def frac_record(x):
    x = Fraction(x)
    return {"numerator": x.numerator, "denominator": x.denominator,
            "decimal": float(x)}


def mean_se(values):
    a = np.asarray(values, dtype=np.float64)
    if np.all(a == a[0]):
        return float(a[0]), 0.0
    return float(a.mean()), float(a.std(ddof=1) / math.sqrt(len(a)))


def catalog():
    books = [(a,) for a in range(11)]
    books += list(itertools.combinations_with_replacement(range(11), 2))
    models = []
    for book in books:
        k = len(book)
        for leaves in (1, 2):
            for assignments in itertools.product(range(k), repeat=leaves):
                routed = (assignments * 2) if leaves == 1 else assignments
                coeff = []
                for a in routed:
                    if k == 1:
                        c0, c1 = 5 * book[a] ** 2, 5 * (10-book[a]) ** 2
                    else:
                        other = 1-a
                        c0 = 4 * book[a] ** 2 + book[other] ** 2
                        c1 = 4 * (10-book[a]) ** 2 + (10-book[other]) ** 2
                    coeff.extend((c0, c1))
                models.append({"model_id": len(models), "codebook_tenths": list(book),
                               "retained_cells": leaves, "assignments": list(assignments),
                               "loss_coefficient_numerators": coeff,
                               "loss_coefficient_denominator": CD})
    return books, models, np.asarray([m["loss_coefficient_numerators"] for m in models],
                                    dtype=np.int64)


def find_anchor(models, book, assignments):
    return next(m["model_id"] for m in models
                if m["codebook_tenths"] == list(book)
                and m["assignments"] == list(assignments))


def analytic_checks(models, coeff):
    true_num = coeff @ POP
    assert len(models) == 418 and coeff.shape == (418, 4)
    assert coeff.min() >= 0 and coeff.max() <= CD
    assert np.all(coeff[:, 0] + coeff[:, 1] <= CD)
    assert np.all(coeff[:, 2] + coeff[:, 3] <= CD)
    assert Fraction(int(true_num.min()), RD) == Fraction(121, 500)
    weak = find_anchor(models, (5,), (0,))
    good = find_anchor(models, (4, 6), (0, 1))
    assert Fraction(int(true_num[weak]), RD) == Fraction(1, 4)
    assert Fraction(int(true_num[good]), RD) == Fraction(121, 500)
    # Independent direct integration over H, Y and every randomized output.
    for model in models:
        book = [Fraction(x, 10) for x in model["codebook_tenths"]]
        assignment = model["assignments"]
        routed = assignment * 2 if model["retained_cells"] == 1 else assignment
        risk = Fraction(0)
        for h in range(2):
            for y in range(2):
                for z, g in enumerate(book):
                    prob = Fraction(4 if z == routed[h] else 1, len(book)+3)
                    risk += Fraction(int(POP[2*h+y]), M) * prob * (y-g)**2
        assert risk == Fraction(int(true_num[model["model_id"]]), RD)
    lo, hi = Fraction(41,100), Fraction(59,100)
    continuous = Fraction(1,2) - (lo*lo + hi*hi)/2
    assert continuous == CONT
    return true_num, {"weak_constant": weak, "good_rr": good}


def ceil_sqrt_fraction(x):
    k = math.isqrt(x.numerator // x.denominator)
    return k if k*k*x.denominator == x.numerator else k+1


def certified_radii():
    # log(2p/delta_s) = log(200) < 53/10, verified without floating logs.
    log_upper = Fraction(53, 10)
    term = total = Fraction(1)
    degree = 0
    while total <= 200:
        degree += 1
        term *= log_upper / degree
        total += term
        assert degree <= 100
    t = 0
    tail = lambda radius: 4 * 2 * BET**(radius+1)/(1+BET)
    while tail(t) > DELTA_Z:
        t += 1
    assert t == 15 and tail(t-1) > DELTA_Z
    rows = []
    for n in NS:
        radicand = Fraction(M-n+1, M) * log_upper / (2*n)
        snum = ceil_sqrt_fraction(radicand * D*D)
        s = Fraction(snum, D)
        assert s*s >= radicand
        rows.append({"assessment_n": n, "training_n": M-n,
                     "sampling_radius_numerator": snum, "sampling_radius_denominator": D,
                     "sampling_radius": float(s), "noise_radius": t,
                     "omega_numerator": t*D+n*snum, "omega_denominator": D,
                     "certificate_denominator": CD*n*D})
    return rows, {"log_200_upper": frac_record(log_upper),
                  "positive_exponential_taylor_degree": degree,
                  "positive_exponential_taylor_sum": frac_record(total),
                  "noise_union_tail_at_t": frac_record(tail(t)),
                  "noise_union_tail_at_t_minus_one": frac_record(tail(t-1)),
                  "radius_rows": rows}


def prepare():
    if (BASE/"protocol_lock.json").exists():
        raise RuntimeError("Protocol already frozen; do not overwrite it.")
    books, models, coeff = catalog()
    true_num, anchors = analytic_checks(models, coeff)
    radii, verification = certified_radii()
    protocol = {
        "name": "Public finite-pool comparison of paired training gates",
        "version": "1.0", "client_record_date": "2026-12-13",
        "authorization": "Root approved the pre-outcome protocol plan for execution.",
        "purpose": "Compare useful fitting, reuse of assessment ERM, and paired certification under matched simulated releases.",
        "public_synthetic_only": True,
        "population_size": M, "coordinate_order": ["H0Y0","H0Y1","H1Y0","H1Y1"],
        "population_counts": POP.tolist(), "assessment_sizes": list(NS), "replicates_per_size": REPS,
        "master_seed": SEED,
        "seed_rule": "SeedSequence([master_seed, assessment_n, replicate_0_based, stream]); PCG64",
        "streams": {"0": "multivariate hypergeometric assessment counts",
                    "1": "assessment geometric noise", "2": "reserved-training geometric noise"},
        "count_sampler": "NumPy Generator.multivariate_hypergeometric, method=marginals",
        "noise_sampler": "difference of independent geometric failure counts; success is a uniform integer in {0,1,2} equal to zero",
        "simulation_scope": "Seeded public pseudorandom simulation of mathematical mechanisms; not a private deployment or empirical privacy proof.",
        "tree": "Two fixed finest cells H0 and H1; root or two-leaf pruning; cap two.",
        "codebook_grid_q": 10, "codebook_lengths": [1,2], "sorted_codebooks": len(books),
        "model_descriptions": len(models), "query_privacy": "epsilon=log(4)",
        "replacement_sensitivity": 2, "geometric_beta": frac_record(BET),
        "per_role_central_privacy": "alpha=2 log(3/2)<1; disjoint roles compose by maximum",
        "noise_failure": frac_record(DELTA_Z), "sampling_failure": frac_record(DELTA_S),
        "gamma": frac_record(GAMMA), "continuous_grid_allowance": frac_record(BRIDGE),
        "continuous_optimum": frac_record(CONT), "grid_optimum": frac_record(Fraction(int(true_num.min()),RD)),
        "anchors": {name: {"model_id": mid, "true_risk": frac_record(Fraction(int(true_num[mid]),RD)),
                            "true_continuous_headroom": frac_record(Fraction(int(true_num[mid]),RD)-CONT)}
                    for name,mid in anchors.items()},
        "analytic_design_reason": "Weak-anchor headroom .0081 exceeds gamma .005; good-anchor headroom .0001 is below gamma. This was chosen before simulated outcomes.",
        "model_tie_order": "codebook length then lexicographic values; root before two leaves; lexicographic assignments",
        "anchor_tie_rule": "prefer public anchor when paired certificate bounds tie",
        "gate_rule": "stop iff clipped paired finite-family B plus 1/400 is strictly below 1/200",
        "policies": ["public_only_unassessed","assessment_erm","public_anchor_gate","two_anchor_gate","unconditional_two_role"],
        "assessment_erm_certificate": "B(assessment ERM) is computed and reported; same predictions and n records. Fitting alone one pass; fitting with this certificate two passes. No extra privacy allocation.",
        "counterfactual_training": "Always generate the common complement histogram and its independent noise in this PUBLIC simulation, including stop replicates.",
        "cost_scope": "Policy-implied role-record counts, not observed simulator acquisition savings. Public-only=0; assessment ERM=n; gates=n+(M-n)*run; unconditional TWO-ROLE pipeline=M.",
        "excluded_cost_comparison": "A reserved-only learner without assessment uses M-n records and is a different protocol; no claim of improvement over every unconditional learner.",
        "separate_ablation": "Clip individual upper/lower risk endpoints to [0,1], subtract, clip difference; compare public, ERM and min-of-two certificates with paired versions.",
        "reporting": "All n and both public-anchor contexts; risk means/Monte Carlo SE, paired differences/SE, stop and anchor rates, role counts, logical optimization passes, coverage diagnostics, event-conditioned regret and pathwise run-set checks.",
        "paired_contrasts": [["two_anchor_gate","public_anchor_gate"],["two_anchor_gate","assessment_erm"],
                             ["two_anchor_gate","unconditional_two_role"],["assessment_erm","public_only_unassessed"],
                             ["unconditional_two_role","public_only_unassessed"]],
        "radii": radii,
        "no_outcome_adaptation": "No law, threshold, seed, replicate-count or n changes after first outcomes; all outcomes retained. No repeated run for preferred outcomes."
    }
    save_json(BASE/"protocol.json", protocol)
    save_json(BASE/"models.json", models)
    save_json(BASE/"analytic_preflight.json", {
        "direct_integrated_risk_checks": len(models), "codebook_count": len(books),
        "description_count": len(models), "radii_verification": verification,
        "continuous_optimum_derivation": "Balanced H and epsilon=log4 imply P(H1|Z) in [1/5,4/5]. Thus E[Y|Z] in [.41,.59], mean .5. Its second moment is at most (.41^2+.59^2)/2. Binary Y gives risk at least .5-that second moment=.2419, attained by binary randomized response with conditional-mean decoder (.41,.59).",
        "grid_optimum": frac_record(Fraction(int(true_num.min()),RD))})
    save_json(BASE/"protocol_lock.json", {
        "executor_wall_clock_utc": stamp(), "protocol_sha256": sha(BASE/"protocol.json"),
        "code_sha256": sha(__file__), "models_sha256": sha(BASE/"models.json"),
        "analytic_preflight_sha256": sha(BASE/"analytic_preflight.json"),
        "random_outcomes_generated": False,
        "rule": "Run checks these hashes before any simulation; existing attempt files block a second run."})
    print("Protocol, code and model catalog frozen. No random outcomes generated.")


def rng_for(n, rep, stream):
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence([SEED,n,rep,stream])))


def failure_counts(rng, size):
    out = np.zeros(size,dtype=np.int64)
    active = np.arange(size)
    while len(active):
        failed = rng.integers(0,3,size=len(active),dtype=np.int64) != 0
        active = active[failed]
        out[active] += 1
    return out


def noise(rng):
    return failure_counts(rng,4)-failure_counts(rng,4)


def paired_bound(ids, scores, distances, W, den):
    ids = np.asarray(ids,dtype=np.int64)
    values = D*(scores[np.arange(len(ids)),ids,None]-scores) + W*distances[ids]
    witnesses = np.argmax(values,axis=1)
    raw = values[np.arange(len(ids)),witnesses]
    return np.clip(raw,0,den), witnesses


def separate_bound(ids, scores, sums, W, den):
    lo = np.clip(np.min(D*scores-W*sums[None,:],axis=1),0,den)
    hi = np.clip(D*scores[np.arange(len(ids)),ids]+W*sums[ids],0,den)
    return np.clip(hi-lo,0,den)


def run():
    lock = json.loads((BASE/"protocol_lock.json").read_text())
    for name,key in [("protocol.json","protocol_sha256"),("models.json","models_sha256"),
                     ("analytic_preflight.json","analytic_preflight_sha256"),
                     (Path(__file__).name,"code_sha256")]:
        assert sha(BASE/name)==lock[key], "Frozen input hash changed: "+name
    out = BASE/"results"
    out.mkdir(exist_ok=True)
    receipt = out/"run_record.json"
    if receipt.exists():
        raise RuntimeError("An execution record already exists; no overwrite or second run.")
    record = {"status":"started","started_executor_utc":stamp(),"protocol_sha256":lock["protocol_sha256"],
              "code_sha256":lock["code_sha256"],"completed_n":[],"no_prior_random_outcomes":True}
    save_json(receipt,record)
    protocol=json.loads((BASE/"protocol.json").read_text())
    _,models,C=catalog()
    true_num,anchors=analytic_checks(models,C)
    distances=np.abs(C[:,None,:]-C[None,:,:]).sum(axis=2)
    sums=C.sum(axis=1)
    const_num=int(CONT*RD)
    gamma_num=int(GAMMA*RD)
    summary=[]; paired=[]; coverage=[]; ablations=[]; outcomes=[]; checks=[]
    arrays={"population_counts":POP,"model_coefficients":C,"true_risk_numerators":true_num}
    for radius in protocol["radii"]:
        n=int(radius["assessment_n"]); W=int(radius["omega_numerator"])
        den=int(radius["certificate_denominator"]); snum=int(radius["sampling_radius_numerator"])
        t=int(radius["noise_radius"])
        A=np.empty((REPS,4),dtype=np.int64)
        ZA=np.empty_like(A); ZT=np.empty_like(A)
        for rep in range(REPS):
            A[rep]=rng_for(n,rep,0).multivariate_hypergeometric(POP,n,method="marginals")
            ZA[rep]=noise(rng_for(n,rep,1)); ZT[rep]=noise(rng_for(n,rep,2))
        T=POP[None,:]-A
        assert np.all(A.sum(axis=1)==n) and np.all(T.sum(axis=1)==M-n) and np.all(T>=0)
        scores=(A+ZA)@C.T
        scores_T=(T+ZT)@C.T
        id_A=np.argmin(scores,axis=1); id_T=np.argmin(scores_T,axis=1)
        B_A,wit_A=paired_bound(id_A,scores,distances,W,den)
        S_A=separate_bound(id_A,scores,sums,W,den)
        noise_event=np.max(np.abs(ZA),axis=1)<=t
        training_noise_event=np.max(np.abs(ZT),axis=1)<=t
        sample_event=np.max(np.abs(A*M-POP[None,:]*n),axis=1)*D<=snum*n*M
        joint_event=noise_event&sample_event
        envelope_event=np.max(np.abs((A+ZA)*M-POP[None,:]*n),axis=1)*D<=W*M
        bridge_scaled=den//400; gamma_scaled=den//200
        assert den%RD==0 and den%400==0
        risk_scale=den//RD
        common_cover={"assessment_n":n,"replicates":REPS,
            "assessment_noise_event_rate":float(noise_event.mean()),
            "training_noise_event_rate_diagnostic_only":float(training_noise_event.mean()),
            "sampling_event_rate":float(sample_event.mean()),"joint_component_event_rate":float(joint_event.mean()),
            "combined_coordinate_envelope_rate":float(envelope_event.mean()),
            "erm_continuous_headroom_coverage_rate":float(((B_A+bridge_scaled)>=(true_num[id_A]-const_num)*risk_scale).mean())}
        prefix=f"n{n}_"
        arrays.update({prefix+"assessment_counts":A,prefix+"assessment_noise":ZA,
            prefix+"training_counts":T,prefix+"training_noise":ZT,
            prefix+"assessment_erm_ids":id_A,prefix+"training_erm_ids":id_T,
            prefix+"erm_paired_B_numerator":B_A,prefix+"erm_paired_witness":wit_A,
            prefix+"erm_separate_B_numerator":S_A,prefix+"joint_event":joint_event,
            prefix+"envelope_event":envelope_event})
        for anchor_name,anchor_id in anchors.items():
            public_ids=np.full(REPS,anchor_id,dtype=np.int64)
            B_P,wit_P=paired_bound(public_ids,scores,distances,W,den)
            S_P=separate_bound(public_ids,scores,sums,W,den)
            choose_public=B_P<=B_A
            chosen=np.where(choose_public,anchor_id,id_A)
            B_two=np.minimum(B_P,B_A)
            stop_P=B_P+bridge_scaled<gamma_scaled
            stop_A=B_A+bridge_scaled<gamma_scaled
            stop_two=B_two+bridge_scaled<gamma_scaled
            ids_P=np.where(stop_P,anchor_id,id_T)
            ids_two=np.where(stop_two,chosen,id_T)
            policy={
              "public_only_unassessed":(public_ids,np.zeros(REPS,dtype=bool),np.zeros(REPS,dtype=np.int64),0,0,0),
              "assessment_erm":(id_A,np.zeros(REPS,dtype=bool),np.full(REPS,n),1,1,0),
              "public_anchor_gate":(ids_P,~stop_P,np.where(stop_P,n,M),0,1,None),
              "two_anchor_gate":(ids_two,~stop_two,np.where(stop_two,n,M),1,2,None),
              "unconditional_two_role":(id_T,np.ones(REPS,dtype=bool),np.full(REPS,M),0,0,1)}
            arrays.update({prefix+anchor_name+"_public_B_numerator":B_P,
                prefix+anchor_name+"_public_B_witness":wit_P,prefix+anchor_name+"_public_separate_B_numerator":S_P,
                prefix+anchor_name+"_two_selected_ids":chosen,
                prefix+anchor_name+"_public_gate_stop":stop_P,prefix+anchor_name+"_two_gate_stop":stop_two})
            checks.append({"assessment_n":n,"anchor":anchor_name,
                "pathwise_run_set_violations":int(((~stop_two)&stop_P).sum()),
                "on_joint_event_risk_vs_original_plus_gamma_violations":int((joint_event&(true_num[ids_two]>true_num[ids_P]+gamma_num)).sum()),
                "on_joint_event_risk_vs_unconditional_plus_gamma_violations":int((joint_event&(true_num[ids_two]>true_num[id_T]+gamma_num)).sum()),
                "on_joint_event_selected_anchor_headroom_bound_violations":int((joint_event&((B_two+bridge_scaled)<(true_num[chosen]-const_num)*risk_scale)).sum()),
                "on_joint_event_stop_with_true_gain_at_least_gamma":int((joint_event&stop_two&((true_num[chosen]-const_num)>=gamma_num)).sum())})
            cover=dict(common_cover,anchor=anchor_name,
                public_continuous_headroom_coverage_rate=float(((B_P+bridge_scaled)>=(true_num[anchor_id]-const_num)*risk_scale).mean()),
                selected_anchor_continuous_headroom_coverage_rate=float(((B_two+bridge_scaled)>=(true_num[chosen]-const_num)*risk_scale).mean()))
            coverage.append(cover)
            for name,(ids,training_run,cost,erm_passes,B_passes,train_passes) in policy.items():
                risks=true_num[ids]/RD
                avg,se=mean_se(risks); avg_cost,cost_se=mean_se(cost)
                training_passes=training_run.astype(np.int64) if train_passes is None else np.full(REPS,train_passes)
                logical_passes=erm_passes+B_passes+training_passes
                if name=="public_only_unassessed":
                    certified=np.zeros(REPS,dtype=bool)
                elif name=="assessment_erm": certified=stop_A
                elif name=="public_anchor_gate": certified=stop_P
                elif name=="two_anchor_gate": certified=stop_two
                else: certified=np.zeros(REPS,dtype=bool)
                summary.append({"assessment_n":n,"anchor":anchor_name,"policy":name,"replicates":REPS,
                    "mean_true_risk":avg,"risk_mc_se":se,"reserved_training_rate":float(training_run.mean()),
                    "certified_no_requested_gain_rate":float(certified.mean()),
                    "mean_policy_role_records":avg_cost,"role_records_mc_se":cost_se,
                    "mean_logical_optimization_passes":float(logical_passes.mean()),
                    "assessment_erm_passes":erm_passes,"paired_certificate_passes":B_passes,
                    "mean_training_erm_passes":float(training_passes.mean()),
                    "declared_central_budget":0 if name=="public_only_unassessed" else "2log(3/2)",
                    "two_anchor_selects_public_rate":float(choose_public.mean()) if name=="two_anchor_gate" else "",
                    "two_anchor_stops_with_public_rate":float((stop_two&choose_public).mean()) if name=="two_anchor_gate" else ""})
                for rep in range(REPS):
                    outcomes.append({"assessment_n":n,"replicate":rep,"anchor":anchor_name,"policy":name,
                        "returned_model_id":int(ids[rep]),"true_risk_numerator":int(true_num[ids[rep]]),
                        "true_risk_denominator":RD,"reserved_training_run":int(training_run[rep]),
                        "policy_role_records":int(cost[rep]),"joint_event":int(joint_event[rep]),
                        "certified_no_requested_gain":int(certified[rep]),
                        "certificate_subject": {"public_only_unassessed":"not_assessed", "assessment_erm":"assessment_erm",
                            "public_anchor_gate":"public_anchor", "two_anchor_gate":"selected_anchor",
                            "unconditional_two_role":"not_computed_for_training_output"}[name],
                        "assessment_erm_model_id":int(id_A[rep]),"potential_training_model_id":int(id_T[rep]),
                        "public_paired_B_numerator":int(B_P[rep]),"erm_paired_B_numerator":int(B_A[rep]),
                        "certificate_denominator":den})
            for left,right in protocol["paired_contrasts"]:
                l,r=policy[left],policy[right]
                dr=(true_num[l[0]]-true_num[r[0]])/RD
                dc=l[2]-r[2]
                mr,sr=mean_se(dr); mc,sc=mean_se(dc)
                paired.append({"assessment_n":n,"anchor":anchor_name,"left_policy":left,"right_policy":right,
                    "mean_paired_risk_difference":mr,"paired_risk_se":sr,
                    "mean_paired_role_record_difference":mc,"paired_role_record_se":sc})
            for method,bp,ba in [("paired",B_P,B_A),("separate_clipped_endpoints",S_P,S_A)]:
                for rule,anchor_ids,b in [("public_anchor",public_ids,bp),("assessment_erm",id_A,ba),
                    ("two_anchor_min",np.where(bp<=ba,anchor_id,id_A),np.minimum(bp,ba))]:
                    stop=b+bridge_scaled<gamma_scaled
                    returned=np.where(stop,anchor_ids,id_T)
                    avg,se=mean_se(true_num[returned]/RD)
                    rate,rate_se=mean_se(stop.astype(np.int64))
                    ablations.append({"assessment_n":n,"anchor":anchor_name,"method":method,"anchor_rule":rule,
                        "stop_rate":rate,"stop_rate_mc_se":rate_se,"mean_policy_role_records":float(np.where(stop,n,M).mean()),
                        "mean_true_risk_if_training_on_nonstop":avg,"risk_mc_se":se,
                        "mean_finite_certificate_B":float((b/den).mean())})
        np.savez_compressed(out/"draws_and_bounds.npz",**arrays)
        record["completed_n"].append(n)
        save_json(receipt,record)
        print(f"Completed all {REPS} predeclared paired replicates for n={n}",flush=True)
    save_csv(out/"policy_summary.csv",summary)
    save_csv(out/"paired_comparisons.csv",paired)
    save_csv(out/"coverage_diagnostics.csv",coverage)
    save_csv(out/"certificate_ablation.csv",ablations)
    save_csv(out/"policy_outcomes.csv",outcomes)
    save_json(out/"invariant_checks.json",checks)
    save_json(out/"environment.json",{"python":sys.version,"numpy":np.__version__,"platform":platform.platform(),
        "count_sampler_method":"marginals","public_seed":SEED})
    failure_total=sum(v for row in checks for k,v in row.items() if k.endswith("violations") or k.endswith("at_least_gamma"))
    record.update(status="completed" if failure_total==0 else "completed_with_failed_invariants",
        completed_executor_utc=stamp(),replicates=REPS*len(NS),anchor_contexts=len(anchors),
        policy_outcomes=len(outcomes),reported_invariant_violations=failure_total)
    save_json(receipt,record)
    write_report(summary,paired,coverage,ablations,record)
    print(json.dumps({"status":record["status"],"replicates":record["replicates"],
                      "policy_outcomes":len(outcomes),"invariant_violations":failure_total}))


def write_report(summary,paired,coverage,ablations,record):
    index={(r["assessment_n"],r["anchor"],r["policy"]):r for r in summary}
    abidx={(r["assessment_n"],r["anchor"],r["method"],r["anchor_rule"]):r for r in ablations}
    lines=["# Public synthetic comparison: complete retained results", "",
        "The fixed protocol was locked before random outcomes. This report includes every predeclared assessment size and both public-anchor conditions; no favorable-outcome rerun was performed.", "",
        "## Design and exact targets", "",
        "The public pool has 100,000 records with cell/target counts (32,500, 17,500, 17,500, 32,500). A fixed two-cell tree and 77 sorted q=10 codebooks give 418 pruning/assignment descriptions. The requested gain is 0.005 and the general continuous-decoder allowance is 0.0025. Each assessment size has 1,000 paired public pseudorandom replicates.", "",
        "For balanced H, epsilon=log4 forces P(H1|Z) into [1/5,4/5]. Hence E[Y|Z] lies in [.41,.59] and has mean .5. Its maximal second moment is (.41^2+.59^2)/2; binary-target risk is therefore at least .5 minus this quantity, namely .2419. Binary randomized response with decoder (.41,.59) attains it. Exact enumeration gives grid optimum .242. The weak public constant .5 has risk .25 and continuous-family headroom .0081; the good RR(.4,.6) anchor has risk .242 and headroom .0001. These quantities determined the design before outcomes.", "",
        "## All principal policy results", "",
        "Risks below are exact full-pool integrated prediction risks averaged over simulations, not sampled randomized query losses. Monte Carlo SE quantifies simulation variability. The public-only row is an unassessed prediction reference: it uses zero protected-role records and has no assessment-derived certificate. The direct assessment ERM has its own paired certificate B(A), with two logical passes for fitting plus certification (one for fitting alone), and always omits reserved training.", ""]
    for anchor in ("weak_constant","good_rr"):
        lines += ["### "+anchor, "", "| n | Policy | Mean risk | MC SE | Train rate | Certificate/stop rate | Mean role records | Mean logical passes |", "|---:|---|---:|---:|---:|---:|---:|---:|"]
        for n in NS:
            for policy in ("public_only_unassessed","assessment_erm","public_anchor_gate","two_anchor_gate","unconditional_two_role"):
                r=index[n,anchor,policy]
                lines.append(f"| {n} | {policy} | {r['mean_true_risk']:.8f} | {r['risk_mc_se']:.8f} | {r['reserved_training_rate']:.3f} | {r['certified_no_requested_gain_rate']:.3f} | {r['mean_policy_role_records']:.1f} | {r['mean_logical_optimization_passes']:.3f} |")
        lines.append("")
    lines += ["## Paired versus separate certificate ablation", "", "The separate construction clips each individual risk endpoint to [0,1], subtracts the class-risk lower endpoint from the anchor-risk upper endpoint, and adds the same grid allowance. These are stronger separate-endpoint baselines than leaving individual endpoints un-clipped. All ablations use the same assessment release and potential training draw.", "", "| Anchor | n | Paired public stop | Separate public stop | Paired ERM certificate | Separate ERM certificate | Paired two-anchor stop | Separate two-anchor stop |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for anchor in ("weak_constant","good_rr"):
        for n in NS:
            vals=[abidx[n,anchor,method,rule]["stop_rate"] for rule in ("public_anchor","assessment_erm","two_anchor_min") for method in ("paired","separate_clipped_endpoints")]
            lines.append(f"| {anchor} | {n} | "+" | ".join(f"{v:.3f}" for v in vals)+" |")
    lines += ["", "## Costs, privacy and interpretation", "",
        "Record counts are policy-implied role accesses, not actual records avoided by this count-space simulator. All counterfactual training counts and noise were generated for pairing, including stopped replicates. The unconditional comparator is the same two-role pipeline: it acquires the assessment release but ignores it for model selection and trains on the complement, using M role records. A different reserved-only learner would use M-n records. No dominance over every unconditional procedure is claimed.", "",
        "Each assessed policy has declared central parameter 2log(3/2)<1; disjoint roles compose by their maximum. Stopping does not reduce that global parameter. Public-only prediction has central parameter zero. The PRNG simulations are public and do not constitute private deployment or empirical proof of differential privacy. All returned channels obey the prescribed query-privacy cap in the mathematical model.", "",
        "The new gate uses an assessment ERM and two paired certificate passes, plus training ERM when it runs. The original gate uses one public-anchor certificate pass plus training ERM when it runs. The reported enumeration counts are logical passes for this finite validation; they are not timing benchmarks for the manuscript's dynamic program. Shared arithmetic could be reused, but no unmeasured implementation saving is credited.", "",
        "Assessment-only ERM always uses n records and may itself certify near-optimality. The two-anchor gate cannot claim a record-use advantage over that baseline: it uses the same n records when it stops and M when it runs. Its intended tradeoff is conditional training in less resolved regimes, while reusing an assessment-selected predictor when its bound is adequate. A smaller certificate does not imply uniformly smaller actual risk.", "",
        "## Verification and statistical scope", "",
        f"The run retained {record['replicates']} assessment/noise replicates, two anchor contexts and {record['policy_outcomes']} principal-policy outcomes. Reported pathwise/event-conditioned invariant violations: {record['reported_invariant_violations']}.", "",
        "Noise, sampling and combined-envelope frequencies are diagnostics in coverage_diagnostics.csv. The guaranteed level comes from the mathematical event construction, not these frequencies. Joint-event checks include run-set inclusion and risk_two <= risk_original+gamma and risk_two <= risk_unconditional+gamma. No pointwise risk dominance is asserted. Paired risk/record differences and their Monte Carlo SE are retained in paired_comparisons.csv; all 60,000 policy outcomes, all counts/noise, model identities and rational certificate numerators are retained.", ""]
    save_json(BASE/"RESULT_FILE_INDEX.json",{"protocol":"protocol.json","lock":"protocol_lock.json","model_catalog":"models.json",
        "full_policy_outcomes":"results/policy_outcomes.csv","counts_noise_and_bounds":"results/draws_and_bounds.npz",
        "summaries":"results/policy_summary.csv","paired_differences":"results/paired_comparisons.csv",
        "ablation":"results/certificate_ablation.csv","coverage":"results/coverage_diagnostics.csv",
        "invariants":"results/invariant_checks.json","run":"results/run_record.json"})
    (BASE/"SUMMARY.md").write_text("\n".join(lines))
    tex=[r"% Public synthetic validation; all six predeclared n values retained.",
         r"\begin{table}[t]",r"\centering\small",
         r"\caption{Public finite-pool simulation, with 1,000 paired replicates at each assessment size. The pool has $100{,}000$ records, query privacy $\log4$, and requested improvement $0.005$. Risks integrate the query channel. Record counts are policy-implied role accesses; all counterfactual training draws were generated in this public simulation. Direct assessment ERM always uses $n$ records and can report its own paired certificate.}",
         r"\label{tab:synthetic-two-anchor}",r"\begin{tabular}{@{}rrrrrr@{}}",r"\toprule",
         r"$n$ & ERM risk & Gate risk & Public-gate run & Two-anchor run & Gate records\\",r"\midrule"]
    for anchor,label in [("weak_constant","Weak public anchor: risk $0.25$"),("good_rr","Good public anchor: risk $0.242$")]:
        tex.append(r"\multicolumn{6}{l}{"+label+r"}\\")
        for n in NS:
            a=index[n,anchor,"assessment_erm"]; p=index[n,anchor,"public_anchor_gate"]; g=index[n,anchor,"two_anchor_gate"]
            tex.append(f"{n:,} & {a['mean_true_risk']:.5f} & {g['mean_true_risk']:.5f} & {p['reserved_training_rate']:.3f} & {g['reserved_training_rate']:.3f} & {g['mean_policy_role_records']:,.0f}"+r"\\")
    tex += [r"\bottomrule",r"\end{tabular}",r"\end{table}",""]
    (BASE/"synthetic_results_table.tex").write_text("\n".join(tex))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--prepare",action="store_true")
    parser.add_argument("--run",action="store_true")
    args=parser.parse_args()
    if args.prepare==args.run:
        parser.error("Choose exactly one of --prepare or --run")
    prepare() if args.prepare else run()
