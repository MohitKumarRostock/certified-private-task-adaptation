#!/usr/bin/env python3
"""Exact protected binary tree application primitives, research version 0.24.

The application contract fixes two complete depth-three public trees, binary
targets, a q=10 decoder grid, at most four decoder entries and retained leaves,
and randomized response ratio four. Public arguments permit smaller fixtures.
This module never reads a dataset or runs an application on import.

Only noisy histograms and their postprocessing are exposed. The sampler uses
secrets.randbelow under the ideal independent uniform-integer model. Its seeds,
draws, loop counts, runtime and private raw-count diagnostics are not outputs.
The record domain and n are public; validation errors outside that domain are
not a separately proved DP abort protocol. No finite retry cap is imposed.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as F
import hashlib
import itertools
import json
import math
from pathlib import Path
import secrets


SCHEMA = "joint-binary-tree-release-v1"


def pack(value):
    if isinstance(value, F):
        return {"numerator": value.numerator, "denominator": value.denominator,
                "decimal": format(float(value), ".15g")}
    if isinstance(value, dict):
        return {str(k): pack(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [pack(x) for x in value]
    return value


def _fraction(value):
    if isinstance(value, float):
        raise TypeError("Use exact integers, Fractions or rational strings.")
    return F(value)


def _probability(value):
    value = _fraction(value)
    if not 0 < value < 1:
        raise ValueError("Require a rational probability strictly between zero and one.")
    return value


def geometric_count(beta):
    beta = _probability(beta)
    count = 0
    while secrets.randbelow(beta.denominator) < beta.numerator:
        count += 1
    return count


def two_sided_geometric(beta):
    return geometric_count(beta) - geometric_count(beta)


def geometric_noise_bound(beta, coordinates, failure):
    beta, failure = _probability(beta), _probability(failure)
    if not isinstance(coordinates, int) or coordinates < 1:
        raise ValueError("Invalid public coordinate count.")

    def bound(t):
        return coordinates * 2 * beta ** (t + 1) / (1 + beta)

    if bound(0) <= failure:
        t = 0
    else:
        lo, hi = 0, 1
        while bound(hi) > failure:
            lo, hi = hi, hi * 2
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if bound(mid) <= failure:
                hi = mid
            else:
                lo = mid
        t = hi
    return {"max_abs_integer_noise": t, "failure_requested": failure,
            "failure_upper": bound(t), "coordinates": coordinates,
            "beta": beta}


def _exp_lower(x, terms=96):
    x = _fraction(x)
    if x < 0:
        raise ValueError("A nonnegative Taylor argument is required.")
    total = term = F(1)
    for k in range(1, terms + 1):
        term *= x / k
        total += term
    return total


def hoeffding_radius(n, failure, multiplicity=1, fractional_bits=24):
    """Outward rational radius; its exponential inequality is verified exactly."""
    failure = _probability(failure)
    if not isinstance(n, int) or n < 1 or not isinstance(multiplicity, int) or multiplicity < 1:
        raise ValueError("Invalid public concentration arguments.")
    target = F(multiplicity) / failure
    lo, hi = 0, 1
    while _exp_lower(hi) < target:
        lo, hi = hi, 2 * hi
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if _exp_lower(mid) >= target:
            hi = mid
        else:
            lo = mid
    denominator = 1 << fractional_bits
    squared = (hi * denominator ** 2 + 2 * n - 1) // (2 * n)
    numerator = math.isqrt(squared)
    numerator += numerator * numerator < squared
    radius = F(numerator, denominator)
    lower = _exp_lower(2 * n * radius ** 2)
    if lower < target:
        raise ArithmeticError("The outward concentration inequality failed verification.")
    return {"radius": radius, "failure_requested": failure,
            "failure_upper": F(multiplicity) / lower,
            "multiplicity": multiplicity, "n": n,
            "positive_taylor_degree": 96, "fractional_bits": fractional_bits}


def _contract(n, depth, tree_count, mode, alpha=F(1)):
    if not isinstance(n, int) or n < 1 or not isinstance(depth, int) or depth < 0:
        raise ValueError("Public n must be positive and depth nonnegative.")
    if not isinstance(tree_count, int) or tree_count < 1 or mode not in ("finest", "all_nodes"):
        raise ValueError("Invalid public release family.")
    leaves, nodes = 1 << depth, (1 << (depth + 1)) - 1
    alpha = _fraction(alpha)
    if alpha <= 0:
        raise ValueError("A positive public rational privacy upper bound is required.")
    sensitivity = 2 * tree_count * (depth + 1 if mode == "all_nodes" else 1)
    beta = F(sensitivity) / (sensitivity + alpha)
    coordinates = 2 * tree_count * (nodes if mode == "all_nodes" else leaves)
    return {"n": n, "depth": depth, "tree_count": tree_count,
            "finest_cells": leaves, "nodes_per_tree": nodes, "mode": mode,
            "coordinate_count": coordinates, "integer_l1_sensitivity": sensitivity,
            "beta": beta, "alpha_rational_upper": alpha,
            "alpha_exact": f"{sensitivity}*log({beta.denominator}/{beta.numerator})",
            "likelihood_factor_exact": beta ** (-sensitivity),
            "randomness_model": "independent ideal uniform integers; secrets.randbelow",
            "complete_observed_release": "noisy counts and public postprocessing only",
            "common_second_moment": "per-tree sum of released label-one finest-cell counts" if mode == "finest" else "first-tree noisy root label-one count"}


def _raw_histograms(records, n, depth, tree_count, mode):
    """Internal raw calculation; no serialization or raw diagnostics."""
    meta = _contract(n, depth, tree_count, mode)
    D, N = meta["finest_cells"], meta["nodes_per_tree"]
    blocks = [[[0, 0] for _ in range(D if mode == "finest" else N)]
              for _ in range(tree_count)]
    count = 0
    for record in records:
        if len(record) != tree_count + 1:
            raise ValueError("Record outside the public domain.")
        label = record[-1]
        if label not in (0, 1) or not isinstance(label, int):
            raise ValueError("Record outside the public domain.")
        for j, cell in enumerate(record[:-1]):
            if not isinstance(cell, int) or not 0 <= cell < D:
                raise ValueError("Record outside the public domain.")
            if mode == "finest":
                blocks[j][cell][label] += 1
            else:
                node = D + cell
                while node:
                    blocks[j][node - 1][label] += 1
                    node //= 2
        count += 1
    if count != n:
        raise ValueError("Record count differs from fixed public n.")
    return blocks


def release(records, *, n, mode="finest", depth=3, tree_count=2, alpha=F(1,2)):
    """One unseeded joint release. A call with real records consumes its budget.

    Each record is (cell_in_tree_0, ..., cell_in_tree_J_minus_1, binary_label).
    Public routing is performed by the caller before entry. Complete-record
    replacement may change every cell identifier and the binary label.
    """
    meta = _contract(n, depth, tree_count, mode, alpha)
    raw = _raw_histograms(records, n, depth, tree_count, mode)
    beta = meta["beta"]
    noisy = [[[value + two_sided_geometric(beta) for value in pair]
              for pair in block] for block in raw]
    return {"schema": SCHEMA, "public": meta, "noisy_counts": noisy}


def validate_release(released):
    if released.get("schema") != SCHEMA:
        raise ValueError("Unknown release schema.")
    meta = released["public"]
    expected = _contract(meta["n"], meta["depth"], meta["tree_count"], meta["mode"], meta["alpha_rational_upper"])
    if meta != expected:
        raise ValueError("Release metadata does not match the public mechanism.")
    blocks = released["noisy_counts"]
    size = meta["finest_cells"] if meta["mode"] == "finest" else meta["nodes_per_tree"]
    if len(blocks) != meta["tree_count"]:
        raise ValueError("Wrong released block count.")
    for block in blocks:
        if len(block) != size or any(len(pair) != 2 or any(type(x) is not int for x in pair) for pair in block):
            raise ValueError("Wrong released coordinate dimensions or types.")
    return meta


def node_counts(released, tree_index):
    meta = validate_release(released)
    if not isinstance(tree_index, int) or not 0 <= tree_index < meta["tree_count"]:
        raise ValueError("Invalid public tree index.")
    D, N = meta["finest_cells"], meta["nodes_per_tree"]
    block = released["noisy_counts"][tree_index]
    if meta["mode"] == "all_nodes":
        nodes = [None] + [tuple(pair) for pair in block]
        common_t = released["noisy_counts"][0][0][1]
    else:
        nodes = [None] * (N + 1)
        for j, pair in enumerate(block):
            nodes[D + j] = tuple(pair)
        for v in range(D - 1, 0, -1):
            nodes[v] = tuple(nodes[2*v][y] + nodes[2*v+1][y] for y in (0, 1))
        # Full binary losses use each block's own consistent target term.
        # It is not an extra release and need not equal another noised block.
        common_t = nodes[1][1]
    return nodes, common_t


def _books(q, max_outputs):
    if not isinstance(q, int) or q < 1 or not isinstance(max_outputs, int) or max_outputs < 1:
        raise ValueError("Invalid public decoder grid.")
    for k in range(1, max_outputs + 1):
        yield from itertools.combinations_with_replacement(range(q + 1), k)


def _row_coefficients(ticks, q, r=4):
    if not isinstance(r, int) or r < 1:
        raise ValueError("This exact integer implementation needs integer r>=1.")
    den = (len(ticks) + r - 1) * q * q
    s1, s2 = sum(ticks), sum(x*x for x in ticks)
    rows = []
    for x in ticks:
        zero = s2 + (r - 1) * x*x
        reduced_one = zero - 2*q*(s1 + (r - 1)*x)
        rows.append((zero, den + reduced_one, reduced_one))
    return den, rows


def _integer_dp(nodes, D, max_leaves, coefficients, mode):
    N = 2*D - 1
    values, backs = [None]*(N+1), [None]*(N+1)
    action_evaluations = split_evaluations = stored_states = 0
    for v in range(N, 0, -1):
        a, b = nodes[v]
        costs = [(c0*a + (c1 if mode == "finest" else w)*b)
                 for c0, c1, w in coefficients]
        best_action = min(range(len(costs)), key=lambda j: (costs[j], j))
        cap = min(max_leaves, D // (1 << (v.bit_length()-1)))
        values[v] = [None]*(cap+1)
        backs[v] = [None]*(cap+1)
        values[v][1], backs[v][1] = costs[best_action], ("leaf", best_action)
        action_evaluations += len(costs)
        stored_states += 1
        if v >= D:
            continue
        for size in range(2, cap+1):
            best = None
            for left_size in range(1, size):
                right_size = size-left_size
                if left_size >= len(values[2*v]) or right_size >= len(values[2*v+1]):
                    continue
                left, right = values[2*v][left_size], values[2*v+1][right_size]
                if left is None or right is None:
                    continue
                split_evaluations += 1
                candidate = (left+right, left_size)
                if best is None or candidate < best:
                    best = candidate
            if best is not None:
                values[v][size], backs[v][size] = best[0], ("split", best[1])
                stored_states += 1
    roots = {cap: min((value, size) for size, value in enumerate(values[1])
                      if value is not None and size <= cap)
             for cap in range(1,max_leaves+1)}

    def witness(v, size):
        kind, arg = backs[v][size]
        if kind == "leaf":
            return [(v, arg)]
        return witness(2*v, arg) + witness(2*v+1, size-arg)

    return roots, witness, {"node_action_evaluations": action_evaluations,
                           "split_pair_evaluations": split_evaluations,
                           "peak_scalar_backpointer_states": stored_states}


def select_tree_budgets(released, tree_index, *, leaf_caps=(1,2,4), q=10, max_outputs=4, r=4):
    """One exact streamed pass for all declared leaf caps; no book_rows."""
    meta = validate_release(released)
    caps = tuple(sorted(set(leaf_caps)))
    if not caps or any(type(cap) is not int or not 1 <= cap <= meta["finest_cells"] for cap in caps):
        raise ValueError("Invalid public leaf budget.")
    max_leaves = max(caps)
    nodes, common_t = node_counts(released, tree_index)
    best = {cap:None for cap in caps}
    totals = {"codebooks": 0, "node_action_evaluations": 0,
              "split_pair_evaluations": 0, "peak_scalar_backpointer_states": 0,
              "diagnostic_book_rows_stored": 0}
    for book_id, ticks in enumerate(_books(q, max_outputs)):
        den, rows = _row_coefficients(ticks, q, r)
        roots, recover, counts = _integer_dp(nodes, meta["finest_cells"], max_leaves, rows, meta["mode"])
        for cap in caps:
            score, used = roots[cap]
            full_score = score if meta["mode"] == "finest" else score+common_t*den
            current = best[cap]
            key_tail = (used, book_id)
            improve = current is None or full_score*current["score_denominator"] < current["score_numerator"]*den
            tie = current is not None and full_score*current["score_denominator"] == current["score_numerator"]*den
            if improve or (tie and key_tail < (current["used_leaves"], current["codebook_id"])):
                best[cap] = {"tree_index": tree_index, "codebook_ticks": tuple(ticks),
                             "q": q, "r": r, "max_outputs": max_outputs,
                             "max_leaves": cap, "codebook_id": book_id,
                             "used_leaves": used, "witness": tuple(recover(1, used)),
                             "score_numerator": full_score, "score_denominator": den,
                             "noisy_risk": F(full_score, den*meta["n"]),
                             "public_depth": meta["depth"]}
        totals["codebooks"] += 1
        totals["node_action_evaluations"] += counts["node_action_evaluations"]
        totals["split_pair_evaluations"] += counts["split_pair_evaluations"]
        totals["peak_scalar_backpointer_states"] = max(totals["peak_scalar_backpointer_states"], counts["peak_scalar_backpointer_states"])
    return {"models": best, "arithmetic_counts": totals,
            "tie_rule": "objective, fewer retained leaves, catalog order; smaller split and action within book",
            "arithmetic_scope": "exact Python integer scores and rational final comparisons; counted solver events only"}


def select_tree(released, tree_index, *, max_leaves=4, q=10, max_outputs=4, r=4):
    result = select_tree_budgets(released,tree_index,leaf_caps=(max_leaves,),q=q,max_outputs=max_outputs,r=r)
    return {"model":result["models"][max_leaves],
            **{key:value for key,value in result.items() if key!="models"}}


def _cell_action(model, cell, D):
    node = D+cell
    mapping = dict(model["witness"])
    while node not in mapping and node:
        node //= 2
    if not node:
        raise ValueError("Witness is not a complete routing partition.")
    return mapping[node]


def validate_model(model, meta):
    D = meta["finest_cells"]
    if model["public_depth"] != meta["depth"] or not 0 <= model["tree_index"] < meta["tree_count"]:
        raise ValueError("Model uses a different public routing contract.")
    ticks, q = tuple(model["codebook_ticks"]), model["q"]
    if type(q) is not int or q < 1 or not ticks or ticks != tuple(sorted(ticks)) or any(type(x) is not int or not 0 <= x <= q for x in ticks):
        raise ValueError("Invalid model decoder.")
    if type(model["r"]) is not int or model["r"] < 1:
        raise ValueError("Invalid model response ratio.")
    if type(model["max_leaves"]) is not int or not 1 <= model["max_leaves"] <= D:
        raise ValueError("Invalid model leaf budget.")
    if len(ticks) > model["max_outputs"] or not 1 <= len(model["witness"]) <= model["max_leaves"]:
        raise ValueError("Model exceeds its declared budgets.")
    nodes = [v for v, _ in model["witness"]]
    if len(set(nodes)) != len(nodes) or any(not 1 <= v < 2*D for v in nodes):
        raise ValueError("Invalid witness nodes.")
    for v, action in model["witness"]:
        if not 0 <= action < len(ticks):
            raise ValueError("Invalid witness action.")
        parent = v//2
        while parent:
            if parent in nodes:
                raise ValueError("Overlapping witness regions.")
            parent //= 2
    for cell in range(D):
        _cell_action(model, cell, D)
    if len(model["witness"]) != model["used_leaves"]:
        raise ValueError("Inconsistent model leaf count.")


def model_risk(released, model):
    meta = validate_release(released)
    validate_model(model, meta)
    nodes, common_t = node_counts(released, model["tree_index"])
    den, rows = _row_coefficients(model["codebook_ticks"], model["q"], model["r"])
    score = 0
    for v, action in model["witness"]:
        a, b = nodes[v]
        c0, c1, reduced = rows[action]
        score += c0*a + (c1 if meta["mode"] == "finest" else reduced)*b
    if meta["mode"] == "all_nodes":
        score += common_t*den
    return F(score, den*meta["n"])


def sample_private_prediction(model, finest_cell):
    """Return one RR index and its decode, never the pre-randomization action."""
    D = 1 << model["public_depth"]
    if type(finest_cell) is not int or not 0 <= finest_cell < D:
        raise ValueError("Query outside the public routed domain.")
    action = _cell_action(model, finest_cell, D)
    ticks, r = model["codebook_ticks"], model["r"]
    u = secrets.randbelow(len(ticks)+r-1)
    for index, tick in enumerate(ticks):
        weight = r if index == action else 1
        if u < weight:
            return {"message": index, "prediction": F(tick, model["q"])}
        u -= weight
    raise AssertionError("Unreachable exact RR state.")


def _clip(x):
    return min(F(1), max(F(0), x))


def assess_budgets(released, trained_models, *, leaf_caps=(1,2,4), q=10,
                   max_outputs=4, r=4, failure_noise=F(1,200),
                   grid_correction=None):
    """Noise-only simultaneous certificates for the finite assessment law.

    trained_models[j][cap] is the independently frozen training model for tree
    j and the public leaf cap. Each tree is optimized once for all caps.
    Population-calibrated endpoints can be obtained without rerunning a solver
    by calling conditional_iid_endpoints on this returned object.
    """
    meta = validate_release(released)
    caps = tuple(sorted(set(leaf_caps)))
    if not caps or any(type(cap) is not int or not 1 <= cap <= meta["finest_cells"] for cap in caps):
        raise ValueError("Invalid assessment leaf caps.")
    if len(trained_models) != meta["tree_count"]:
        raise ValueError("One frozen model dictionary per public tree is required.")
    correction = F(1,4*q*q) if grid_correction is None else _fraction(grid_correction)
    if correction < 0:
        raise ValueError("Negative class correction is invalid.")
    tail = geometric_noise_bound(meta["beta"],meta["coordinate_count"],failure_noise)
    t = tail["max_abs_integer_noise"]
    allowances = {cap:F((meta["finest_cells"] if meta["mode"]=="finest" else 2*cap+1)*t,meta["n"])
                  for cap in caps}
    rows, solver_counts = [], []
    K_epsilon = max(2,(r*r+4)//2-1)
    for j in range(meta["tree_count"]):
        optimized = select_tree_budgets(released,j,leaf_caps=caps,q=q,max_outputs=max_outputs,r=r)
        solver_counts.append(optimized["arithmetic_counts"])
        for cap in caps:
            frozen = trained_models[j][cap]
            validate_model(frozen,meta)
            if frozen["tree_index"]!=j or (frozen["max_leaves"],frozen["q"],frozen["max_outputs"],frozen["r"])!=(cap,q,max_outputs,r):
                raise ValueError("Frozen model lies outside the declared family.")
            optimum = optimized["models"][cap]
            minimum, fixed = optimum["noisy_risk"], model_risk(released,frozen)
            eta = allowances[cap]
            lower = _clip(minimum-eta)
            bridge_valid = max_outputs>=min(cap,K_epsilon) and correction>=F(1,4*q*q)
            rows.append({"tree_index":j,"leaf_cap":cap,
                         "noisy_family_minimum":minimum,"noisy_fitted_risk":fixed,
                         "uniform_noise_allowance":eta,
                         "family_lower":lower,"family_upper":_clip(minimum+eta),
                         "continuous_private_summary_lower_if_bridge_applies":_clip(minimum-eta-correction) if bridge_valid else None,
                         "grid_bridge_validated":bridge_valid,
                         "fitted_lower":_clip(fixed-eta),"fitted_upper":_clip(fixed+eta),
                         "assessment_optimal_model":optimum})
    return {"scope":"finite_benchmark","n":meta["n"],"families":rows,
            "noise_allowances_by_leaf_cap":allowances,"noise_bound":tail,
            "class_lower_sampling_radius":F(0),"frozen_predictor_sampling_radius":F(0),
            "grid_correction":correction,"joint_failure_upper":_probability(failure_noise),
            "assessment_arithmetic_counts":solver_counts,
            "sampling_hypothesis":"none; target is the finite assessment empirical law",
            "continuous_scope":"Every locally private channel after the declared tree prunings only where the full required grid/codebook bridge is validated; never another tree."}


def conditional_iid_endpoints(finite_certificate, *, failure_class_tail=F(1,900),
                              failure_fixed_tail=F(1,900)):
    """Conditional iid population version of an already computed certificate.

    Requires fresh iid assessment independent of the frozen training output.
    This is an explicit external sampling hypothesis, not a property inferred
    from a benchmark file. No extra optimization or protected input is used.
    """
    if finite_certificate["scope"]!="finite_benchmark":
        raise ValueError("Start from the noise-only finite benchmark certificate.")
    n = finite_certificate["n"]
    class_proof = hoeffding_radius(n,failure_class_tail)
    fixed_proof = hoeffding_radius(n,failure_fixed_tail)
    rc,rf = class_proof["radius"],fixed_proof["radius"]
    correction = finite_certificate["grid_correction"]
    rows=[]
    for original in finite_certificate["families"]:
        row=dict(original)
        minimum,fixed,eta=row["noisy_family_minimum"],row["noisy_fitted_risk"],row["uniform_noise_allowance"]
        row["family_lower"]=_clip(minimum-eta-rc)
        row["fitted_lower"]=_clip(fixed-eta-rf)
        row["fitted_upper"]=_clip(fixed+eta+rf)
        # A noisy assessment minimizer is not frozen before assessment. The
        # fitted model instead supplies this valid upper bound for the class.
        row["family_upper"]=row["fitted_upper"]
        row["continuous_private_summary_lower_if_bridge_applies"]=_clip(minimum-eta-rc-correction) if row["grid_bridge_validated"] else None
        rows.append(row)
    count=len(rows)
    failure=finite_certificate["joint_failure_upper"]+count*(_probability(failure_class_tail)+2*_probability(failure_fixed_tail))
    return {**finite_certificate,"scope":"iid_conditional","families":rows,
            "class_lower_sampling_radius":rc,"frozen_predictor_sampling_radius":rf,
            "class_radius_proof":class_proof,"fitted_radius_proof":fixed_proof,
            "joint_failure_upper":failure,
            "sampling_hypothesis":"fresh iid assessment independent of frozen training; supplied as a mathematical assumption, not verified from dataset provenance"}


def assess(released, trained_models, *, max_leaves=4, q=10, max_outputs=4, r=4,
           failure_noise=F(1,1000), scope="finite_benchmark",
           failure_class_tail=F(1,1000), failure_fixed_tail=F(1,1000),
           grid_correction=None):
    """Single-cap compatibility wrapper; use assess_budgets for one-pass curves."""
    finite=assess_budgets(released,[{max_leaves:model} for model in trained_models],
                         leaf_caps=(max_leaves,),q=q,max_outputs=max_outputs,r=r,
                         failure_noise=failure_noise,grid_correction=grid_correction)
    if scope=="finite_benchmark":return finite
    if scope=="iid_conditional":return conditional_iid_endpoints(finite,
        failure_class_tail=failure_class_tail,failure_fixed_tail=failure_fixed_tail)
    raise ValueError("Unknown assessment scope.")


def comparisons(assessment, baseline_index=0, enhancement_index=1, requested_gain=F(1,100), leaf_cap=None):
    rows=assessment["families"]
    caps={row["leaf_cap"] for row in rows}
    if leaf_cap is None:
        if len(caps)!=1:raise ValueError("Specify the leaf cap for a multi-cap comparison.")
        leaf_cap=next(iter(caps))
    baseline=next(row for row in rows if row["tree_index"]==baseline_index and row["leaf_cap"]==leaf_cap)
    enhancement=next(row for row in rows if row["tree_index"]==enhancement_index and row["leaf_cap"]==leaf_cap)
    gamma=_fraction(requested_gain)
    if gamma < 0:
        raise ValueError("Requested gain must be nonnegative.")
    feasible_lower=baseline["family_lower"]-enhancement["fitted_upper"]
    class_gain_upper=baseline["family_upper"]-enhancement["family_lower"]
    return {"requested_gain":gamma, "leaf_cap":leaf_cap,"feasible_gain_lower":feasible_lower,
            "finite_family_class_gain_upper":class_gain_upper,
            "accept_feasible_gain":feasible_lower>=gamma,
            "exclude_finite_family_gain":class_gain_upper<gamma,
            "decision": "accept" if feasible_lower>=gamma else "exclude" if class_gain_upper<gamma else "unresolved"}


def _fixture_release(records, depth=2, tree_count=2, mode="finest", offsets=None):
    """Deterministic public fixture only; never used by release()."""
    meta=_contract(len(records),depth,tree_count,mode)
    counts=_raw_histograms(records,len(records),depth,tree_count,mode)
    if offsets is not None:
        for j,block in enumerate(counts):
            for i,pair in enumerate(block):
                for y in (0,1):pair[y]+=offsets(j,i,y)
    return {"schema":SCHEMA,"public":meta,"noisy_counts":counts}


def deterministic_checks():
    """Focused synthetic checks only; no random draw and no application data."""
    count=0
    def check(ok):
        nonlocal count
        if not ok:raise AssertionError("Deterministic application check failed.")
        count+=1

    # Independent complete-record contribution sensitivity on a small joint tree.
    records=list(itertools.product(range(4),range(4),(0,1)))
    for mode,expected in [("finest",4),("all_nodes",12)]:
        vectors=[]
        for row in records:
            raw=_raw_histograms([row],1,2,2,mode)
            vectors.append(tuple(v for block in raw for pair in block for v in pair))
        maximum=0
        for x,y in itertools.product(vectors,repeat=2):
            norm=sum(abs(a-b) for a,b in zip(x,y));check(norm<=expected)
            maximum=max(maximum,norm)
        check(maximum==expected)

    fixture=[(0,3,0),(0,2,0),(1,1,1),(1,0,1),(2,1,0),(3,2,1),(3,3,1)]
    leaf=_fixture_release(fixture)
    full=_fixture_release(fixture,mode="all_nodes")
    # Independent pruning and action enumeration using direct channel losses.
    def prunings(v,D):
        yield (v,)
        if v<D:
            for left in prunings(2*v,D):
                for right in prunings(2*v+1,D):yield left+right
    def contains(v,cell,D):
        node=D+cell
        while node>v:node//=2
        return node==v
    for tree_index in (0,1):
        sol=select_tree(leaf,tree_index,max_leaves=3,q=2,max_outputs=3)
        other=select_tree(full,tree_index,max_leaves=3,q=2,max_outputs=3)
        check(sol["model"]["noisy_risk"]==other["model"]["noisy_risk"])
        best=None
        for book_id,g in enumerate(_books(2,3)):
            k=len(g)
            for pruning in prunings(1,4):
                if len(pruning)>3:continue
                for actions in itertools.product(range(k),repeat=len(pruning)):
                    risk=F(0)
                    for row in fixture:
                        a=next(action for v,action in zip(pruning,actions) if contains(v,row[tree_index],4))
                        for z,tick in enumerate(g):
                            prob=F(4 if z==a else 1,k+3)
                            risk+=prob*(F(tick,2)-row[-1])**2/len(fixture)
                    key=(risk,len(pruning),book_id)
                    if best is None or key<best:best=key
        check((sol["model"]["noisy_risk"],sol["model"]["used_leaves"],sol["model"]["codebook_id"])==best)
        check(model_risk(leaf,sol["model"])==sol["model"]["noisy_risk"])
        check(model_risk(full,sol["model"])==sol["model"]["noisy_risk"])

    # Negative consistent leaf counts and deliberately inconsistent node counts.
    for mode in ("finest","all_nodes"):
        signed=_fixture_release(fixture,mode=mode,offsets=lambda j,i,y: ((7*i+3*j+5*y)%13)-9)
        for j in (0,1):
            model=select_tree(signed,j,max_leaves=4,q=3,max_outputs=3)["model"]
            check(model_risk(signed,model)==model["noisy_risk"])
            validate_model(model,signed["public"]);check(True)
    # Binary coefficient bounds and exact endpoint perturbation on all books.
    for g in _books(3,3):
        den,rows=_row_coefficients(g,3)
        for c0,c1,w in rows:
            check(0<=c0<=den and 0<=c1<=den)
            check(c0+c1<=den)
            check(c1==den+w)
    meta=_contract(200000,4,2,"finest")
    check(meta["integer_l1_sensitivity"]==4 and meta["beta"]==F(4,5) and meta["coordinate_count"]==64)
    allmeta=_contract(200000,4,2,"all_nodes")
    check(allmeta["integer_l1_sensitivity"]==20 and allmeta["beta"]==F(20,21) and allmeta["coordinate_count"]==124)
    check(sum(1 for _ in _books(10,4))==1364)
    # Actual frozen application settings and two-mode composition parameters.
    current_leaf=_contract(200000,3,2,"finest",F(1,2))
    current_full=_contract(200000,3,2,"all_nodes",F(1,2))
    check(current_leaf["integer_l1_sensitivity"]==4 and current_leaf["beta"]==F(8,9) and current_leaf["coordinate_count"]==32)
    check(current_full["integer_l1_sensitivity"]==16 and current_full["beta"]==F(32,33) and current_full["coordinate_count"]==60)
    check(current_leaf["alpha_rational_upper"]+current_full["alpha_rational_upper"]==1)
    zero=_fixture_release([(0,0,0)],depth=0)
    # All count coordinates can be zero after noise; ties use one leaf and first catalog entry.
    zero["noisy_counts"]=[[[0,0]],[[0,0]]]
    tied=select_tree(zero,0,max_leaves=1,q=2,max_outputs=2)["model"]
    check(tied["codebook_id"]==0 and tied["used_leaves"]==1)
    tail=geometric_noise_bound(F(4,5),64,F(1,1000))
    check(tail["max_abs_integer_noise"]==50 and tail["failure_upper"]<=F(1,1000))
    # Actual no-noise fixture risk is covered whenever supplied deterministic errors obey t.
    frozen=[select_tree(leaf,j,max_leaves=3,q=2,max_outputs=3)["model"] for j in (0,1)]
    cert=assess(leaf,frozen,max_leaves=3,q=2,max_outputs=3,grid_correction=F(1,16))
    for j,row in enumerate(cert["families"]):
        true=model_risk(leaf,frozen[j]);check(row["fitted_lower"]<=true<=row["fitted_upper"])
    # Shared-state multi-budget optimization agrees with separate exact calls.
    multi=[select_tree_budgets(leaf,j,leaf_caps=(1,2,4),q=3,max_outputs=4) for j in (0,1)]
    for j in (0,1):
        check(multi[j]["arithmetic_counts"]["diagnostic_book_rows_stored"]==0)
        for cap in (1,2,4):
            separate=select_tree(leaf,j,max_leaves=cap,q=3,max_outputs=4)["model"]
            check(multi[j]["models"][cap]==separate)
    finite=assess_budgets(leaf,[x["models"] for x in multi],q=3,max_outputs=4,failure_noise=F(1,200))
    conditional=conditional_iid_endpoints(finite)
    check(finite["joint_failure_upper"]==F(1,200))
    check(conditional["joint_failure_upper"]==F(1,40))
    check(2*conditional["joint_failure_upper"]==F(1,20))
    check(all(row["grid_bridge_validated"] for row in finite["families"]))
    for a,b in zip(finite["families"],conditional["families"]):
        check(b["family_lower"]<=a["family_lower"])
        check(b["fitted_lower"]<=a["fitted_lower"]<=a["fitted_upper"]<=b["fitted_upper"])
    # Check the binary risk perturbation envelope on every frozen model and
    # class minimum, using deterministic public perturbations of magnitude3.
    signed_leaf=_fixture_release(fixture,offsets=lambda j,i,y: 3 if (i+j+y)%2 else -3)
    signed_full=_fixture_release(fixture,mode="all_nodes",offsets=lambda j,i,y: 3 if (i+j+y)%2 else -3)
    for j in (0,1):
        for cap in (1,2,4):
            model=multi[j]["models"][cap]
            truth=model_risk(leaf,model)
            check(abs(model_risk(signed_leaf,model)-truth)<=F(4*3,len(fixture)))
            check(abs(model_risk(signed_full,model)-truth)<=F((2*cap+1)*3,len(fixture)))
            for perturbed,bound in [(signed_leaf,F(4*3,len(fixture))),(signed_full,F((2*cap+1)*3,len(fixture)))]:
                minimum=select_tree(perturbed,j,max_leaves=cap,q=3,max_outputs=4)["model"]["noisy_risk"]
                check(abs(minimum-model["noisy_risk"])<=bound)
    rejected=0
    malformed=dict(leaf);malformed["public"]=dict(leaf["public"],integer_l1_sensitivity=2)
    try:validate_release(malformed)
    except ValueError:rejected+=1
    badmodel=dict(frozen[0],witness=((1,0),(2,0)),used_leaves=2)
    try:validate_model(badmodel,leaf["public"])
    except ValueError:rejected+=1
    check(rejected==2)
    return {"status":"passed","assertions":count,"targeted_rejections":rejected,
            "no_noise_drawn":True,"no_application_data_read":True,
            "source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checks",action="store_true",help="Run only focused deterministic public-fixture checks.")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if not args.checks:
        parser.error("This module is imported by a separately frozen application runner; use --checks for fixtures.")
    result=deterministic_checks()
    text=json.dumps(pack(result),indent=2)+"\n"
    if args.output:args.output.write_text(text)
    print(text,end="")
