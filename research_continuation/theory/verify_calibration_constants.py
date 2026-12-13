#!/usr/bin/env python3
"""Exact public arithmetic for the proposed finite-source assessment.

No data, private counts, or random generator are accessed. The rational
Taylor certificate proves the claimed outward sampling radius.
"""
from fractions import Fraction as F
from pathlib import Path
import json


def verify():
    M, n, p = 161012, 100000, 32
    delta_s, delta_z = F(1, 25), F(1, 100)
    correction = 1 - F(n - 1, M)
    s, beta = F(187, 50000), F(4, 5)
    x, target = 2 * n * s * s / correction, 2 * p / delta_s
    term = total = F(1)
    degree = 0
    while total < target:
        degree += 1
        term = term * x / degree
        total += term
    assert total >= target
    t = 0
    while 2 * p * beta ** (t + 1) / (1 + beta) > delta_z:
        t += 1
    tail = 2 * p * beta ** (t + 1) / (1 + beta)
    assert t == 36 and tail <= delta_z
    assert 2 * p * beta ** t / (1 + beta) > delta_z
    assert t + n * s == 410
    assert F(t, n) + s == F(41, 10000)
    assert delta_s + delta_z == F(1, 20)
    return {
        "schema": "exact-public-calibration-certificate-v1",
        "date": "2026-12-13", "status": "passed",
        "private_records_read": False, "private_noise_drawn": False,
        "M": M, "n": n, "coordinates": p,
        "sampling_failure": str(delta_s), "noise_failure": str(delta_z),
        "finite_population_correction": str(correction),
        "sampling_radius": str(s), "exponential_argument": str(x),
        "Taylor_degree": degree, "Taylor_lower_bound": str(total),
        "Taylor_target": str(target), "noise_beta": str(beta),
        "noise_t": t, "exact_noise_union_bound": str(tail),
        "combined_count_width": str(t + n * s),
        "combined_proportion_width": str(F(t, n) + s),
        "assess_only_coverage_lower": str(1 - delta_z),
        "full_source_coverage_lower": str(1 - delta_s - delta_z),
        "note": "Confirms public arithmetic, not the exact-uniform sampler or a data outcome."
    }


if __name__ == "__main__":
    report = verify()
    path = Path(__file__).with_name("calibration_constants_verified.json")
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "report": str(path),
                      "Taylor_degree": report["Taylor_degree"],
                      "count_width": report["combined_count_width"]}))
