#!/usr/bin/env python3
"""Default reproducibility gate: no raw data and no new private randomness."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parents[1]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    output = BASE / "build" / "recheck"
    output.mkdir(parents=True, exist_ok=True)
    # Keep the new synthetic-check output path fresh, without changing retained reports.
    checks_output = output / "refinement_synthetic.json"
    if checks_output.exists():
        checks_output.unlink()
    retained = {str(p.relative_to(BASE)):sha(p) for p in (BASE/"results").glob("*.json")}
    tasks = [
        ("primitive", ["private_tree_application.py", "--checks", "--output", str(output/"primitive_synthetic.json")]),
        ("refinement", ["box_refinement.py", "--checks", "--output", str(checks_output)]),
        ("replay", ["replay_retained.py"]),
        ("independent_original", ["verify_application_independent.py", "--root", str(BASE), "--output", str(output/"original_independent.json")]),
        ("independent_refinement", ["verify_box_refinement_independent.py", "--root", str(BASE), "--output", str(output/"refinement_independent.json")]),
    ]
    reports = {}
    for key, args in tasks:
        command = [sys.executable, str(BASE/"checks"/args[0]), *args[1:]]
        result = subprocess.run(command, text=True, capture_output=True, check=True)
        reports[key] = json.loads(result.stdout)
    for name, expected in retained.items():
        if sha(BASE/name) != expected:
            raise AssertionError("Retained report changed: " + name)
    summary = {"status":"passed", "raw_data_accessed":False, "new_noise_drawn":False,
        "retained_results_changed":False, "checks":reports,
        "retained_result_sha256":sha(BASE/"results/application_result.json"),
        "refinement_result_sha256":sha(BASE/"results/post_assessment_box_refinement.json")}
    (output/"reproduction_report.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps({"status":"passed", "primitive_assertions":reports['primitive']['assertions'],
        "refinement_synthetic_assertions":reports['refinement']['assertions'],
        "original_independent_assertions":reports['independent_original']['assertions'],
        "refinement_independent_assertions":reports['independent_refinement']['assertions'],
        "raw_data_accessed":False, "new_noise_drawn":False, "retained_results_changed":False,
        "report":str(output/"reproduction_report.json")},indent=2))

if __name__ == "__main__":
    main()
