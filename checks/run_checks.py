#!/usr/bin/env python3
"""Repeat deterministic checks in an isolated directory; preserve all reports.

By default the independent verifier checks the retained law report. The option
--recompute-law also reruns its exhaustive producer. Neither mode redraws the
retained system-randomness execution smoke.
"""
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recompute-law', action='store_true')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    target = (args.output_dir or project/'build'/'deterministic_recheck').resolve()
    target.mkdir(parents=True, exist_ok=True)
    for name in ['tree_checks.py','tree_checks_independent_audit.py',
                 'exact_release.py','planning_bounds.py']:
        shutil.copy2(project/'checks'/name, target/name)
    shutil.copy2(project/'results'/'tree_checks_result.json',target/'tree_checks_result.json')
    commands = []
    if args.recompute_law:
        commands.append([sys.executable,str(target/'tree_checks.py'),
                         '--output',str(target/'tree_checks_result.json')])
    commands += [[sys.executable,str(target/'tree_checks_independent_audit.py')],
                 [sys.executable,str(target/'exact_release.py'),'--checks-only',
                  '--output',str(target/'exact_release_checks_only.json')],
                 [sys.executable,str(target/'planning_bounds.py'),
                  '--output',str(target/'planning_bounds.json')]]
    for command in commands:
        subprocess.run(command,check=True,cwd=target)
    report={'status':'passed','commands':commands,'recomputed_law':args.recompute_law,
            'new_private_smoke_drawn':False,'retained_results_changed':False,
            'output_dir':str(target)}
    (target/'check_run.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'status':'passed','output_dir':str(target),
                      'new_private_smoke_drawn':False}))


if __name__=='__main__':
    main()
