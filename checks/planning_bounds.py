#!/usr/bin/env python3
"""Exact prospective bound in Section 7; no records are drawn or evaluated."""
from fractions import Fraction as F
from math import comb
from pathlib import Path
import argparse
import hashlib
import json


def exp_lower(x, order):
    term = total = F(1)
    for i in range(1, order + 1):
        term *= x / i
        total += term
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'results/planning_bounds.json')
    args = parser.parse_args()
    q, K, m, n, N, d = 5, 4, 4, 131072, 15, 4
    J = sum(comb(q + k, k) for k in range(1, K + 1))
    M = sum(comb(q+k, k) * sum(comb(2*s-2, s-1) // s * k**s
            for s in range(1, m+1)) for k in range(1, K+1))
    assert J == 209 and M == 208500
    proofs = []
    for argument, bound, order in [(104250000, 19, 20), (7750, 9, 14),
                                    (500, 7, 7), (250, 6, 7)]:
        partial = exp_lower(F(bound), order)
        assert partial > argument
        proofs.append({'log_argument': argument, 'strict_log_upper': bound,
                       'positive_taylor_order': order,
                       'taylor_lower_exceeds_argument': True})
    sigma, eta_tr = F(35,4096), F(9,2048)
    point, eta_as, lower = F(11,2048), F(729,131072), F(5,1024)
    assert sigma*sigma >= F(19,2*n)
    assert point*point >= F(7,2*n)
    assert lower*lower >= F(6,2*n)
    assert 2*m*F(2*d,n)*9 == eta_tr
    assert (2*m+1)*F(2*d+1,n)*9 == eta_as
    upper = F(4,25) + F(1,100) + 2*(sigma+eta_tr) + 2*(point+eta_as)
    assert upper == F(356753,1638400) and upper < F(11,50)
    out = {'status':'passed',
           'scope':'Prospective exact inequality verification for the ideal Laplace theorem; no sampled study, protected release, or observed utility.',
           'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           'codebooks':J, 'labelled_family_bound':M,
           'records_per_role':n, 'total_records_in_plan':2*n,
           'central_privacy_each_role':'1', 'query_privacy':'log(4)',
           'conditional_structural_premise':'best allowed continuous private-summary risk <= 4/25',
           'joint_confidence':'49/50',
           'failure_allocation':'five events each 1/250; fitted two-sided event splits into delta_U=delta_plus=1/500',
           'positive_taylor_proofs':proofs,
           'risk_upper_exact':str(upper),'risk_upper_decimal':float(upper),
           'target':'11/50','strict_margin':str(F(11,50)-upper),
           'numerical_arithmetic':'Fraction and exact integer comparisons'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2)+'\n')
    print(json.dumps({'status':out['status'],'risk_upper_exact':str(upper),
                      'output':str(args.output)}))


if __name__ == '__main__':
    main()
