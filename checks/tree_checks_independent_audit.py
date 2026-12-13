#!/usr/bin/env python3
"""Independent exact review of tree_checks_result.json; no producer imports.

Enumeration expands frontier partitions and evaluates explicit channel losses.
No Bellman minimization or node-moment coefficient formula is imported.
This is deterministic checking of public fixtures, not private sampling.
"""
from fractions import Fraction as Q
from itertools import combinations_with_replacement, product
from pathlib import Path
from collections import Counter
import hashlib
import json
import math

HERE = Path(__file__).resolve().parent
CHECKS = Counter()


def require(ok, name):
    if not ok:
        raise AssertionError(name)
    CHECKS[name] += 1


def unpack(x):
    if isinstance(x, dict):
        if 'numerator' in x and 'denominator' in x:
            return Q(x['numerator'], x['denominator'])
        return {k: unpack(v) for k, v in x.items()}
    if isinstance(x, list):
        return [unpack(v) for v in x]
    return x


def books(step, kmax, extra=False):
    grid = [Q(i, step) for i in range(step + 1)]
    result = [g for k in range(1, kmax + 1)
              for g in combinations_with_replacement(grid, k)]
    if extra and (Q(1, 2),) not in result:
        result.append((Q(1, 2),))
    return result


def partitions():
    # Expand a frontier by one split, rather than recursively minimizing
    # or taking Cartesian products of optimizers for left and right children.
    seen = {(1,)}
    queue = [(1,)]
    while queue:
        current = queue.pop()
        for j, v in enumerate(current):
            if v >= 8:
                continue
            child = current[:j] + (2*v, 2*v+1) + current[j+1:]
            if child not in seen:
                seen.add(child)
                queue.append(child)
    return sorted(seen)


def cells(v):
    # Binary-prefix ancestry of each finest leaf, independent of aggregation.
    answer = []
    for i in range(8):
        p = i + 8
        while p > v:
            p //= 2
        if p == v:
            answer.append(i)
    return answer


def explicit_losses(g, r, a):
    weights = [(r if j == a else Q(1)) / (len(g) + r - 1)
               for j in range(len(g))]
    require(sum(weights) == 1, 'channel_normalization')
    loss0 = sum((p*z*z for p, z in zip(weights, g)), Q(0))
    loss1 = sum((p*(1-z)*(1-z) for p, z in zip(weights, g)), Q(0))
    require(0 <= loss0 <= 1 and 0 <= loss1 <= 1,
            'coefficient_bounds_via_endpoint_losses')
    return loss0, loss1


def enumerate_family(node_ab, common_t, catalog, r, cap, full_rows=False):
    minima = {}
    visits = 0
    partition_set = [p for p in partitions() if len(p) <= cap]
    for g in catalog:
        endpoints = [explicit_losses(g, r, a) for a in range(len(g))]
        rows = {v: [ab[0]*l0 + ab[1]*(l1 if full_rows else l1-1)
                    for l0, l1 in endpoints]
                for v, ab in node_ab.items()}
        den = math.lcm(*(x.denominator for row in rows.values() for x in row))
        rows_int = {v: [int(x*den) for x in row] for v, row in rows.items()}
        for pruning in partition_set:
            t = len(pruning)
            for actions in product(range(len(g)), repeat=t):
                visits += 1
                total = sum(rows_int[v][a] for v, a in zip(pruning, actions))
                value = Q(total, den) + (0 if full_rows else common_t)
                if t not in minima or value < minima[t]:
                    minima[t] = value
    return {m: min(x for t, x in minima.items() if t <= m)
            for m in range(1, cap+1)}, visits


def witness_risk(row, masses, labels, r):
    g = tuple(row['codebook'])
    covered = []
    risk = Q(0)
    for v, a in row['witness']:
        require(0 <= a < len(g), 'witness_action_range')
        domain = cells(v)
        covered.extend(domain)
        l0, l1 = explicit_losses(g, r, a)
        risk += sum((masses[i]*(l1 if labels[i] else l0) for i in domain), Q(0))
    require(sorted(covered) == list(range(8)), 'witness_partition_totality')
    require(len(row['witness']) == row['used_leaves'], 'witness_leaf_count')
    return risk


def polynomial_counts(depth, cap):
    # A complete subtree is either a single leaf or a pair of complete
    # subtrees. Compute its truncated generating polynomial by height.
    p = [0]*(cap+1)
    p[1] = 1
    for _ in range(depth):
        new = [0]*(cap+1)
        new[1] = 1
        for t in range(2, cap+1):
            new[t] = sum(p[i]*p[t-i] for i in range(1, t))
        p = new
    return {t: p[t] for t in range(1, cap+1) if p[t]}


def main():
    report_path = HERE/'tree_checks_result.json'
    report = unpack(json.loads(report_path.read_text()))
    producer = HERE/'tree_checks.py'
    require(hashlib.sha256(producer.read_bytes()).hexdigest() == report['source_sha256'],
            'producer_hash_binding')
    masses = [Q(1,8), Q(1,8), Q(1,4), Q(0), Q(1,4), Q(0), Q(1,8), Q(1,8)]
    labels = [0,0,1,1,0,0,1,1]
    require(masses == report['public_law']['masses'] and labels == report['public_law']['Y'],
            'public_law_identity')
    node_ab = {v: (sum((masses[i]*(1-labels[i]) for i in cells(v)), Q(0)),
                   sum((masses[i]*labels[i] for i in cells(v)), Q(0)))
               for v in range(1,16)}
    catalog2, catalog4 = books(4,3), books(5,4,True)
    require(len(catalog2) == 55 and len(catalog4) == 210,
            'catalog_sizes')
    require(catalog4[-1] == (Q(1,2),), 'extra_half_singleton')
    require(sum(map(len,catalog4)) == 721, 'catalog_action_count')
    require(len(partitions()) == 26, 'frontier_partition_count')
    minima_saved = {}
    for name, catalog, r, cap in [('r2',catalog2,Q(2),8), ('r4',catalog4,Q(4),4)]:
        minima, visits = enumerate_family(node_ab, Q(1,2), catalog, r, cap)
        minima_saved[name] = {str(m): str(v) for m,v in minima.items()}
        require(visits == report[name]['checks']['exhaustive_candidates'],
                'exhaustive_candidate_count')
        for m, minimum in minima.items():
            saved = report[name]['solutions'][str(m)]
            require(minimum == saved['risk_estimate'], 'direct_loss_family_optimum')
            require(tuple(saved['codebook']) == catalog[saved['codebook_id']],
                    'public_codebook_id')
            require(witness_risk(saved,masses,labels,r) == minimum,
                    'direct_loss_selected_witness')
    noise = {v: (Q((3*v)%7-3,4096), Q((5*v)%7-3,4096)) for v in range(1,16)}
    require(noise == {int(k): tuple(v) for k,v in report['all_node_fixture']['noise'].items()},
            'all_node_perturbation_identity')
    noisy = {v: tuple(x+y for x,y in zip(node_ab[v],noise[v])) for v in node_ab}
    mins, visits = enumerate_family(noisy,Q(1,2)+Q(1,4096),catalog4,Q(4),4)
    require(visits == 208509, 'noisy_exhaustive_candidate_count')
    for m, minimum in mins.items():
        row = report['all_node_fixture']['solutions'][str(m)]
        require(minimum == row['risk_estimate'], 'noisy_common_t_optimum')
        real = witness_risk(row,masses,labels,Q(4))
        radius = Q(1+6*m,4096)
        require(real == row['known_public_law_risk'], 'noisy_witness_true_risk')
        require(radius == row['deterministic_uniform_allowance'], 'noisy_radius_formula')
        require(abs(real-minimum) <= radius, 'noisy_witness_radius')
    leaf_ab = [(masses[i]*(1-labels[i])+Q(i%3-1,8192),
                masses[i]*labels[i]+Q(1-i%3,8192)) for i in range(8)]
    consistent = {v: tuple(sum((leaf_ab[i][j] for i in cells(v)),Q(0))
                            for j in (0,1)) for v in range(1,16)}
    mins, _ = enumerate_family(consistent,Q(1,2),catalog4,Q(4),4)
    for m, minimum in mins.items():
        require(minimum == report['leaf_consistent_fixture']['solutions'][str(m)]['risk_estimate'],
                'leaf_consistent_optimum')
    stress = dict(node_ab)
    stress[2] = (stress[2][0],stress[2][1]+Q(1,8))
    common, _ = enumerate_family(stress,Q(1,2),catalog4,Q(4),2)
    full, _ = enumerate_family(stress,Q(0),catalog4,Q(4),2,True)
    require(common[2] == Q(31,200) and full[2] == Q(1,4),
            'inconsistent_full_row_counterexample')
    require(common[2] == report['inconsistent_objective_counterexample']['common_second_moment_solution']['risk_estimate'],
            'counterexample_report_value')
    for row in report['resource_counts']:
        d,m = row['depth'],row['maximum_retained_leaves']
        pol = polynomial_counts(d,m)
        require({str(k):v for k,v in pol.items()} == row['structural_prunings_by_leaf_count'],
                'resource_structural_counts')
        total = sum(count*len(g)**leaves for leaves,count in pol.items() for g in catalog4)
        require(total == row['exhaustive_pruning_action_candidates'], 'resource_exhaustive_count')
        states = sum(2**level * min(m,2**(d-level)) for level in range(d+1))
        require(states == row['peak_dp_states_in_streaming_solver'], 'resource_state_count')
        splits = sum(2**level*sum(i+j<=m for i in range(1,min(m,2**(d-level-1))+1)
                                 for j in range(1,min(m,2**(d-level-1))+1))
                     for level in range(d))
        require(splits*len(catalog4) == row['split_pair_evaluations'], 'resource_split_count')
        require((2**(d+1)-1)*721 == row['node_action_evaluations'], 'resource_action_count')
    # Algebraic coefficient bounds follow because both endpoint squared
    # losses lie in [0,1], so the common-t coefficients are in [0,1] and [-1,0].
    require(report['sensitivity']['replace_one_record_count_sensitivities'] == [2,8,9],
            'record_sensitivity_endpoints')
    power = report['finite_n_power_calculation']
    n,rho,z = 10**6,Q(1,320),160
    x = 2*n*rho*rho
    exp_lower = sum((x**k/math.factorial(k) for k in range(97)),Q(0))
    sf = Q(2*208509)/exp_lower
    nf = 31*2*Q(15,16)**(z+1)/(1+Q(15,16))
    rad = rho + Q(9*z,n)
    require(sf == power['statistical_failure_upper'] and nf == power['noise_failure_upper'],
            'power_tail_bounds')
    require(sf+nf < Q(1,100), 'power_joint_failure_less_than_one_percent')
    require(rad == Q(913,200000) == power['total_uniform_risk_radius_m4'],
            'power_uniform_radius')
    require(Q(9,100)-2*rad == Q(8087,100000), 'power_gain_lower')
    require(2*rad == Q(913,100000) < Q(1,100), 'power_stopping_upper')
    require(power['baseline_lower_minus_predictor_upper_if_centers_equal_fixture'] == Q(8087,100000),
            'power_scope_value')
    require(report['all_node_fixture']['noise_is_private_draw'] is False and
            report['leaf_consistent_fixture']['noise_is_private_draw'] is False,
            'deterministic_noise_scope')
    require(report['matched_ordinary_kernel_tree']['native_covariance_ridge_claim'] is False,
            'nonnative_kernel_scope')
    # Independent two-reference normalized-kernel calculation at the exact
    # dyadic checkpoints; off-diagonal entries and kernel ratios are rational.
    b,s = Q(1,2**49),Q(3,2)
    for i in range(15):
        h = Q(i,2)
        exponent = int(14*h-49)
        ratio = Q(2**exponent) if exponent>=0 else Q(1,2**(-exponent))
        num = 7*(s*ratio-b)
        den = (s-b)*(1+ratio)
        u = (s-b*ratio)/(s*s-b*b)
        v = (s*ratio-b)/(s*s-b*b)
        require(den>0 and u+v>0 and num/den == 7*v/(u+v),
                'kernel_matrix_scalar_identity')
    require(7*(s+b)/(s-b)>0, 'kernel_all_real_monotonicity_coefficient')
    out = {
        'status':'passed',
        'scope':'Independent exact direct-channel-loss enumeration of the saved public fixtures; no random sampling, producer imports, or private sampler verification.',
        'producer_sha256':hashlib.sha256(producer.read_bytes()).hexdigest(),
        'input_report_sha256':hashlib.sha256(report_path.read_bytes()).hexdigest(),
        'verifier_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'check_counts':dict(CHECKS), 'total_checks':sum(CHECKS.values()),
        'recomputed_public_optima':minima_saved,
        'material_issues':[],
        'scope_qualification':'The depth-10, leaf-cap-4 row counts the supplied full-tree implementation. Nodes below depth m-1 cannot occur in a pruning with at most m leaves, so this is not an optimal computation or privacy-resource claim.'
    }
    target=HERE/'tree_checks_independent_audit.json'
    target.write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({'status':'passed','checks':sum(CHECKS.values()),'report':str(target)}))


if __name__ == '__main__':
    main()
