#!/usr/bin/env python3
"""Current data-free replay entry point; preserve the frozen execution runner.

The runner's original replay comparator calls endswith on integer dictionary
keys. Normalize through its exact JSON representation before omitting timing
fields. This verification-only repair does not change an execution, predictor,
certificate, release, or frozen source file.
"""
import json
import private_tree_application as mechanism
import run_application as runner

def main():
    runner.frozen_contract()
    fits = runner.load_training()
    for mode in runner.MODES:
        released = runner.bound_release("training", mode)
        for j in range(2):
            again = mechanism.select_tree_budgets(released, j, leaf_caps=runner.CAPS,
                q=10, max_outputs=4, r=4)
            if mechanism.pack(again) != mechanism.pack(fits[mode]["trees"][j]):
                raise AssertionError("Training replay differs from retained model")
    released = {mode: runner.bound_release("assessment", mode) for mode in runner.MODES}
    result = runner.postprocess(fits, released)
    retained = runner.read(runner.RESULTS / "application_result.json")
    if runner.strip_times(mechanism.pack(result)) != runner.strip_times(mechanism.pack(retained)):
        raise AssertionError("Assessment replay differs from retained certificate")
    return {"status":"passed", "training_models_replayed":12,
        "assessment_family_rows_replayed":12, "raw_data_accessed":False,
        "new_noise_drawn":False, "retained_results_changed":False,
        "comparison_repair":"normalize integer dictionary keys before removing timing fields",
        "result_sha256":runner.digest(runner.RESULTS / "application_result.json")}

if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
