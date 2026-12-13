#!/usr/bin/env python3
"""Exact I/O reference for protected public-tree moments and query messages.

The arithmetic is standard-library Fraction/integer arithmetic. Sampling uses
secrets.randbelow and is analyzed under an ideal independent uniform-integer
primitive. This file does not certify the operating system's entropy source,
hardware side channels, exposed sampler timing, or arbitrary PRNG replacements.
Only released noisy statistics and their public postprocessing may be exposed.

Running this file performs small exact law/inequality checks and ONE execution
smoke on fixed public inputs. It does not sample an iid study, estimate privacy,
measure utility/confidence, or rerun tree_checks' exhaustive main experiment.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
import secrets
from fractions import Fraction as F

import tree_checks as tree


SCHEMA = "exact-tree-release-v1"


def _fraction(x):
    if isinstance(x, float):
        raise TypeError("Use exact Fraction, integer, or rational-string inputs.")
    return F(x)


def _probability(x):
    x = _fraction(x)
    if not 0 < x < 1:
        raise ValueError("A strict rational probability in (0,1) is required.")
    return x


def _public_tree(descendants):
    """Validate the public heap-labelled finite routing tree; read no records."""
    if 1 not in descendants:
        raise ValueError("Missing public root.")
    desc = {int(v): tuple(cells) for v, cells in descendants.items()}
    seen = set()

    def visit(v, depth):
        if v in seen or v not in desc:
            raise ValueError("Invalid public tree.")
        seen.add(v)
        cells = desc[v]
        if not cells or len(set(cells)) != len(cells):
            raise ValueError("Public terminal cell identifiers must be distinct.")
        children = (2 * v in desc, 2 * v + 1 in desc)
        if children == (False, False):
            if len(cells) != 1:
                raise ValueError("A terminal node must identify one finest cell.")
            return depth + 1
        if children != (True, True):
            raise ValueError("Contract unary nodes before using this API.")
        left, right = desc[2 * v], desc[2 * v + 1]
        if set(left) & set(right) or set(left) | set(right) != set(cells):
            raise ValueError("Children do not partition the public node region.")
        return max(visit(2 * v, depth + 1), visit(2 * v + 1, depth + 1))

    path_nodes = visit(1, 0)
    if seen != set(desc):
        raise ValueError("Unreachable public nodes.")
    encoded = json.dumps({str(v): list(desc[v]) for v in sorted(desc)},
                         sort_keys=True, separators=(",", ":")).encode()
    return desc, path_nodes, hashlib.sha256(encoded).hexdigest()


def quantize_target(y, Q):
    """Nearest 1/Q grid point; exact half ties go to the smaller grid value."""
    y = _fraction(y)
    if not isinstance(Q, int) or Q < 1 or not 0 <= y <= 1:
        raise ValueError("Require Q>=1 and 0<=y<=1.")
    z = y * Q
    whole, rem = divmod(z.numerator, z.denominator)
    return whole + int(2 * rem > z.denominator)


def geometric_count(beta):
    """P(G=t)=(1-beta)*beta**t on t>=0; no seed or trace is returned."""
    beta = _probability(beta)
    count = 0
    while secrets.randbelow(beta.denominator) < beta.numerator:
        count += 1
    return count


def two_sided_geometric(beta):
    """Exact difference-of-geometric sampler in the uniform-integer model."""
    return geometric_count(beta) - geometric_count(beta)


def geometric_mass(beta, z):
    beta = _probability(beta)
    if not isinstance(z, int):
        raise ValueError("Integer noise value required.")
    return (1 - beta) * beta ** abs(z) / (1 + beta)


def geometric_tail(beta, max_abs):
    """Exact P(|Z|>max_abs), including max_abs=0."""
    beta = _probability(beta)
    if not isinstance(max_abs, int) or max_abs < 0:
        raise ValueError("Nonnegative integer threshold required.")
    return 2 * beta ** (max_abs + 1) / (1 + beta)


def geometric_noise_bound(beta, coordinates, failure):
    beta, failure = _probability(beta), _probability(failure)
    if not isinstance(coordinates, int) or coordinates < 1:
        raise ValueError("Positive public coordinate count required.")

    def valid(t):
        return coordinates * geometric_tail(beta, t) <= failure

    if valid(0):
        t = 0
    else:
        lo, hi = 0, 1
        while not valid(hi):
            lo, hi = hi, 2 * hi
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if valid(mid):
                hi = mid
            else:
                lo = mid
        t = hi
    return {"max_absolute_integer_noise": t,
            "coordinates": coordinates,
            "failure_requested": failure,
            "failure_upper": coordinates * geometric_tail(beta, t),
            "tail_event": "all coordinate noises have absolute value <= threshold"}


def beta_for_budget(sensitivity, alpha):
    """Delta*log(1/beta)<=alpha by log(1+x)<=x; no floating logarithm."""
    alpha = _fraction(alpha)
    if not isinstance(sensitivity, int) or sensitivity < 1 or alpha <= 0:
        raise ValueError("Positive integer sensitivity and rational budget required.")
    return F(sensitivity) / (F(sensitivity) + alpha)


def _integer_moments(records, desc, Q, include_second_moment):
    """Internal raw computation; no logging, diagnostics, or record output."""
    if not isinstance(Q, int) or Q < 1 or not records:
        raise ValueError("Require a positive public Q and nonempty fixed-size data.")
    a = {v: 0 for v in desc}
    b = {v: 0 for v in desc}
    t = 0
    allowed = set(desc[1])
    for h, y_integer in records:
        if h not in allowed or not isinstance(y_integer, int) or not 0 <= y_integer <= Q:
            raise ValueError("Record outside the declared public input/target domain.")
        for v, cells in desc.items():
            if h in cells:
                a[v] += (Q - y_integer) * Q
                b[v] += y_integer * Q
        if include_second_moment:
            t += y_integer * y_integer
    return a, b, t


def release_moments(records, descendants, Q, beta, include_second_moment=False):
    """Expose only noisy counts and public mechanism metadata.

    Adjacency is replacement at fixed public n on the declared valid domain.
    Record validation errors outside that domain are not a DP abort protocol.
    Runtime, internal random calls, and raw variables are outside the released
    interface. Do not publish them or serialize the entire interpreter state.
    """
    desc, d, signature = _public_tree(descendants)
    beta = _probability(beta)
    records = tuple(records)
    a, b, t = _integer_moments(records, desc, Q, include_second_moment)
    delta = (2 * d + int(include_second_moment)) * Q * Q
    noisy = {v: (a[v] + two_sided_geometric(beta),
                 b[v] + two_sided_geometric(beta)) for v in sorted(desc)}
    noisy_t = t + two_sided_geometric(beta) if include_second_moment else None
    return {"schema": SCHEMA,
            "public": {"sample_size": len(records), "target_grid_Q": Q,
                       "scale": len(records) * Q * Q,
                       "maximum_path_nodes": d, "node_count": len(desc),
                       "tree_sha256": signature,
                       "includes_second_moment": bool(include_second_moment),
                       "integer_l1_sensitivity": delta, "geometric_beta": beta,
                       "pure_dp_likelihood_factor": beta ** (-delta),
                       "pure_dp_alpha_rational_upper": delta * (1 - beta) / beta,
                       "privacy_parameter_exact": f"{delta}*log({beta.denominator}/{beta.numerator})",
                       "randomness_model": "independent ideal uniform integers; execution uses secrets.randbelow",
                       "release_boundary": "noisy counts and public postprocessing only; no random seed, runtime trace, raw counts or records"},
            "noisy_integer_node_moments": noisy,
            "noisy_integer_second_moment": noisy_t}


def normalized_release(release, descendants):
    desc, d, signature = _public_tree(descendants)
    meta = release["public"]
    if release["schema"] != SCHEMA or signature != meta["tree_sha256"]:
        raise ValueError("Released statistics belong to a different public tree.")
    if meta["maximum_path_nodes"] != d or meta["node_count"] != len(desc):
        raise ValueError("Wrong public tree dimensions in the release.")
    scale = meta["sample_size"] * meta["target_grid_Q"] ** 2
    delta = (2 * d + int(meta["includes_second_moment"])) * meta["target_grid_Q"] ** 2
    beta = _probability(meta["geometric_beta"])
    if scale != meta["scale"] or delta != meta["integer_l1_sensitivity"]:
        raise ValueError("Invalid scaling or sensitivity metadata.")
    if meta["pure_dp_likelihood_factor"] != beta ** (-delta):
        raise ValueError("Invalid mechanism likelihood factor.")
    if meta["pure_dp_alpha_rational_upper"] != delta * (1 - beta) / beta:
        raise ValueError("Invalid rational budget bound.")
    noisy = release["noisy_integer_node_moments"]
    if set(noisy) != set(desc) or any(len(pair) != 2 or any(not isinstance(x, int) for x in pair)
                                     for pair in noisy.values()):
        raise ValueError("Invalid released count vector.")
    nodes = {v: (F(pair[0], scale), F(pair[1], scale)) for v, pair in noisy.items()}
    t = release["noisy_integer_second_moment"]
    if meta["includes_second_moment"]:
        if not isinstance(t, int):
            raise ValueError("Missing released second moment.")
        return nodes, F(t, scale)
    if t is not None:
        raise ValueError("Unexpected second moment in training-only release.")
    return nodes, F(0)


def _public_family(books, r, budget):
    books = tuple(tuple(_fraction(x) for x in g) for g in books)
    r = _fraction(r)
    if r < 1 or not isinstance(budget, int) or budget < 1 or not books:
        raise ValueError("Invalid public model family.")
    for g in books:
        if not g or any(not 0 <= x <= 1 for x in g) or tuple(sorted(g)) != g:
            raise ValueError("Require nonempty sorted bounded codebooks.")
    return books, r


def select_from_release(release, descendants, books, r, budget):
    """Exact postprocessing; deliberately does not enumerate all prunings."""
    books, r = _public_family(books, r, budget)
    nodes, t = normalized_release(release, descendants)
    solutions, counts, _ = tree.solve_family(descendants, nodes, t, books, r, budget,
                                            exhaustive=False)
    return {"selected": solutions[budget], "public_budget": budget,
            "public_r": r, "public_codebooks": books,
            "arithmetic_counts": counts,
            "source_tree_sha256": release["public"]["tree_sha256"]}


def _model_assignment(descendants, model, h):
    if h not in descendants[1]:
        raise ValueError("Query outside the declared public routing domain.")
    matches = [a for v, a in model["witness"] if h in descendants[v]]
    if len(matches) != 1:
        raise ValueError("Witness does not give a total unique leaf assignment.")
    return matches[0]


def rr_probabilities(k, preferred, r):
    r = _fraction(r)
    if r < 1 or not isinstance(k, int) or k < 1 or not 0 <= preferred < k:
        raise ValueError("Invalid randomized-response parameters.")
    return tuple((r if j == preferred else F(1)) / (k + r - 1) for j in range(k))


def sample_rr_index(k, preferred, r):
    """Integer weights give the exact rational RR law; no private index leaked."""
    probs = rr_probabilities(k, preferred, r)
    r = _fraction(r)
    p, q = r.numerator, r.denominator
    u = secrets.randbelow(p + (k - 1) * q)
    for j in range(k):
        weight = p if j == preferred else q
        if u < weight:
            return j
        u -= weight
    raise AssertionError((probs, "Unreachable integer-weight sampler state"))


def sample_private_prediction(descendants, selected, h):
    """Release one message and its decode, both from the same RR draw."""
    model = selected["selected"]
    preferred = _model_assignment(descendants, model, h)
    z = sample_rr_index(len(model["codebook"]), preferred, selected["public_r"])
    return {"message": z, "decoded_prediction": model["codebook"][z]}


def hoeffding_radius(n, failure, multiplicity=1, fractional_bits=20, terms=96):
    """Certify multiplicity*exp(-2*n*radius**2)<=failure using a Taylor sum.

    multiplicity=1 gives a one-sided pointwise radius; 2 gives two-sided;
    2*M gives the full finite-family two-sided radius. Radius search and
    verification use rational/integer comparisons only.
    """
    failure = _probability(failure)
    if not isinstance(n, int) or n < 1 or not isinstance(multiplicity, int) or multiplicity < 1:
        raise ValueError("Positive sample size and tail multiplicity required.")
    if fractional_bits < 0 or terms < 1:
        raise ValueError("Invalid public numerical precision.")
    target = F(multiplicity) / failure
    lo, hi = 0, 1
    while tree.exp_lower(F(hi), terms) < target:
        lo, hi = hi, 2 * hi
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if tree.exp_lower(F(mid), terms) >= target:
            hi = mid
        else:
            lo = mid
    denominator = 1 << fractional_bits
    squared_ceiling = (hi * denominator * denominator + 2 * n - 1) // (2 * n)
    numerator = math.isqrt(squared_ceiling)
    if numerator * numerator < squared_ceiling:
        numerator += 1
    radius = F(numerator, denominator)
    exponent = 2 * n * radius * radius
    lower = tree.exp_lower(exponent, terms)
    if lower < target:
        raise ArithmeticError("Outward radius did not satisfy its exact proof.")
    return {"radius": radius, "n": n, "failure_requested": failure,
            "multiplicity": multiplicity, "fractional_bits": fractional_bits,
            "positive_taylor_degree": terms, "exponent": exponent,
            "exp_lower": lower, "failure_upper": F(multiplicity) / lower}


def _clip(x):
    return min(F(1), max(F(0), x))


def _noisy_model_risk(nodes, t, model, r):
    rows = tree.row_moments(model["codebook"], r)
    return t + sum((rows[a][1] * nodes[v][0]
                    + (rows[a][1] - 2 * rows[a][0]) * nodes[v][1]
                    for v, a in model["witness"]), F(0))


def assessment_endpoints(release, descendants, books, r, budget, trained_model,
                         failure_lower=F(1, 100), failure_upper=F(1, 100),
                         failure_noise=F(1, 100), original_targets_on_grid=True,
                         class_approximation_error=F(0)):
    """Protected postprocessing for an independently frozen fitted model.

    Coverage requires fresh iid assessment records independent of training.
    The class lower is dimension-free in its sampling radius. The selected
    upper is pointwise conditional on the frozen training release. A different
    model selected on these assessment data needs uniform upper calibration.
    """
    if not release["public"]["includes_second_moment"]:
        raise ValueError("Assessment requires the separately released Y-squared moment.")
    books, r = _public_family(books, r, budget)
    nodes, t = normalized_release(release, descendants)
    model = trained_model["selected"]
    if trained_model["source_tree_sha256"] != release["public"]["tree_sha256"]:
        raise ValueError("Fitted model and assessment use different public trees.")
    if trained_model["public_r"] != r or model["codebook"] not in books:
        raise ValueError("Fitted model outside the declared query/codebook family.")
    if len(model["witness"]) > budget:
        raise ValueError("Fitted model exceeds the declared leaf budget.")
    for h in descendants[1]:
        _model_assignment(descendants, model, h)
    selected = select_from_release(release, descendants, books, r, budget)
    noisy_min = selected["selected"]["risk_estimate"]
    noisy_risk = _noisy_model_risk(nodes, t, model, r)
    meta = release["public"]
    tail = geometric_noise_bound(meta["geometric_beta"], 2 * len(descendants) + 1,
                                failure_noise)
    eta = F((2 * budget + 1) * tail["max_absolute_integer_noise"], meta["scale"])
    lower = hoeffding_radius(meta["sample_size"], failure_lower)
    upper = hoeffding_radius(meta["sample_size"], failure_upper)
    target_error = F(0) if original_targets_on_grid else F(1, meta["target_grid_Q"])
    approximation = _fraction(class_approximation_error)
    if approximation < 0:
        raise ValueError("The public class-approximation correction must be nonnegative.")
    finite_lower = _clip(noisy_min - eta - lower["radius"] - target_error)
    class_lower = _clip(noisy_min - eta - lower["radius"] - target_error - approximation)
    fitted_upper = _clip(noisy_risk + eta + upper["radius"] + target_error)
    return {"finite_grid_class_lower": finite_lower,
            "larger_class_lower_if_approximation_proved": class_lower,
            "frozen_predictor_upper": fitted_upper,
            "noisy_finite_family_optimum": noisy_min,
            "noisy_frozen_predictor_risk": noisy_risk,
            "uniform_noise_risk_allowance": eta,
            "original_target_quantization_allowance": target_error,
            "public_class_approximation_allowance": approximation,
            "noise_bound": tail, "lower_radius_proof": lower,
            "upper_radius_proof": upper,
            "joint_failure_upper": _fraction(failure_lower) + _fraction(failure_upper) + _fraction(failure_noise),
            "coverage_conditions": "fresh iid assessment independent of the frozen training release; valid public tree/family; exact protected I/O mechanism; proved approximation correction if larger-class bound used",
            "privacy": "postprocessing of the complete protected assessment vector; no additional record access",
            "not_claimed": "No probability conditional on acceptance; no confidence assertion for the deterministic smoke inputs."}


class CheckLog:
    def __init__(self):
        self.counts = {}
        self.rejections = []

    def require(self, condition, group):
        if not condition:
            raise AssertionError(group)
        self.counts[group] = self.counts.get(group, 0) + 1

    def rejects(self, name, fn):
        try:
            fn()
        except (ValueError, TypeError, AssertionError, ArithmeticError):
            self.rejections.append({"case": name, "rejected": True})
        else:
            raise AssertionError("Corruption was accepted: " + name)


def independent_checks():
    """Small deterministic checks; no exhaustive predictor enumeration."""
    log = CheckLog()
    # Derive the difference-of-geometric pmf by summing a rational geometric
    # series, separately from the sampling procedure and closed-form helper.
    for beta in (F(1, 3), F(3, 4), F(20, 21)):
        log.require(geometric_mass(beta, 0) + 2 * (1 - beta) * beta / ((1 + beta) * (1 - beta)) == 1,
                    "noise_normalization")
        for z in range(-8, 9):
            convolution = (1 - beta) ** 2 * beta ** abs(z) / (1 - beta * beta)
            log.require(convolution == geometric_mass(beta, z), "difference_sampler_law")
            for shift in range(-4, 5):
                log.require(geometric_mass(beta, z) <= beta ** (-abs(shift)) * geometric_mass(beta, z - shift),
                            "coordinate_likelihood_ratio")
        for t in range(9):
            finite = sum((geometric_mass(beta, z) for z in range(-t, t + 1)), F(0))
            log.require(1 - finite == geometric_tail(beta, t), "exact_noise_tail")
        tail = geometric_noise_bound(beta, 15, F(1, 100))
        log.require(tail["failure_upper"] <= F(1, 100), "union_noise_envelope")
        t = tail["max_absolute_integer_noise"]
        if t:
            log.require(15 * geometric_tail(beta, t - 1) > F(1, 100), "minimal_integer_envelope")

    # Independently form single-record Q^2-scaled contributions, including an
    # unbalanced tree. Compare the exact replacement maxima to the contract.
    sensitivity_rows = []
    for name, desc in (("complete_depth2", tree.complete_tree(2)),
                       ("unbalanced", {1: (0, 1, 2), 2: (0,), 3: (1, 2), 6: (1,), 7: (2,)}),
                       ("single_cell", tree.complete_tree(0))):
        desc, d, _ = _public_tree(desc)
        Q = 2
        records = tuple(itertools.product(desc[1], range(Q + 1)))

        def contribution(record, include_t):
            h, j = record
            out = []
            for v in sorted(desc):
                if h in desc[v]:
                    out.extend((Q * Q - j * Q, j * Q))
                else:
                    out.extend((0, 0))
            if include_t:
                out.append(j * j)
            return tuple(out)

        for include_t in (False, True):
            delta = (2 * d + int(include_t)) * Q * Q
            beta = beta_for_budget(delta, F(1))
            maxima, attained = 0, None
            for record in records:
                aa, bb, tt = _integer_moments((record,), desc, Q, include_t)
                actual = tuple(z for v in sorted(desc) for z in (aa[v], bb[v]))
                if include_t:
                    actual += (tt,)
                log.require(actual == contribution(record, include_t), "actual_integer_moment_scaling")
            for old, new in itertools.product(records, repeat=2):
                x, xp = contribution(old, include_t), contribution(new, include_t)
                norm = sum(abs(a - b) for a, b in zip(x, xp))
                if norm > maxima:
                    maxima, attained = norm, (x, xp)
                log.require(norm <= delta, "complete_record_sensitivity")
                # Exact finite output probes complement the all-output proof:
                # the ratio is beta**(sum|u-x'|-sum|u-x|).
                for output in (x, xp, tuple(0 for _ in x)):
                    exponent = sum(abs(u - b) - abs(u - a) for u, a, b in zip(output, x, xp))
                    ratio = beta ** (-exponent)
                    log.require(ratio <= beta ** (-delta), "joint_output_likelihood_ratio")
            log.require(maxima == delta, "sensitivity_attainment")
            log.require(delta * (1 - beta) / beta == 1, "rational_privacy_budget")
            sensitivity_rows.append({"tree": name, "Q": Q, "includes_t": include_t,
                                     "max_path_nodes": d, "sensitivity": maxima,
                                     "neighbor_record_pairs": len(records) ** 2})
            x, xp = attained
            log.rejects("understated_sensitivity_" + name + ("_assessment" if include_t else "_training"),
                        lambda x=x, xp=xp, delta=delta: (
                            (_ for _ in ()).throw(ValueError("Norm exceeds supplied sensitivity"))
                            if sum(abs(a - b) for a, b in zip(x, xp)) > delta - 1 else None))

    for r in (F(1), F(3, 2), F(4)):
        for k in range(1, 5):
            g = tuple(F(i, max(1, k - 1)) for i in range(k))
            for preferred in range(k):
                probs = rr_probabilities(k, preferred, r)
                weights = tuple(r.numerator if j == preferred else r.denominator for j in range(k))
                log.require(tuple(F(w, sum(weights)) for w in weights) == probs, "integer_query_weights")
                log.require(sum(probs, F(0)) == 1, "query_normalization")
                direct_mu = sum((p * x for p, x in zip(probs, g)), F(0))
                direct_nu = sum((p * x * x for p, x in zip(probs, g)), F(0))
                log.require((direct_mu, direct_nu) == tree.row_moments(g, r)[preferred], "query_moment_identity")
                for other in range(k):
                    pother = rr_probabilities(k, other, r)
                    for p, q in zip(probs, pother):
                        log.require(p <= r * q, "all_input_query_ratio")
                for y in (F(0), F(2, 7), F(1)):
                    loss = sum((p * (y - x) ** 2 for p, x in zip(probs, g)), F(0))
                    log.require(loss == y * y + direct_nu * (1 - y) + (direct_nu - 2 * direct_mu) * y,
                                "randomized_loss_decomposition")

    radius_proofs = []
    for n, failure, multiplicity in ((16, F(1, 100), 1), (131072, F(1, 250), 2),
                                     (131072, F(1, 250), 417018)):
        proof = hoeffding_radius(n, failure, multiplicity)
        # Independent direct factorial powers, not tree.exp_lower's recurrence.
        x = proof["exponent"]
        direct = sum((x ** j / math.factorial(j) for j in range(proof["positive_taylor_degree"] + 1)), F(0))
        log.require(direct == proof["exp_lower"], "independent_exponential_enclosure")
        log.require(F(multiplicity) / direct <= failure, "outward_hoeffding_radius")
        radius_proofs.append(proof)

    for Q in (1, 2, 7):
        for j in range(98):
            y = F(j, 97)
            z = F(quantize_target(y, Q), Q)
            log.require(abs(y - z) <= F(1, 2 * Q), "nearest_grid_error")
            for p in (F(0), F(1, 5), F(1, 2), F(1)):
                log.require(abs((y - p) ** 2 - (z - p) ** 2) <= F(1, Q),
                            "original_target_loss_allowance")
    log.rejects("zero_noise_beta", lambda: geometric_mass(F(0), 0))
    log.rejects("unit_noise_beta", lambda: geometric_mass(F(1), 0))
    log.rejects("invalid_query_ratio", lambda: rr_probabilities(2, 0, F(1, 2)))
    log.rejects("invalid_query_index", lambda: rr_probabilities(2, 2, F(4)))
    log.rejects("floating_public_probability", lambda: geometric_mass(0.75, 0))
    log.rejects("out_of_range_target", lambda: quantize_target(F(3, 2), 2))
    log.rejects("false_zero_hoeffding_radius", lambda: (
        (_ for _ in ()).throw(ArithmeticError("Taylor inequality fails"))
        if tree.exp_lower(F(0)) < F(100) else None))
    return {"deterministic_check_counts": log.counts,
            "total_deterministic_checks": sum(log.counts.values()),
            "targeted_rejection_count": len(log.rejections),
            "targeted_rejections": log.rejections,
            "sensitivity_checks": sensitivity_rows,
            "radius_proofs": radius_proofs,
            "formal_scope": "Finite arithmetic checks support explicit proofs: product-geometric likelihood bound, all-input RR ratios, Hoeffding/Taylor containment. Finite probes do not alone prove privacy on infinite noise support."}


def execution_smoke():
    """One tiny public deterministic fixture; genuine system randomness only."""
    desc = tree.complete_tree(1)
    _, d, _ = _public_tree(desc)
    Q, n, r, budget = 2, 16, F(4), 2
    # Fixed public inputs; no claimed iid data sampling or assessment experiment.
    train_records = ((0, 0), (1, 2), (0, 1), (1, 1)) * 4
    assessment_records = ((1, 2), (0, 0), (1, 1), (0, 1)) * 4
    books = tree.codebooks((F(0), F(1, 2), F(1)), 2)
    beta_t = beta_for_budget(2 * d * Q * Q, F(1))
    beta_a = beta_for_budget((2 * d + 1) * Q * Q, F(1))
    training = release_moments(train_records, desc, Q, beta_t, False)
    selected = select_from_release(training, desc, books, r, budget)
    assessment = release_moments(assessment_records, desc, Q, beta_a, True)
    endpoints = assessment_endpoints(assessment, desc, books, r, budget, selected,
                                    class_approximation_error=F(1, 16))
    private_query = sample_private_prediction(desc, selected, 0)
    # Structural checks only: this single random outcome cannot validate a
    # frequency, risk guarantee, confidence level, or empirical DP parameter.
    assert 0 <= endpoints["frozen_predictor_upper"] <= 1
    assert 0 <= endpoints["finite_grid_class_lower"] <= 1
    assert 0 <= endpoints["larger_class_lower_if_approximation_proved"] <= 1
    assert private_query["decoded_prediction"] == selected["selected"]["codebook"][private_query["message"]]
    assert set(training) == {"schema", "public", "noisy_integer_node_moments", "noisy_integer_second_moment"}
    assert set(private_query) == {"message", "decoded_prediction"}
    return {"status": "executed_once",
            "purpose": "I/O and exact-arithmetic smoke on fixed public inputs; no study or utility/confidence estimate",
            "public_sample_sizes": {"training": n, "assessment": n},
            "protected_interface": "Only noisy statistics, public mechanism metadata, selected public-family model, endpoint postprocessing, and one randomized query message plus its decode are recorded.",
            "randomness": "secrets.randbelow; no deterministic seed supplied or retained",
            "uniform_primitive_assumption": "Formal sampler laws assume independent exact uniform integers. OS entropy, hardware timing and random-call traces are outside this audit.",
            "public_codebook_count": len(books),
            "privacy_interpretation": "For fixed disjoint roles, full offline release is at most pure alpha=1 in the specified I/O model; the one query draw is epsilon=log(4)-LDP on all routed cells. The fixture itself is public.",
            "training_release": training, "selected_model": selected,
            "assessment_release": assessment, "certificate_postprocessing": endpoints,
            "one_query_output": private_query,
            "iid_confidence_claim_for_this_execution": False,
            "utility_experiment": False,
            "large_pruning_enumeration_run": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("exact_release_result.json"))
    parser.add_argument("--checks-only", action="store_true",
                        help="Run deterministic checks without a new system-randomness smoke.")
    args = parser.parse_args()
    checks = independent_checks()
    smoke = None if args.checks_only else execution_smoke()
    result = {"schema": "exact-tree-release-checks-v1", "status": "passed",
              "scope": "Exact privacy-law/arithmetic reference and bounded execution smoke; no new application study or measured privacy/confidence guarantee",
              "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "tree_checks_sha256": hashlib.sha256(Path(tree.__file__).read_bytes()).hexdigest(),
              "imports": "tree_checks primitives only; its main/exhaustive experiment is never invoked",
              "checks": checks, "execution_smoke": smoke,
              "limitations": [
                  "Formal pure privacy is conditional on the stated ideal uniform-integer primitive and complete I/O boundary.",
                  "No release of seeds, internal random draws, sampler timing/resource traces, raw moments, individual records or private failure locations is authorized by this reference.",
                  "Unbounded geometric sampling is not capped; expected runtime is finite but no deterministic runtime bound is claimed.",
                  "Quantized-target adaptation adds at most 1/Q to absolute-risk endpoints unless the original targets already lie on the grid.",
                  "Assessment coverage requires iid records independent of the frozen fitted model; the fixed public smoke inputs do not establish that claim.",
                  "A repeated query about one protected input requires the appropriate local-privacy composition.",
                  "A rerun without --checks-only draws a new smoke release and changes the output report; no private deterministic seed is used."]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(tree.pack(result), indent=2) + "\n")
    print(json.dumps({"status": "passed", "output": str(args.output),
                      "deterministic_checks": checks["total_deterministic_checks"],
                      "targeted_rejections": checks["targeted_rejection_count"],
                      "system_randomness_smoke": smoke is not None,
                      "substantive_experiment": False}))


if __name__ == "__main__":
    main()
