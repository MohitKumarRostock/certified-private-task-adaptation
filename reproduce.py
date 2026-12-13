#!/usr/bin/env python3
"""Verify and replay all retained numerical studies without fresh experiments.

No raw source records are acquired, and no private release or public Monte
Carlo simulation is regenerated. New verification outputs go under build/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

if sys.flags.optimize or not __debug__:
    raise SystemExit("Verification requires Python assertions: run without -O/-OO and unset PYTHONOPTIMIZE or set it to 0.")

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
STAGES = (
    "exact", "retained-release", "application", "public-control",
    "prospective-gate", "paired-checks", "assessment-reuse", "public-simulation",
)


def verify_inputs():
    manifest = json.loads((ROOT / "REPLAY_INPUTS.json").read_text())
    for entry in manifest["files"]:
        path = (ROOT / entry["path"]).resolve()
        path.relative_to(ROOT)
        if not path.is_file():
            raise AssertionError("Missing retained input: " + entry["path"])
        data = path.read_bytes()
        if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise AssertionError("Retained input changed: " + entry["path"])
    return len(manifest["files"])


def output_directory():
    base = ROOT / "build/reproduction"
    base.mkdir(parents=True, exist_ok=True)
    for index in range(1, 1000000):
        target = base / f"run-{index:06d}"
        try:
            target.mkdir()
            return target
        except FileExistsError:
            continue
    raise RuntimeError("No unused verification directory")


def commands(stage, out, recompute_law):
    adapter = "reproduction/export_adapters.py"
    if stage == "exact":
        command = ["checks/run_checks.py", "--output-dir", str(out / "checks")]
        return [("deterministic", command + (["--recompute-law"] if recompute_law else []))]
    if stage == "retained-release":
        return [("retained_postprocessing", ["reproduction/replay_smoke.py"])]
    if stage == "application":
        return [
            ("primitive_fixtures", ["application/checks/private_tree_application.py", "--checks", "--output", str(out / "primitive.json")]),
            ("refinement_fixtures", ["application/checks/box_refinement.py", "--checks", "--output", str(out / "refinement.json")]),
            ("retained_replay", ["application/checks/replay_retained.py"]),
            ("independent_original", [adapter, "original-application", "--output-dir", str(out / "original")]),
            ("independent_refinement", [adapter, "refined-application", "--output-dir", str(out / "refinement_independent")]),
        ]
    if stage == "public-control":
        return [
            ("retained_replay", ["research_continuation/public_only/public_only_comparison.py", "replay"]),
            ("independent", ["research_continuation/public_only/verify_public_only_independent.py", "--output", str(out / "independent.json")]),
        ]
    if stage == "prospective-gate":
        return [
            ("retained_replay", ["research_continuation/prospective_gate/prospective_gate.py", "replay"]),
            ("independent", ["research_continuation/prospective_audit/audit_prospective.py", "--output", str(out / "independent.json")]),
        ]
    if stage == "paired-checks":
        return [
            ("independent_corners", ["research_continuation/prospective_audit/paired_headroom_independent.py"]),
            ("calibration", [adapter, "calibration", "--output-dir", str(out / "calibration")]),
            ("producer_fixture", [adapter, "paired-fixture", "--output-dir", str(out / "producer_fixture")]),
        ]
    if stage == "assessment-reuse":
        return [
            ("retained_numerical_replay", [adapter, "retained-comparison", "--output-dir", str(out / "numerical")]),
            ("independent", ["research_continuation_2/retained_comparison/verify_independent.py"]),
        ]
    if stage == "public-simulation":
        return [("independent", ["research_continuation_2/audit/audit_synthetic.py"])]
    raise ValueError("Unknown stage")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", action="append", choices=STAGES, help="Run one named stage; may be repeated. Default: all stages.")
    parser.add_argument("--list", action="store_true", help="List the retained numerical stages.")
    parser.add_argument("--verify-only", action="store_true", help="Verify the input/source hash inventory without numerical replay.")
    parser.add_argument("--recompute-law", action="store_true", help="Also rerun the deterministic exhaustive finite-law calculation in the exact stage.")
    args = parser.parse_args()
    if args.list:
        print("\n".join(STAGES))
        return
    count = verify_inputs()
    if args.verify_only:
        print(json.dumps({"status": "verified", "retained_input_files": count, "numerical_replay_executed": False}, indent=2))
        return
    selected = list(dict.fromkeys(args.stage or STAGES))
    output = output_directory()
    environment = {**os.environ, "PYTHONOPTIMIZE": "0", "PYTHONDONTWRITEBYTECODE": "1"}
    records = []
    for stage in selected:
        stage_dir = output / stage
        stage_dir.mkdir()
        steps = []
        for name, arguments in commands(stage, stage_dir, args.recompute_law):
            log = stage_dir / (name + ".log")
            print(f"Checking {stage}/{name} ...", flush=True)
            completed = subprocess.run([sys.executable, "-B", *arguments], cwd=ROOT,
                env=environment, text=True, capture_output=True)
            log.write_text(completed.stdout + "\n" + completed.stderr)
            if completed.returncode:
                raise RuntimeError("Verification failed: " + str(log.relative_to(ROOT)))
            steps.append({"name": name, "status": "passed", "log": str(log.relative_to(ROOT))})
        records.append({"stage": stage, "status": "passed", "checks": steps})
        print(stage + ": passed", flush=True)
    if verify_inputs() != count:
        raise AssertionError("Input inventory changed during replay")
    provenance = json.loads((ROOT / "PROVENANCE.json").read_text())
    report = {"status": "passed", "stages": records, "retained_input_files_verified_before_and_after": count,
        "retained_scientific_files_changed": False, "raw_source_records_accessed": False,
        "new_private_noise_drawn": False, "public_simulation_regenerated": False,
        "fixed_public_index_reconstruction_permitted": True,
        "verification_scope_exceptions": provenance["verification_scope_exceptions"]}
    target = output / "report.json"
    target.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"status": "passed", "stages": selected, "report": str(target.relative_to(ROOT))}, indent=2))


if __name__ == "__main__":
    main()
