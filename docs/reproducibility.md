# Reproducing the retained results

The reference checkout includes the executable scientific sources, protocols, public models, protected releases, fitted predictors, exact endpoints, public index partition and simulation draws needed for deterministic verification. Reproduction uses those retained inputs. It does not acquire raw Covertype rows, refit the public construction, sample a private release, or generate another set of simulation repetitions.

## Environment and entry point

Use Python 3.12 with `numpy==2.3.5`, the sole dependency of default replay. A virtual environment keeps these requirements separate from other projects:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python reproduce.py
```

On Windows, the activation command is `.venv\Scripts\activate`. Run the checks with Python assertions enabled. The runner rejects optimized execution with `-O`, `-OO`, or a nonzero `PYTHONOPTIMIZE`, and forces unoptimized execution in its child processes. Several frozen independent checkers use assertions for numerical invariants.

The runner verifies every entry of `REPLAY_INPUTS.json` before execution and again after completion. Each run creates an unused `build/reproduction/run-NNNNNN/` directory. Stage logs and most regenerated reports stay there. The retained-release check also writes `build/reproducibility/smoke_replay.json`; its log is captured in the numbered run directory. Retained inputs are unchanged. The final `report.json` lists the completed stages, verification scope, and any explicit export exceptions. A failed subprocess terminates the run and identifies its log.

```bash
python reproduce.py --list
python reproduce.py --verify-only
python reproduce.py --stage prospective-gate
python reproduce.py --stage assessment-reuse --stage public-simulation
```

`--list` prints the available stages. `--verify-only` checks retained sizes and hashes but performs no numerical replay. Repeated `--stage` arguments select a subset and preserve the requested order. With no stage selection, all eight stages run. Verification of a hash establishes file identity; the numerical stages establish additional properties of those files.

## Stages and expected outcomes

| Stage | Calculation | Expected outcome |
|---|---|---|
| `exact` | Deterministic arithmetic and calibration fixtures; independent verification of the retained finite-law optimization | Exact objectives, witnesses and declared invariants agree. |
| `retained-release` | Postprocessing of the saved small private-mechanism execution | Stored predictor, protected objective and risk endpoints agree; the retained certificate remains uninformative. |
| `application` | Binary-loss fixtures, original retained release replay, independent original and refined risk calculations | Original and later same-event endpoints are reconstructed with their distinct scopes. |
| `public-control` | Retained matched public fits and independent enumeration | All twelve private/public prediction-law comparisons remain equal. |
| `prospective-gate` | Paired improvement bound, finite-pool calibration, public partition and independent enumeration | The primary continuous-family bound is 0.00603608, below 0.01; the recorded branch is stop. |
| `paired-checks` | Independent signed-coordinate/corner fixtures, exact concentration constants and isolated producer arithmetic fixtures | Deterministic paired objectives and calibration records agree. |
| `assessment-reuse` | Recompute the selected assessment fits and all numerical comparisons; independent enumeration | Six matched decoded laws agree; the primary paired and separate bounds remain 0.00603608 and 0.03858. |
| `public-simulation` | Reconstruct losses, fitted choices, certificates, decisions, costs and summaries from every saved public draw | All 6,000 repetitions, 60,000 policy rows, paired contrasts and uncertainty summaries agree. |

To repeat the exhaustive finite-law calculation, including the [two-reference reconstruction check](experiments.md#exact-finite-law-fixtures), run the exact stage with `--recompute-law`.

```bash
python reproduce.py --stage exact --recompute-law
```

This additional enumeration can take longer than checking the retained report. It is not a new statistical sample or a new private release. The [experiment guide](experiments.md) supplies the declared finite laws, codebooks, thresholds, confidence allocations and critical numerical outcomes. The [data dictionary](data_dictionary.md) maps each stage to its files and fields.

## Export-specific verification scope

The frozen numerical sources and retained scientific inputs are distributed byte for byte. Two adapters remove dependencies on historical presentation artifacts while retaining the numerical comparisons.

The original and refined application auditors each refer to the same four historical narrative files: `data_audit.md`, `design_audit.md`, `geometric_control_audit.md`, and `implementation_audit.md`. These files are not distributed. The adapter reports their bindings as `OMITTED`, checks that each expected digest matches the retained protocol lock, and delegates every other source, protocol, public-model and release check to the unchanged auditor. It does not claim to verify the full historical document lock. There are four unique omitted files per auditor, corresponding to eight fewer assertions: four initial hash checks and four final unchanged-file checks. The resulting counts are 925 for the original auditor and 15,631 for the refined auditor. No numerical or release assertion is omitted.

The assessment-reuse adapter compares the recomputed result JSON, selected-model JSON and numerical CSV exactly. Its original command also generated prose and typesetting files, which are outside this distribution. Those presentation files are not compared. The independent numerical auditor runs unchanged and verifies the fitted choices, ties, decoded laws, endpoints and maximizing candidates.

`PROVENANCE.json` records these boundaries. `REPLAY_INPUTS.json` binds all required scientific code and inputs, including the new adapters. `FILE_MANIFEST.json` inventories the complete distribution except itself and local generated directories. Frozen metadata can retain older source descriptions because its hashes are referenced by other retained artifacts; those strings do not create a dependency on an unavailable document.

## Covertype table and figure

To reproduce the manuscript's table and figure from the retained Covertype results, run the following commands from the repository root using the environment above.

```bash
python -m pip install -r requirements-public.txt
python -m reproduction.export_manuscript
```

The [manuscript exporter](../reproduction/export_manuscript.py) writes `application_results_table.tex`, `application_risk_intervals.pdf`, `application_risk_intervals.png` and `application_intervals.csv` under `build/manuscript/`. The labels **Score tree** and **All-coordinate tree** identify the two public trees. The exporter checks the interval endpoints against the retained results and plots the released risk estimates. It reads no raw Covertype records and performs no new fitting or private release.

The [data dictionary](data_dictionary.md#public-models-and-fitted-predictors) maps historical names to these labels. The original exporter and retained CSV remain unchanged so their recorded hashes can still be verified.

## Optional source reconstruction

Default replay uses the retained public trees and model parameters. The public-source routing check can additionally reconstruct the original public development routes when supplied with the pinned Covertype source file. Install the optional numerical dependencies if public construction or plotting is needed:

```bash
python -m pip install -r requirements-public.txt
```

The source checksum, source columns, 20,000-record public development role and public fitting settings are defined in [experiments.md](experiments.md). The independent public-development checker accepts an explicit source path:

```bash
python research_continuation/public_only/verify_public_only_independent.py \
  --source /absolute/path/to/covtype.data.gz \
  --output build/public-source-verification.json
```

Use the compressed file with SHA-256 `614360d0257557dd1792834a85a1cdebfadc3c4f30b011d56afee7ffb5b15771`. This optional check reads the public source for the designated public-development comparison; it is separate from default raw-record-free replay. It does not authorize or execute a new protected assessment or reserved-training fit. The source dataset's attribution and license are in [LICENSE_SCOPE.md](../LICENSE_SCOPE.md).

## Regenerating the public simulation

The public simulation is reproducible from its fixed law and public seed. To regenerate it without changing the retained study, copy its unchanged producer into a fresh output directory and invoke its preparation and execution stages separately:

```bash
mkdir -p outputs
mkdir outputs/public-simulation-repeat
cp research_continuation_2/synthetic/public_synthetic_comparison.py \
  outputs/public-simulation-repeat/public_synthetic_comparison.py
python outputs/public-simulation-repeat/public_synthetic_comparison.py --prepare
python outputs/public-simulation-repeat/public_synthetic_comparison.py --run
```

The output directory must be new. The producer writes the protocol, catalog, local lock and complete outcomes beside its copied source. It retains the six fixed assessment sizes, 1,000 repetitions per size, two shared public-anchor contexts, five policies and master seed 2026121306. Reusing this seed regenerates the same pseudorandom experiment under the recorded numerical environment; it does not create an independent repetition. The default reproduction runner does not invoke these producer commands.

A study with a different law, budget, seed scheme, sample-size grid or decision rule needs a separate recorded design. Report every predeclared outcome, including unresolved decisions and unfavorable comparisons. The retained simulation already shows that assessment-only fitting can use fewer records than the revised gate and that the public fallback has no additional observed benefit.

## New protected executions

Protected-release programs are retained for inspection and reproducible postprocessing, but their completed reference outputs must not be overwritten. A new raw-record experiment requires a fresh protocol, independent public construction or an admissible frozen construction, explicit input roles, a complete observable-output definition, a privacy allocation, and a new output location. A new private draw generally changes the numerical outcomes. Publishing a seed that reveals protected noise would change the release interface and is not part of the retained contract.

The 61,012-record reserved Covertype training branch was not executed. Its predictor and risk are unknown; replay cannot reconstruct an output that was never produced. The public simulation instead generates every potential training draw for paired comparisons. Its reported role-record counts describe the policies, not actual avoided work by the simulator.

The [guarantees](guarantees.md) state the sampling and privacy assumptions. Exact replay establishes arithmetic and implementation agreement under those assumptions. It does not verify ecological representativeness, physical random-source independence, hardware side channels, or a new deployment's full output boundary.
