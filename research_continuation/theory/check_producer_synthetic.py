#!/usr/bin/env python3
"""Compare the prospective producer with independent enumeration on public toys.

Imports the producer under test, but computes comparator coefficients and all
prunings/assignments independently. Never calls a release or reads source rows.
"""
from fractions import Fraction as F
from itertools import combinations_with_replacement, product
from pathlib import Path
import importlib.util
import hashlib
import json
import sys
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent
PRODUCER = ROOT.parent / "prospective_gate/prospective_gate.py"
spec = importlib.util.spec_from_file_location("paired_gate_producer_under_test", PRODUCER)
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def leaves(v):
    return [v - 4] if v >= 4 else leaves(2 * v) + leaves(2 * v + 1)


def prunings(v=1):
    yield (v,)
    if v < 4:
        for a in prunings(2 * v):
            for b in prunings(2 * v + 1):
                yield a + b


def coeff(book, action):
    values = [F(x, 2) for x in book]
    probabilities = [F(4 if i == action else 1, len(book) + 3) for i in range(len(book))]
    return (sum(w * z * z for w, z in zip(probabilities, values)),
            sum(w * (1 - z) ** 2 for w, z in zip(probabilities, values)))


def family(cap):
    for k in (1, 2):
        for book in combinations_with_replacement(range(3), k):
            for pruning in prunings():
                if len(pruning) > cap:
                    continue
                for actions in product(range(k), repeat=len(pruning)):
                    c = [None] * 8
                    for v, a in zip(pruning, actions):
                        for leaf in leaves(v):
                            c[2 * leaf:2 * leaf + 2] = coeff(book, a)
                    yield c


anchor = {"tree_index": 0, "public_depth": 2, "codebook_ticks": [0, 2],
          "q": 2, "r": 4, "max_outputs": 2, "max_leaves": 4,
          "used_leaves": 4, "witness": [[4, 0], [5, 1], [6, 1], [7, 0]]}
anchor_coeff = [x for a in (0, 1, 1, 0) for x in coeff((0, 2), a)]
assertions = 0
for counts in ((-2, 4, 0, 7, 5, -1, 3, 8), (3, 4, 2, 5, 6, 1, 4, 3)):
    release = {"schema": p.base.SCHEMA,
               "public": p.base._contract(28, 2, 1, "finest", F(1)),
               "noisy_counts": [[list(counts[i:i + 2]) for i in range(0, 8, 2)]]}
    for cap in (1, 2, 3, 4):
        for width in (F(0), F(1), F(3, 2)):
            endpoints = []
            for c in family(cap):
                d = [a - b for a, b in zip(anchor_coeff, c)]
                center = sum(a * b for a, b in zip(d, counts)) / 28
                allowance = width * sum(abs(x) for x in d) / 28
                endpoints.append((center - allowance, center + allowance))
            observed = p.paired_maxima(release, anchor, width, cap, q=2, max_outputs=2, r=4)
            for column, key in enumerate(("lower", "upper")):
                expected = max(pair[column] for pair in endpoints)
                actual = observed[key + "_attaining_candidate"]["unclipped"]
                assert actual == expected, (counts, cap, width, key, actual, expected)
                assertions += 1
    pair = p.fitted_pair(release, anchor, anchor, F(410))
    assert pair["lower"] == pair["upper"] == pair["center"] == pair["allowance"] == 0
    assertions += 1

report = {"schema": "paired-producer-independent-synthetic-check-v1",
          "status": "passed", "assertions": assertions,
          "producer_sha256": hashlib.sha256(PRODUCER.read_bytes()).hexdigest(),
          "depth": 2, "leaf_caps": [1, 2, 3, 4], "grid_q": 2,
          "max_outputs": 2, "signed_count_fixtures": 2,
          "count_widths": ["0", "1", "3/2"],
          "coefficients_and_prunings_enumerated_independently": True,
          "private_records_read": False, "private_noise_drawn": False}
path = ROOT / "producer_synthetic_checks.json"
path.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
