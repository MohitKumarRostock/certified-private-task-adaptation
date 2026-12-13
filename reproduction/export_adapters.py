#!/usr/bin/env python3
"""Scoped deterministic adapters for the standalone retained-result export.

Frozen scientific modules are imported without changing their source bytes.
Unavailable narrative-file checks are explicitly omitted, never counted as
passed. All numerical inputs, algorithms, releases and comparisons are retained.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

if sys.flags.optimize or not __debug__:
    raise SystemExit("Verification requires Python assertions: run without -O/-OO and unset PYTHONOPTIMIZE or set it to 0.")

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
OMITTED_NOTES = (
    "data_audit.md", "design_audit.md", "geometric_control_audit.md",
    "implementation_audit.md",
)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def application_audit(refined=False):
    application = ROOT / "application"
    name = "verify_box_refinement_independent.py" if refined else "verify_application_independent.py"
    verifier = module("export_application_independent", application / "checks" / name)
    original_class = verifier.Audit
    lock = json.loads((application / "protocol_lock.json").read_text())
    omitted = []

    class ExportAudit(original_class):
        def check_hash(self, name, expected):
            if name in OMITTED_NOTES:
                if (application / name).exists():
                    raise RuntimeError("Unexpected excluded narrative file: " + name)
                if lock["files"].get(name) != expected:
                    raise AssertionError("Omission does not match the retained lock")
                omitted.append({"path": "application/" + name, "expected_sha256": expected,
                    "status": "OMITTED", "reason": "Narrative file is outside the standalone numerical export."})
                return
            return super().check_hash(name, expected)

    verifier.Audit = ExportAudit
    scientific_report = verifier.main(application)
    if sorted(item["path"] for item in omitted) != sorted("application/" + name for name in OMITTED_NOTES):
        raise AssertionError("Unexpected application-audit omission set")
    return {"status": "passed_export_scope", "numerical_audit_status": scientific_report["status"],
        "scope": "Every numerical and exported-source/release binding check; four absent narrative-file bindings are omitted.",
        "original_full_document_lock_verified": False, "omitted_document_checks": omitted,
        "numerical_or_release_checks_omitted": 0, "scientific_audit": scientific_report,
        "raw_records_accessed": False, "new_private_noise_drawn": False}


def original_application():
    return application_audit()


def refined_application():
    return application_audit(refined=True)


def retained_comparison():
    directory = ROOT / "research_continuation_2/retained_comparison"
    comparison = module("export_retained_comparison", directory / "retained_comparison.py")
    results, models = comparison.compute()
    expected = {
        "comparison_results.json": comparison.canonical(results),
        "assessment_selected_models.json": comparison.canonical(models),
        "comparison_table.csv": comparison.table_csv(results),
    }
    for name, value in expected.items():
        if (directory / "results" / name).read_bytes() != value.encode("utf-8"):
            raise AssertionError("Retained numerical export differs: " + name)
    return {"status": "passed", "scope": "Exact retained comparison JSON, selected-model JSON and numeric CSV.",
        "numerical_files_verified": list(expected), "endpoint_rows": len(results["rows"]),
        "generated_narrative_and_typesetting_outputs_checked": False,
        "numerical_checks_omitted": 0, "all_six_decoded_laws_equal": results["all_six_assessment_models_equal_public_decoded_laws"],
        "raw_records_accessed": False, "new_private_noise_drawn": False}


def calibration():
    directory = ROOT / "research_continuation/theory"
    checker = module("export_exact_calibration", directory / "verify_calibration_constants.py")
    result = checker.verify()
    if result != json.loads((directory / "calibration_constants_verified.json").read_text()):
        raise AssertionError("Exact calibration differs from retained record")
    return {"status": "passed", "calibration": result, "retained_record_changed": False}


def paired_fixture(output_dir):
    isolated = output_dir / "fixture"
    paths = (
        "theory/check_producer_synthetic.py",
        "prospective_gate/prospective_gate.py",
        "prospective_gate/vendor/private_tree_application.py",
        "prospective_gate/vendor/public_application.py",
    )
    for relative in paths:
        target = isolated / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "research_continuation" / relative, target)
    completed = subprocess.run([sys.executable, "-B", str(isolated / paths[0])],
        cwd=isolated, text=True, capture_output=True,
        env={**os.environ, "PYTHONOPTIMIZE": "0", "PYTHONDONTWRITEBYTECODE": "1"})
    (output_dir / "fixture_stdout.log").write_text(completed.stdout + "\n" + completed.stderr)
    if completed.returncode:
        raise RuntimeError("Independent paired fixture failed")
    generated = json.loads((isolated / "theory/producer_synthetic_checks.json").read_text())
    retained = json.loads((ROOT / "research_continuation/theory/producer_synthetic_checks.json").read_text())
    if generated != retained:
        raise AssertionError("Paired fixture record differs")
    return {"status": "passed", "assertions": generated["assertions"],
        "retained_record_changed": False, "private_records_read": False,
        "private_noise_drawn": False, "scope": "Public deterministic fixtures only."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("original-application", "refined-application", "retained-comparison", "calibration", "paired-fixture"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if args.action == "paired-fixture":
        report = paired_fixture(output)
    else:
        report = {"original-application": original_application,
                  "refined-application": refined_application,
                  "retained-comparison": retained_comparison,
                  "calibration": calibration}[args.action]()
    target = output / "report.json"
    if target.exists():
        raise RuntimeError("Refusing to replace a verification record")
    target.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "report": str(target)}, indent=2))


if __name__ == "__main__":
    main()
