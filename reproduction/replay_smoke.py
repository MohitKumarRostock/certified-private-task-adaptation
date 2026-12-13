#!/usr/bin/env python3
"""Replay the retained tiny smoke's public postprocessing without randomness.

This verifier reads only the released vectors in the archived smoke report and
the two original source files. It reconstructs selection and certificate
postprocessing, and checks the recorded message/decode pair. It does not
recreate the random draw, inspect input records, or establish empirical utility,
coverage, or privacy. The original implementation is reused for replay; this is
not an independent implementation of its mathematics.

Run this file from any working directory. A fresh verification report is written
under build/reproducibility; the archived inputs are never overwritten.
"""
from __future__ import annotations

from collections import Counter
from contextlib import ExitStack
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
# Keep this verification from adding interpreter caches beside frozen sources.
sys.dont_write_bytecode = True
sys.path.insert(0, str(PROJECT / "checks"))
import exact_release as mechanism  # noqa: E402
import tree_checks as tree  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def unpack(value):
    """Use numerator/denominator fields; decimal strings are display aids."""
    if isinstance(value, dict):
        if ("numerator" in value and "denominator" in value
                and set(value) <= {"numerator", "denominator", "decimal"}):
            return Fraction(value["numerator"], value["denominator"])
        return {key: unpack(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unpack(item) for item in value]
    return value


def canonical(value):
    """Normalize tuples and integer dictionary keys through the exact schema."""
    return unpack(tree.pack(value))


def main():
    inputs = {
        "retained_smoke_report": PROJECT / "results" / "exact_release_result.json",
        "exact_release_source": PROJECT / "checks" / "exact_release.py",
        "tree_source": PROJECT / "checks" / "tree_checks.py",
    }
    before = {name: sha(path) for name, path in inputs.items()}
    saved = unpack(json.loads(inputs["retained_smoke_report"].read_text()))
    counts = Counter()

    def require(condition, group):
        if not condition:
            raise AssertionError(group)
        counts[group] += 1

    require(saved["schema"] == "exact-tree-release-checks-v1", "archive_contract")
    require(saved["status"] == "passed", "archive_contract")
    require(saved["source_sha256"] == before["exact_release_source"], "source_binding")
    require(saved["tree_checks_sha256"] == before["tree_source"], "source_binding")
    smoke = saved["execution_smoke"]
    require(smoke["status"] == "executed_once", "smoke_scope")
    require(smoke["public_sample_sizes"] == {"training": 16, "assessment": 16}, "smoke_scope")
    require(smoke["iid_confidence_claim_for_this_execution"] is False, "smoke_scope")
    require(smoke["utility_experiment"] is False, "smoke_scope")
    require(smoke["large_pruning_enumeration_run"] is False, "smoke_scope")

    descendants = tree.complete_tree(1)
    books = tree.codebooks((Fraction(0), Fraction(1, 2), Fraction(1)), 2)
    r, budget, Q = Fraction(4), 2, 2
    require(len(books) == smoke["public_codebook_count"] == 9, "public_family")

    # An accidental call to any record aggregation or sampling entry point fails
    # before that operation starts. Patches are in memory; source bytes stay fixed.
    blocked = ("execution_smoke", "_integer_moments", "release_moments",
               "geometric_count", "two_sided_geometric", "sample_rr_index",
               "sample_private_prediction")
    with ExitStack() as stack:
        guards = [stack.enter_context(patch.object(mechanism, name,
                    side_effect=RuntimeError("Record access or sampling is forbidden during replay")))
                  for name in blocked]
        guards.append(stack.enter_context(patch.object(mechanism.secrets, "randbelow",
                      side_effect=RuntimeError("Random draws are forbidden during replay"))))
        releases = {}
        for role, includes_second, sensitivity in (("training", False, 16),
                                                    ("assessment", True, 20)):
            release = smoke[role + "_release"]
            require(set(release) == {"schema", "public", "noisy_integer_node_moments",
                                     "noisy_integer_second_moment"}, "release_boundary")
            release["noisy_integer_node_moments"] = {
                int(node): pair for node, pair in release["noisy_integer_node_moments"].items()
            }
            meta = release["public"]
            require(meta["sample_size"] == 16, "release_contract")
            require(meta["target_grid_Q"] == Q, "release_contract")
            require(meta["includes_second_moment"] is includes_second, "release_contract")
            require(meta["integer_l1_sensitivity"] == sensitivity, "release_contract")
            require(meta["geometric_beta"] == Fraction(sensitivity, sensitivity + 1), "release_contract")
            require(meta["pure_dp_alpha_rational_upper"] == 1, "release_contract")
            nodes, _ = mechanism.normalized_release(release, descendants)
            require(set(nodes) == set(descendants), "normalized_release_validation")
            releases[role] = release

        selected = mechanism.select_from_release(releases["training"], descendants,
                                                  books, r, budget)
        require(canonical(selected) == canonical(smoke["selected_model"]), "full_selection_replay")
        endpoints = mechanism.assessment_endpoints(
            releases["assessment"], descendants, books, r, budget, selected,
            class_approximation_error=Fraction(1, 16))
        require(canonical(endpoints) == canonical(smoke["certificate_postprocessing"]),
                "full_certificate_replay")
        require((endpoints["finite_grid_class_lower"], endpoints["frozen_predictor_upper"])
                == (0, 1), "retained_uninformative_endpoints")

        query = smoke["one_query_output"]
        model = selected["selected"]
        require(set(query) == {"message", "decoded_prediction"}, "recorded_query_consistency")
        require(type(query["message"]) is int, "recorded_query_consistency")
        require(0 <= query["message"] < len(model["codebook"]), "recorded_query_consistency")
        require(query["decoded_prediction"] == model["codebook"][query["message"]],
                "recorded_query_consistency")
        # h=0 is the public query used in the original execution_smoke fixture.
        # Verify membership and positive probability, never reproduce its draw.
        for h in descendants[1]:
            matches = [a for node, a in model["witness"] if h in descendants[node]]
            require(len(matches) == 1, "total_assignment")
        preferred = next(a for node, a in model["witness"] if 0 in descendants[node])
        probabilities = mechanism.rr_probabilities(len(model["codebook"]), preferred, r)
        require(sum(probabilities, Fraction(0)) == 1, "recorded_query_law")
        require(all(p > 0 for p in probabilities), "recorded_query_law")
        require(probabilities[query["message"]] > 0, "recorded_query_law")
        for guard in guards:
            require(guard.call_count == 0, "no_sampling_or_record_aggregation_calls")

    for name, path in inputs.items():
        require(sha(path) == before[name], "archived_input_unchanged")

    output = PROJECT / "build" / "reproducibility" / "smoke_replay.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "passed",
        "scope": "Exact replay of saved noisy-vector postprocessing and recorded query consistency; not an independent mathematics implementation or a new experiment.",
        "assertions": sum(counts.values()),
        "assertions_by_group": dict(sorted(counts.items())),
        "retained_models_reconstructed": 1,
        "retained_certificate_blocks_reconstructed": 1,
        "retained_query_pairs_checked": 1,
        "public_codebooks": len(books),
        "finite_grid_class_lower": tree.pack(endpoints["finite_grid_class_lower"]),
        "frozen_predictor_upper": tree.pack(endpoints["frozen_predictor_upper"]),
        "raw_records_read": False,
        "new_noise_drawn": False,
        "new_query_drawn": False,
        "archived_inputs_changed": False,
        "sampler_or_record_aggregation_calls": 0,
        "iid_coverage_or_utility_claim": False,
        "source_sha256": sha(__file__),
        "input_sha256": before,
    }
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": "passed", "assertions": report["assertions"],
                      "models_reconstructed": 1, "certificate_blocks_reconstructed": 1,
                      "recorded_query_pairs_checked": 1, "new_noise_drawn": False,
                      "new_query_drawn": False, "raw_records_read": False,
                      "archived_inputs_changed": False, "report": str(output)}, indent=2))


if __name__ == "__main__":
    main()
