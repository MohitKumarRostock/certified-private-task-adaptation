#!/usr/bin/env python3
"""Exact public-law checks for the structured private-prediction family.

Standard library only. This is a deterministic arithmetic fixture, not an
application experiment, an iid assessment, or an implementation of a private
training-noise sampler. The pruner and the exhaustive checker use different
optimization recurrences. All reported objectives and probability bounds are
rational. Decimal strings are display aids only.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from collections import Counter
from fractions import Fraction as F
from pathlib import Path


def pack(x):
    if isinstance(x, F):
        return {"numerator": x.numerator, "denominator": x.denominator,
                "decimal": format(float(x), ".15g")}
    if isinstance(x, dict):
        return {str(k): pack(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [pack(v) for v in x]
    return x


def complete_tree(depth):
    d = 1 << depth
    descendants = {d + i: (i,) for i in range(d)}
    for v in range(d - 1, 0, -1):
        descendants[v] = descendants[2 * v] + descendants[2 * v + 1]
    return descendants


def aggregate(descendants, leaf_hist):
    return {v: (sum((leaf_hist[i][0] for i in cells), F(0)),
                sum((leaf_hist[i][1] for i in cells), F(0)))
            for v, cells in descendants.items()}


def codebooks(grid, max_k, add_half_singleton=False):
    out = [tuple(g) for k in range(1, max_k + 1)
           for g in itertools.combinations_with_replacement(grid, k)]
    if add_half_singleton and (F(1, 2),) not in out:
        out.append((F(1, 2),))
    return tuple(out)


def row_moments(g, r):
    den = len(g) + r - 1
    s1, s2 = sum(g, F(0)), sum((x * x for x in g), F(0))
    return tuple(((s1 + (r - 1) * x) / den,
                  (s2 + (r - 1) * x * x) / den) for x in g)


def costs(node_hist, g, r):
    rows = row_moments(g, r)
    return {v: tuple(nu * a + (nu - 2 * mu) * b
                     for mu, nu in rows) for v, (a, b) in node_hist.items()}


def prune_one(descendants, node_cost, budget):
    """Bellman pruning, exact leaf counts; public first-encountered ties.

    Stores one scalar and one backpointer per feasible state. It does not store
    a candidate partition or action vector at every state.
    """
    val, back = {}, {}
    leaf_evals = split_evals = 0
    for v in sorted(descendants, reverse=True):
        best_a = min(range(len(node_cost[v])), key=lambda a: (node_cost[v][a], a))
        val[v, 1] = node_cost[v][best_a]
        back[v, 1] = ("leaf", best_a)
        leaf_evals += len(node_cost[v])
        if 2 * v not in descendants:
            continue
        for t in range(2, min(budget, len(descendants[v])) + 1):
            feasible = []
            for left_t in range(1, t):
                right_t = t - left_t
                if (2 * v, left_t) in val and (2 * v + 1, right_t) in val:
                    split_evals += 1
                    feasible.append((val[2 * v, left_t] + val[2 * v + 1, right_t], left_t))
            if feasible:
                value, left_t = min(feasible)
                val[v, t] = value
                back[v, t] = ("split", left_t)

    def recover(v, t):
        kind, action = back[v, t]
        if kind == "leaf":
            return ((v, action),)
        return recover(2 * v, action) + recover(2 * v + 1, t - action)

    root = {}
    for m in range(1, budget + 1):
        value, used = min((val[1, t], t) for t in range(1, m + 1) if (1, t) in val)
        root[m] = {"cost": value, "used_leaves": used, "witness": recover(1, used)}
    return root, {"node_action_evaluations": leaf_evals,
                  "split_pair_evaluations": split_evals, "stored_states": len(val)}


def all_prunings(descendants, v=1):
    """Independent exhaustive structural enumeration, including empty cells."""
    yield (v,)
    if 2 * v in descendants:
        for left in all_prunings(descendants, 2 * v):
            for right in all_prunings(descendants, 2 * v + 1):
                yield left + right


def exhaustive_one(descendants, node_cost, budget):
    """Enumerate every allowed pruning AND every leaf action assignment.

    Integer rescaling of the already exact rational node costs only accelerates
    addition. There is no Bellman recurrence or per-leaf action minimization.
    """
    denominator = math.lcm(*(x.denominator for row in node_cost.values() for x in row))
    ints = {v: tuple(int(x * denominator) for x in row) for v, row in node_cost.items()}
    k = len(next(iter(ints.values())))
    best_exact = {}
    candidates = 0
    for pruning in all_prunings(descendants):
        t = len(pruning)
        if t > budget:
            continue
        for actions in itertools.product(range(k), repeat=t):
            total = sum(ints[v][a] for v, a in zip(pruning, actions))
            candidates += 1
            if t not in best_exact or total < best_exact[t]:
                best_exact[t] = total
    return {m: F(min(v for t, v in best_exact.items() if t <= m), denominator)
            for m in range(1, budget + 1)}, candidates


def solve_family(descendants, node_hist, second_moment, books, r, budget,
                 exhaustive=True):
    selected = {}
    totals = Counter()
    book_rows = []
    for book_id, g in enumerate(books):
        node_cost = costs(node_hist, g, r)
        solution, counts = prune_one(descendants, node_cost, budget)
        if exhaustive:
            exact, n_candidates = exhaustive_one(descendants, node_cost, budget)
            for m in range(1, budget + 1):
                assert exact[m] == solution[m]["cost"], (book_id, m)
            totals["exhaustive_candidates"] += n_candidates
            totals["per_codebook_budget_equalities"] += budget
        totals["node_action_evaluations"] += counts["node_action_evaluations"]
        totals["split_pair_evaluations"] += counts["split_pair_evaluations"]
        totals["peak_solver_states"] = max(totals["peak_solver_states"], counts["stored_states"])
        for m, sol in solution.items():
            row = {**sol, "risk_estimate": second_moment + sol["cost"],
                   "codebook_id": book_id, "codebook": g}
            key = (row["cost"], row["used_leaves"], book_id)
            if m not in selected or key < selected[m][0]:
                selected[m] = (key, row)
        book_rows.append({"id": book_id, "g": g,
                          "costs_by_budget": [solution[m]["cost"] for m in range(1, budget + 1)]})
    return {m: row for m, (_, row) in selected.items()}, dict(totals), book_rows


def direct_risk(leaf_hist, descendants, witness, g, r):
    result = F(0)
    for v, a in witness:
        for i in descendants[v]:
            p0, p1 = leaf_hist[i]
            for z, gz in enumerate(g):
                q = (r if z == a else F(1)) / (len(g) + r - 1)
                result += q * (p0 * gz * gz + p1 * (1 - gz) ** 2)
    return result


def direct_moment_check(books, r):
    n = 0
    for g in books:
        rows = row_moments(g, r)
        for a, (mu, nu) in enumerate(rows):
            probs = tuple((r if z == a else F(1)) / (len(g) + r - 1)
                          for z in range(len(g)))
            assert sum(probs, F(0)) == 1
            assert sum((q * z for q, z in zip(probs, g)), F(0)) == mu
            assert sum((q * z * z for q, z in zip(probs, g)), F(0)) == nu
            for y in (F(0), F(1, 7), F(1, 2), F(1)):
                direct = sum((q * (z - y) ** 2 for q, z in zip(probs, g)), F(0))
                assert direct == y * y - 2 * mu * y + nu
                n += 1
            for b in range(len(g)):
                for z in range(len(g)):
                    qa = (r if z == a else F(1)) / (len(g) + r - 1)
                    qb = (r if z == b else F(1)) / (len(g) + r - 1)
                    assert qa <= r * qb
    return n


def sensitivity_checks(descendants):
    d = len(descendants[1])
    records = list(itertools.product(range(d), (0, 1)))
    node_order = sorted(descendants)

    def vectors(record):
        h, y = record
        leaf = tuple(int(i == h and z == y) for i in range(d) for z in (0, 1))
        nodes = tuple(int(h in descendants[v] and z == y)
                      for v in node_order for z in (0, 1))
        return leaf, nodes, nodes + (y * y,)

    maxima = [0, 0, 0]
    for old, new in itertools.product(records, repeat=2):
        for j, (x, z) in enumerate(zip(vectors(old), vectors(new))):
            maxima[j] = max(maxima[j], sum(abs(a - b) for a, b in zip(x, z)))
    depth = d.bit_length() - 1
    assert maxima == [2, 2 * (depth + 1), 2 * (depth + 1) + 1]
    return {"replace_one_record_count_sensitivities": maxima,
            "release_order": ["finest_histogram", "all_node_moments", "all_nodes_and_separate_y_squared"],
            "adjacent_record_pairs_checked": len(records) ** 2}


def exp_lower(x, terms=96):
    """Positive Taylor partial sum: rigorous lower bound for exp(x), x>=0."""
    assert x >= 0
    term = total = F(1)
    for k in range(1, terms + 1):
        term *= x / k
        total += term
    return total


def complexity(depth, budget, books):
    descendants = complete_tree(depth)
    states = sum(min(budget, len(cells)) for cells in descendants.values())
    split_pairs = 0
    for v in descendants:
        if 2 * v not in descendants:
            continue
        for i in range(1, min(budget, len(descendants[2 * v])) + 1):
            for j in range(1, min(budget, len(descendants[2 * v + 1])) + 1):
                split_pairs += i + j <= budget
    # Counts of structural prunings at each exact leaf count: used here only
    # for the cost comparison, not by the exhaustive optimizer above.
    counts = {}
    for v in sorted(descendants, reverse=True):
        pol = Counter({1: 1})
        if 2 * v in descendants:
            for i, a in counts[2 * v].items():
                for j, b in counts[2 * v + 1].items():
                    if i + j <= budget:
                        pol[i + j] += a * b
        counts[v] = pol
    exhaustive = sum(p * len(g) ** t for t, p in counts[1].items() for g in books)
    return {"depth": depth, "finest_leaves": 1 << depth,
            "tree_nodes": len(descendants), "maximum_retained_leaves": budget,
            "codebook_count": len(books), "total_codebook_entries": sum(map(len, books)),
            "protected_all_node_plus_second_moment_scalars": 2 * len(descendants) + 1,
            "node_action_evaluations": len(descendants) * sum(map(len, books)),
            "split_pair_evaluations": len(books) * split_pairs,
            "peak_dp_states_in_streaming_solver": states,
            "structural_prunings_by_leaf_count": dict(sorted(counts[1].items())),
            "exhaustive_pruning_action_candidates": exhaustive,
            "count_model": "Exact counts of the named solver events and states. Arithmetic work per event, bit complexity, statistics acquisition, and validation overhead are not totaled here."}


def matched_tree_check(descendants):
    """Exact rational Gaussian example of the already established compilation.

    This uses the public Gaussian kernel exp(-log(2)*(h-x)^2), references 0,7,
    and public ridge 1/2. It is NOT asserted to be the native covariance/ridge
    selection rule of the supplied KAHM manuscript. The function identity and
    monotone threshold equivalence hold on all real h; the rational points
    here independently check the matrix arithmetic and all public tree cells.
    """
    b, lam, length = F(1, 2 ** 49), F(1, 2), F(7)
    s, det = 1 + lam, (1 + lam) ** 2 - b * b
    assert det > 0 and s > b

    def pow2(n):
        assert n.denominator == 1
        return F(2 ** n.numerator) if n >= 0 else F(1, 2 ** (-n.numerator))

    def scalar(h):
        rho = pow2(14 * h - 49)
        return length * (s * rho - b) / ((s - b) * (1 + rho))

    checkpoints = tuple(F(i, 2) for i in range(15))
    for h in checkpoints:
        rho = pow2(14 * h - 49)
        # Common positive k_0 is canceled. Ordinary multi-output KRR has
        # numerator X^T C k and constant-target output 1^T C k.
        weights = ((s - b * rho) / det, (s * rho - b) / det)
        normalized = length * weights[1] / sum(weights)
        assert normalized == scalar(h)
        assert sum(weights) > 0
    decisions = 0
    for i in range(8):
        for v, cells in descendants.items():
            if 2 * v not in descendants:
                continue
            cut = F(max(descendants[2 * v]) + min(descendants[2 * v + 1]), 2)
            assert (F(i) <= cut) == (scalar(F(i)) <= scalar(cut))
            decisions += 1
    # The all-real derivative has sign length*(s+b)/(s-b)>0 times rho'>0.
    assert length * (s + b) / (s - b) > 0
    return {"kernel": "exp(-log(2)*(h-x)^2)", "references": [0, 7],
            "ridge": lam, "native_covariance_ridge_claim": False,
            "matrix_scalar_equalities": len(checkpoints),
            "ordinary_vs_kernel_tree_decisions": decisions,
            "all_real_argument": "rho=2^(14h-49) increases strictly; reconstruction derivative in rho is 7(s+b)/[(s-b)(1+rho)^2]>0. Mapped thresholds give the identical total tree, including null cells.",
            "scope": "Matched realization of this public tree. No kernel or geometry superiority claim."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("tree_checks_result.json"))
    args = parser.parse_args()
    descendants = complete_tree(3)
    # Four task regions at the second tree level; cells 3 and 5 are empty.
    masses = [F(1, 8), F(1, 8), F(1, 4), F(0), F(1, 4), F(0), F(1, 8), F(1, 8)]
    labels = [0, 0, 1, 1, 0, 0, 1, 1]
    hist = tuple((p * (1 - y), p * y) for p, y in zip(masses, labels))
    nodes = aggregate(descendants, hist)
    second = sum((p1 for p0, p1 in hist), F(0))
    assert sum(masses) == 1 and second == F(1, 2)
    books2 = codebooks(tuple(F(i, 4) for i in range(5)), 3)
    books4 = codebooks(tuple(F(i, 5) for i in range(6)), 4, True)
    assert len(books2) == 55 and len(books4) == 210
    exact2, count2, detail2 = solve_family(descendants, nodes, second, books2, F(2), 8)
    exact4, count4, detail4 = solve_family(descendants, nodes, second, books4, F(4), 4)
    for r, solutions in ((F(2), exact2), (F(4), exact4)):
        for m, row in solutions.items():
            direct = direct_risk(hist, descendants, row["witness"], row["codebook"], r)
            assert direct == row["risk_estimate"]
    assert exact2[1]["risk_estimate"] == F(1, 4)
    assert exact2[4]["risk_estimate"] == F(11, 48)
    assert exact2[8]["risk_estimate"] == exact2[4]["risk_estimate"]
    assert exact4[1]["risk_estimate"] == exact4[2]["risk_estimate"] == F(1, 4)
    assert exact4[4]["risk_estimate"] == F(4, 25)
    # Independent all-node perturbations. No consistency/positivity repair.
    all_node_noise = {v: (F((3 * v) % 7 - 3, 4096), F((5 * v) % 7 - 3, 4096))
                      for v in descendants}
    noisy_nodes = {v: (nodes[v][0] + e0, nodes[v][1] + e1)
                   for v, (e0, e1) in all_node_noise.items()}
    noisy_second = second + F(1, 4096)
    noisy4, noisy_count4, _ = solve_family(descendants, noisy_nodes, noisy_second, books4, F(4), 4)
    inconsistent = [v for v in range(1, 8)
                    if noisy_nodes[v] != tuple(noisy_nodes[2 * v][j] + noisy_nodes[2 * v + 1][j] for j in (0, 1))]
    assert inconsistent
    assert any(min(pair) < 0 for pair in noisy_nodes.values())
    for m, row in noisy4.items():
        true_risk = direct_risk(hist, descendants, row["witness"], row["codebook"], F(4))
        allowance = F(1 + 6 * m, 4096)
        assert abs(true_risk - row["risk_estimate"]) <= allowance
        assert true_risk - exact4[m]["risk_estimate"] <= 2 * allowance
        row["known_public_law_risk"] = true_risk
        row["deterministic_uniform_allowance"] = allowance
    # A different, leaf-consistent perturbation fixture is a separate design.
    noisy_leaf = tuple((p0 + F((i % 3) - 1, 8192), p1 + F(1 - (i % 3), 8192))
                       for i, (p0, p1) in enumerate(hist))
    leaf_nodes = aggregate(descendants, noisy_leaf)
    leaf_solutions, leaf_counts, _ = solve_family(descendants, leaf_nodes, second, books4, F(4), 4)
    # A full-row Bernoulliized-cost objective is deliberately different on
    # inconsistent all-node moments. Search a finite public stress fixture to
    # exhibit this distinction without changing any main-law input.
    alternative_witness = None
    for bump in (F(1, 8), F(-1, 8), F(1, 2), F(-1, 2)):
        stress = dict(nodes)
        stress[2] = (stress[2][0], stress[2][1] + bump)
        common, _, _ = solve_family(descendants, stress, second, books4, F(4), 4, False)
        alternative = {}
        for bi, g in enumerate(books4):
            raw = costs(stress, g, F(4))
            full = {v: tuple(x + stress[v][1] for x in row) for v, row in raw.items()}
            sol, _ = prune_one(descendants, full, 4)
            for m, row in sol.items():
                key = (row["cost"], row["used_leaves"], bi)
                if m not in alternative or key < alternative[m][0]:
                    alternative[m] = (key, row, bi)
        for m in range(1, 5):
            a = alternative[m]
            if (common[m]["witness"], common[m]["codebook_id"]) != (a[1]["witness"], a[2]):
                alternative_witness = {"node": 2, "B_bump": bump, "budget": m,
                    "common_second_moment_solution": common[m],
                    "full_row_solution": {**a[1], "codebook_id": a[2], "codebook": books4[a[2]]}}
                break
        if alternative_witness:
            break
    assert alternative_witness is not None
    # Degenerate cases: zero privacy, one cell, all-zero moments, repeated
    # codebook entries, all-null subtrees, and m beyond the finest resolution.
    zero_priv, _, _ = solve_family(descendants, nodes, second, books2, F(1), 8)
    assert all(row["risk_estimate"] == F(1, 4) for row in zero_priv.values())
    one_desc = complete_tree(0)
    one, _, _ = solve_family(one_desc, {1: (F(1, 2), F(1, 2))}, F(1, 2), books2, F(2), 3)
    assert all(row["risk_estimate"] == F(1, 4) and row["used_leaves"] == 1 for row in one.values())
    zeros, _, _ = solve_family(descendants, {v: (F(0), F(0)) for v in descendants}, F(0), books2, F(2), 8)
    assert all(row["cost"] == 0 and row["used_leaves"] == 1 for row in zeros.values())
    moment_checks = direct_moment_check(books2, F(2)) + direct_moment_check(books4, F(4)) + direct_moment_check(books2, F(1))
    csmall = complexity(3, 4, books4)
    assert csmall["node_action_evaluations"] == count4["node_action_evaluations"]
    assert csmall["split_pair_evaluations"] == count4["split_pair_evaluations"]
    assert csmall["exhaustive_pruning_action_candidates"] == count4["exhaustive_candidates"]
    # Informative finite-n allowance: a deterministic power calculation, not
    # the claim that the public-law fixture is an iid privately fitted sample.
    n, tnoise, qnoise, estat = 1000000, 160, F(15, 16), F(1, 320)
    family_size = csmall["exhaustive_pruning_action_candidates"]
    stat_fail = F(2 * family_size) / exp_lower(2 * n * estat * estat)
    noise_fail = (2 * len(descendants) + 1) * 2 * qnoise ** (tnoise + 1) / (1 + qnoise)
    assert stat_fail < F(1, 200) and noise_fail < F(1, 200)
    radius = estat + F((2 * 4 + 1) * tnoise, n)
    gain = F(1, 4) - F(4, 25)
    assert 2 * radius < F(1, 100) and gain - 2 * radius > F(8, 100)
    result = {
        "status": "passed", "arithmetic": "Python standard-library Fraction; no floating tolerances",
        "scope": "Deterministic public finite-law/algorithm validation and analytic finite-sample certificate-power calculation. No sampled application assessment and no private training sampler implementation.",
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "public_law": {"H": list(range(8)), "masses": masses, "Y": labels,
                       "empty_finest_cells": [3, 5], "public_tree": "complete depth-3 ordered threshold tree", "second_moment": second},
        "r2": {"r": F(2), "grid": [F(i, 4) for i in range(5)], "codebook_count": len(books2),
               "solutions": exact2, "checks": count2},
        "r4": {"r": F(4), "grid": [F(i, 5) for i in range(6)], "extra_codebook": [F(1, 2)],
               "codebook_count": len(books4), "solutions": exact4, "checks": count4},
        "all_node_fixture": {"noise": all_node_noise, "second_moment_noise": F(1, 4096),
                             "inconsistent_internal_nodes": inconsistent, "solutions": noisy4, "checks": noisy_count4,
                             "noise_is_private_draw": False},
        "leaf_consistent_fixture": {"solutions": leaf_solutions, "checks": leaf_counts, "noise_is_private_draw": False},
        "inconsistent_objective_counterexample": alternative_witness,
        "row_loss_and_query_privacy": {"exact_row_loss_equalities": moment_checks,
                                       "privacy_ratio_scope": "Every action pair/output for every declared codebook, including null input cells. This checks query laws, not a floating-point random sampler."},
        "sensitivity": sensitivity_checks(descendants),
        "degeneracies_passed": ["epsilon=0", "one finest cell", "budget exceeds finest leaves", "all zero moments", "repeated codebook values", "empty cells", "negative noisy coordinates", "inconsistent node moments"],
        "matched_ordinary_kernel_tree": matched_tree_check(descendants),
        "resource_counts": [csmall, complexity(10, 4, books4), complexity(10, 16, books4)],
        "finite_n_power_calculation": {
            "n": n, "training_mechanism_for_bound": "Independent integer two-sided geometric noise on all node counts and a separate Y-squared count, q=15/16, alpha=9*log(16/15). Binary records only for this discrete formulation.",
            "query_privacy": "epsilon=log(4)", "statistical_family_cardinality_upper_bound": family_size,
            "statistical_uniform_radius": estat, "statistical_failure_upper": stat_fail,
            "integer_noise_threshold": tnoise, "noise_failure_upper": noise_fail,
            "total_uniform_risk_radius_m4": radius,
            "exact_law_gain_m4_over_m1": gain,
            "baseline_lower_minus_predictor_upper_if_centers_equal_fixture": gain - 2 * radius,
            "class_gain_upper_for_m2_if_centers_equal_fixture": 2 * radius,
            "decision": "The displayed simultaneous radius would certify gain >.08 for the m4 fixture and exclude gain >=.01 for m2 if privatized empirical centers equal these public-law centers. This is a power calculation, not an observed iid confidence claim.",
            "protected_complete_release": "All noisy moments, learned pruning/actions/codebook, estimates, and bounds are postprocessing of the single protected moment release; fresh query output is separately epsilon-LDP conditional on that release."}
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(pack(result), indent=2) + "\n")
    print(json.dumps({"status": result["status"], "output": str(args.output),
                      "r2_candidates": count2["exhaustive_candidates"],
                      "r4_candidates": count4["exhaustive_candidates"],
                      "r4_risks": [str(exact4[m]["risk_estimate"]) for m in range(1, 5)],
                      "radius": str(radius), "gain_lower_power": str(gain - 2 * radius)}))


if __name__ == "__main__":
    main()
