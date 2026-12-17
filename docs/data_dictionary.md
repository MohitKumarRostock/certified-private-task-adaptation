# Data dictionary and reproduction map

This document identifies the retained inputs and outputs, their numerical conventions, and the meaning of the reported comparisons. [Experiments and retained results](experiments.md) gives the scientific setup, chronological sequence and principal values. All paths below are relative to the repository root; links resolve from this document.

## Numerical conventions

Exact rational JSON values generally have `numerator`, `denominator` and `decimal` fields. The first two define the value; `decimal` is a readable rendering and may be a string or a JSON number. Denominators are positive. Exact integer objectives and rational comparisons determine optimizer choices and gate branches. CSV means and Monte Carlo standard errors are floating-point summaries of the retained exact values.

Risk and improvement bounds are in squared-loss units, with targets and decoder values in `[0,1]`. Records and released coordinates are counts. A bound on a fitted risk is not a class minimum, and an upper bound on available improvement is not an observed improvement. A `noisy_...` value is computed from a protected release; it is not an unprotected empirical risk. Counts and count-box corners can be negative. All-node counts can be internally inconsistent. They are not silently clamped or reconciled before optimization.

Most JSON documents have a `schema` version identifier and hashes linking their inputs. SHA-256 values identify exact bytes, not distributional equivalence. Local protocol locks record the ordering of retained execution; a timestamp or hash alone is not externally witnessed preregistration. [REPLAY_INPUTS.json](../REPLAY_INPUTS.json) and [PROVENANCE.json](../PROVENANCE.json) define the exported input and provenance records. The original-application and refinement adapters each report the same four unavailable non-numerical document bindings as `OMITTED`; all exported-source, protocol, model, release and numerical-result checks remain. The assessment-reuse adapter compares numerical JSON/CSV results and leaves generated prose outside the export. These explicit exceptions do not skip a numerical comparison or claim that the full original document lock was verified.

## Reproduction stages and principal files

Run `python reproduce.py` from the repository root for the retained suite. `python reproduce.py --list` lists available stages; repeatable `--stage NAME` arguments select a subset. `python reproduce.py --verify-only` verifies the exported input/source hash inventory and exits without numerical replay. The runner draws no fresh randomness and reads no raw Covertype records. It should be used for the original application and retained-assessment comparison so that the exported verification scope is applied consistently.

The default exact stage independently checks the retained finite-law report. `python reproduce.py --stage exact --recompute-law` additionally recomputes that deterministic exhaustive fixture in an isolated output directory; it does not redraw the retained mechanism execution.

| Stage | What is reproduced or checked | Principal retained evidence |
|---|---|---|
| `exact` | Specified finite-law optima, exhaustive/dynamic-program agreement, discrete-release sensitivity/likelihood/radius checks and analytic planning inequalities | [tree_checks_result.json](../results/tree_checks_result.json), [tree_checks_independent_audit.json](../results/tree_checks_independent_audit.json), [exact_release_checks_only.json](../results/exact_release_checks_only.json), [planning_bounds.json](../results/planning_bounds.json) |
| `retained-release` | Postprocessing of the retained tiny mechanism execution and consistency of its recorded message/decode pair | [exact_release_result.json](../results/exact_release_result.json), [replay_smoke.py](../reproduction/replay_smoke.py) |
| `application` | Original selected predictors and risk/class intervals; later count-box refinement | [application_result.json](../application/results/application_result.json), [post_assessment_box_refinement.json](../application/results/post_assessment_box_refinement.json), both retained application audit JSON files |
| `public-control` | Six public-only fits, their intervals and twelve matched prediction-law comparisons | [public_only_models.json](../research_continuation/public_only/results/public_only_models.json), [assessment_results.json](../research_continuation/public_only/results/assessment_results.json), [independent_audit.json](../research_continuation/public_only/results/independent_audit.json) |
| `prospective-gate` | Paired improvement bounds, sample/full-pool endpoints and the reserved-role decision | [assessment_results.json](../research_continuation/prospective_gate/results/assessment_results.json), [gate_decision.json](../research_continuation/prospective_gate/results/gate_decision.json), [completion.json](../research_continuation/prospective_gate/results/completion.json) |
| `paired-checks` | Exact mathematical checks for the paired comparison and gate implementation | [theory checks](../research_continuation/theory/) |
| `assessment-reuse` | Selection from the retained assessment release, both anchor certificates and the tie-selected anchor | [assessment_selected_models.json](../research_continuation_2/retained_comparison/results/assessment_selected_models.json), [comparison_results.json](../research_continuation_2/retained_comparison/results/comparison_results.json), [comparison_table.csv](../research_continuation_2/retained_comparison/results/comparison_table.csv) |
| `public-simulation` | Exact reconstruction of all retained public simulation fits, bounds, branches and summaries | [draws_and_bounds.npz](../research_continuation_2/synthetic/results/draws_and_bounds.npz), [result index](../research_continuation_2/synthetic/RESULT_FILE_INDEX.json), [independent audit](../research_continuation_2/audit/synthetic_independent_audit.json) |

## Source data and row identities

The external source is [Covertype](https://archive.ics.uci.edu/dataset/31/covertype), Jock Blackard (1998), DOI [10.24432/C50K5N](https://doi.org/10.24432/C50K5N), supplied under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain attribution to Jock A. Blackard and Colorado State University. The raw data are not bundled. [source_provenance.json](../application/public/source_provenance.json) records the official URL `https://archive.ics.uci.edu/ml/machine-learning-databases/covtype/covtype.data.gz`, compressed size 11,240,707 bytes, and compressed SHA-256 `614360d0257557dd1792834a85a1cdebfadc3c4f30b011d56afee7ffb5b15771`. This hash concerns the publicly acquired source, not a value published by the protected-record mechanism.

The decompressed table has 581,012 rows and 55 integer columns, with zero-based column indices as follows.

| Column(s) | Meaning |
|---|---|
| 0 | Elevation |
| 1 | Aspect |
| 2 | Slope |
| 3 | Horizontal distance to hydrology |
| 4 | Vertical distance to hydrology |
| 5 | Horizontal distance to roadways |
| 6–8 | Hillshade at 9 a.m., noon and 3 p.m. |
| 9 | Horizontal distance to fire points |
| 10–13 | Four wilderness-area indicator columns |
| 14–53 | Forty soil-type indicator columns |
| 54 | Cover type, an integer from 1 to 7; the binary target equals one for type 2 and zero otherwise |

The representation consists of columns 0–53 and is treated as a fixed 54-dimensional integer input. Standardization for the public score uses only the declared development rows. The dataset's spatial organization does not supply a verified iid ecological sampling model.

[role_manifest.json](../application/public/role_manifest.json) identifies the original zero-based source-row slots. `Generator(PCG64(2401)).permutation(581012)` supplies consecutive blocks of 20,000 public-development, 200,000 training, 200,000 assessment and 161,012 initially unused indices. `role_index_sha256` binds their arrays. Row identity, rather than record values, fixes role membership.

The later public [partition manifest](../research_continuation/prospective_gate/public/partition_manifest.json) binds [assessment_indices.npy](../research_continuation/prospective_gate/public/assessment_indices.npy) and [reserved_training_indices.npy](../research_continuation/prospective_gate/public/reserved_training_indices.npy). These are one-dimensional little-endian signed 64-bit arrays of global source-row indices, of lengths 100,000 and 61,012. They partition the original unused role. They contain no feature values, targets or private-noise seeds. Load them with `numpy.load(..., allow_pickle=False)`.

Raw data are unnecessary for retained-release replay. The optional public-control verifier accepts `--source PATH`, where `PATH` is the checksum-pinned `covtype.data.gz`, to reconstruct public-development routing and check its stored public histograms. The default verifier independently checks public-only fitting from those retained histograms. Rebuilding the logistic/CART construction also requires the source and its fitting dependencies; it is not implied by the default replay result. No reserved-training predictor exists for the stopped prospective branch, and no private seed is available to regenerate its already retained assessment release.

## Public models and fitted predictors

[application/public/models.json](../application/public/models.json) contains the encoder description, logistic regression coefficients, intercept, means and scales. The score uses a fixed binary64 evaluation order, scaling by 4096, clipping and ties-to-even rounding. Nonfinite scores map to zero. At an integer threshold, equality sends the input to the left child.

The [manuscript export](reproducibility.md#covertype-table-and-figure) names the two trees by the inputs on which they split. The table maps these names to the identifiers in the public model file, the [retained intervals](../application/presentation/application_intervals.csv) and the [original exporter](../application/checks/export_application.py).

| Tree | `tree_index` | Model field | CSV `family` | Original figure heading |
|---|---:|---|---|---|
| Score tree | 0 | `score_tree` | `score_and_matched_native_G` | `Score tree (native G = ordinary)` |
| All-coordinate tree | 1 | `ordinary_tree` | `ordinary_axis` | `All-coordinate ordinary tree` |

The [original](../application/results/application_result.json) and [refined](../application/results/post_assessment_box_refinement.json) results use `score_or_matched_native_G` for the score tree. Later comparisons abbreviate this to `score`. The original table label `Ordinary` refers to the all-coordinate tree.

The `native_G_control` field in the model file and `geometric_control` in the [protocol](../application/protocol.json) describe why the [score tree](experiments.md#covertype-source-fixed-construction-and-original-releases) can test the integer score directly. In the original results, `matched_control` records that the threshold transformation preserves the score-tree family and requires no additional private release. The value of `exclusive_geometric_class_gain` is therefore zero. The comparison with the all-coordinate tree appears separately under `same_budget`.

In the [finite-law results](../results/tree_checks_result.json), `matched_ordinary_kernel_tree` records the check with references 0 and 7. The field `matrix_scalar_equalities` counts the 15 inputs at which the matrix and scalar formulas agree. The field `ordinary_vs_kernel_tree_decisions` counts the 56 threshold comparisons verified.

Codebook entries are stored in integer ticks.

| Predictor field | Meaning |
|---|---|
| `codebook_ticks`, `q` | Decoder values are `tick/q`; order is nondecreasing and repetitions are allowed. |
| `r` | Randomized-response likelihood ratio, equal to 4 in the retained application. |
| `codebook_id` | Zero-based catalog index under the fixed enumeration order. |
| `max_leaves`, `max_outputs` | Allowed leaf cap and codebook-length cap, not necessarily the values used by the selected predictor. |
| `used_leaves` | Number of retained tree cells in the selected pruning. |
| `witness` | Pairs `[node_id, action_index]`. Heap node IDs start at 1; children are `2v` and `2v+1`. Action indices are zero-based codebook indices. |
| `public_depth` | Depth of the complete public tree used to interpret the witness. |
| `score_numerator`, `score_denominator` | Exact scaled optimization score; for the retained private optimizer, division by `score_denominator × role_n` gives `noisy_risk`. |
| `noisy_risk` | Integrated loss evaluated on the released signed statistics. |
| `public_empirical_risk` | Integrated empirical loss on public-development records when supplied for a public-only fit. |

Original private models are nested by release mode and tree in [training_models.json](../application/results/training_models.json). Public-only fits are in [public_only_models.json](../research_continuation/public_only/results/public_only_models.json). Assessment-selected fits and decoded-law comparisons are in [assessment_selected_models.json](../research_continuation_2/retained_comparison/results/assessment_selected_models.json). Equality of decoded laws combines repeated decoder values before comparing exact probabilities; equal laws can have different pruning witnesses.

## Protected count releases

### Retained tiny execution fixture

[exact_release_result.json](../results/exact_release_result.json) contains deterministic `checks` and one `execution_smoke` block. The latter records 16 fixed public examples in each role, a selected model, endpoint postprocessing and `one_query_output` with `message` and `decoded_prediction`. It is an execution check, not an iid utility study. Its retained endpoints are the uninformative class lower bound zero and fitted-risk upper bound one.

Its training and assessment release schema differs from the binary-count application schema below. `noisy_integer_node_moments` maps heap node IDs to two signed integers. Before noise, a target tick `a` on grid denominator `Q` contributes `(Q−a)Q` and `aQ` to each containing node; division by `sample_size × Q²` gives normalized moments. `noisy_integer_second_moment` is null for training and a separately noised sum of `a²` for assessment. The `public` block declares `Q`, scale, path length, sensitivity, geometric parameter and privacy bound. The replay uses these retained vectors and verifies the recorded query's decoder consistency; it does not reproduce its random draw.

### Binary-count application releases

The four original files are `application/results/{training,assessment}_{finest,all_nodes}_release.json`. Each has outer fields `role`, `mode`, `contract_sha256`, `observable_scope` and `release`. The inner `release` contains `schema`, `public` and `noisy_counts`. The later [assessment_release.json](../research_continuation/prospective_gate/results/assessment_release.json) uses that inner structure directly.

| Release mode | `noisy_counts` shape | Coordinate order |
|---|---|---|
| `finest` | `[2][8][2]` | Tree index, left-to-right finest cell 0–7, target 0 then target 1 |
| `all_nodes` | `[2][15][2]` | Tree index, heap nodes 1–15 stored at array positions 0–14, target 0 then target 1 |

Every entry is a signed released integer. `public.n` is the fixed role size. Other public fields state the number of trees/nodes/coordinates, mode, geometric parameter `beta`, integer replacement sensitivity, exact and upper-bounded central privacy parameters, and the common-second-moment rule. The original finest and all-node assessment sizes are 200,000; the later finest assessment size is 100,000. Raw histograms, row routes/losses, noise values, private seeds and sampler-loop counts are absent from these protected outputs. Public synthetic counts and noise, described below, have a different status.

## Application interval and comparison records

The original [application_result.json](../application/results/application_result.json) is organized as `certificates[mode]`, then `finite_benchmark` or `conditional_iid`, with separate decision collections. Each `families` row is identified by `tree_index` and `leaf_cap`.

| Field or group | Interpretation |
|---|---|
| `fitted_lower`, `fitted_upper` | Risk endpoints for the frozen training output. |
| `family_lower`, `family_upper` | Endpoints for the minimum risk over the declared finite family. |
| `noisy_fitted_risk`, `noisy_family_minimum` | Released-statistic objective for the frozen predictor and its minimum over the family. |
| `assessment_optimal_model` | A minimizer of the released assessment objective, not an unprotected-risk optimizer. |
| `uniform_noise_allowance`, `noise_bound` | Risk allowance and underlying integer count-error radius. |
| `grid_correction`, `grid_bridge_validated` | Continuous-decoder allowance and whether its required family inclusion is validated. |
| `sampling_hypothesis`, sampling radii, `joint_failure_upper` | Statistical target and the assumptions/probability allocation of that result block. |
| `absolute_risk` decisions | Comparison of fitted upper endpoints with 0.23. |
| `same_budget` decisions | Score versus all-coordinate classes at the same leaf cap, with separate feasible-gain and class-gain endpoints. |
| `cap2_to_cap4` decisions | Expansion within the same tree; they do not compare encoders or different trees. |

The later [post_assessment_box_refinement.json](../application/results/post_assessment_box_refinement.json) preserves `coarse_endpoints` and adds unclipped lower/upper corner values, `box_lower_minimizer`, `box_upper_minimizer` and refinement-stage metadata. Negative shifted counts are permitted; final risk endpoints use the specified clipping. Its finite-benchmark class endpoints arise from uniform bounds, whereas conditional population upper endpoints retain their fixed-predictor requirements.

The public-control [assessment_results.json](../research_continuation/public_only/results/assessment_results.json) contains six `public_only_fitted_risks_and_class_headroom` rows and twelve `paired_program_comparisons`. The signed fitted-predictor comparison is `risk(public-only) − risk(original private fit)`: a positive value would favor private fitting. It is distinct from a difference between class minima. All retained paired decoded-law differences are exactly zero.

## Prospective gate and retained assessment selection

The prospective [assessment_results.json](../research_continuation/prospective_gate/results/assessment_results.json) has twelve `rows`: two trees × three caps × two targets. `assessment_sample` uses count width 36 and 99% noise coverage; `full_finite_pool` uses width 410 and 95% coverage over the uniform partition and noise. Each row contains the frozen anchor's risk, finite-class extrema, paired remaining-improvement bounds, continuous allowance, separate-interval comparator and attaining candidates. `constants` retains exact rational calibration values.

[gate_decision.json](../research_continuation/prospective_gate/results/gate_decision.json) selects the primary full-pool score/cap-four comparison and records the strict threshold, upper bound, branch and pre-decision reserved-record count. [completion.json](../research_continuation/prospective_gate/results/completion.json) records actual role indexing, whether a training release executed, the returned predictor and its intervals. The retained branch is `stop`, with zero reserved records indexed. The reported 61,012 unprocessed records are a comparison with unconditional execution of the declared two-role pipeline.

The later [comparison_results.json](../research_continuation_2/retained_comparison/results/comparison_results.json) retains two anchors per row, `public` and `assessment`, and the selected anchor. It is retrospective postprocessing of the prospective release. Its [CSV table](../research_continuation_2/retained_comparison/results/comparison_table.csv) expands these to 24 rows, keyed by `target`, `tree`, `leaf_cap` and `anchor`.

| CSV column(s) | Meaning |
|---|---|
| `decoded_equal` | Exact equality of the two decoded prediction laws on every finest cell. |
| `noisy_risk` | Anchor risk evaluated at the retained released counts. |
| `uniform_risk_lower`, `uniform_risk_upper` | Anchor endpoints on the appropriate simultaneous count event. |
| `paired_finite_upper` | Paired upper bound before the continuous allowance. |
| `paired_continuous_upper`, `separate_continuous_upper` | Remaining-improvement upper bounds including `1/400`. |
| `paired_continuous_branch`, `separate_continuous_branch` | Retrospective branch calculations at threshold 0.01. |
| `two_anchor_choice`, `two_anchor_branch` | Smaller-bound selection, preferring the public anchor on a tie, and its branch. |

These calculations do not create another prospective validation or measure an unexecuted training predictor. The `resources` block separates new selection, endpoint, paired-bound and diameter-diagnostic work from the original assessment records and privacy expenditure.

## Public synthetic files

The [protocol](../research_continuation_2/synthetic/protocol.json) fixes the finite pool, two anchors, six assessment sizes, 1,000 replicates per size, seed streams, budgets and policy definitions. [models.json](../research_continuation_2/synthetic/models.json) is an ordered list of 418 descriptions. `model_id` is its zero-based index; `codebook_tenths` divided by ten gives decoder values; `assignments` identifies codebook actions on the root or two cells. `loss_coefficient_numerators` contains four integers with common denominator 500, in order `H0Y0,H0Y1,H1Y0,H1Y1`. Model 10 is the weak constant anchor; model 265 is the good randomized-response anchor. The [analytic preflight](../research_continuation_2/synthetic/analytic_preflight.json) stores exact optimum and radius checks.

### Retained draws and bounds

Load [draws_and_bounds.npz](../research_continuation_2/synthetic/results/draws_and_bounds.npz) with `numpy.load(..., allow_pickle=False)`. Global arrays are `population_counts` with shape `(4,)`, `model_coefficients` with shape `(418,4)`, and `true_risk_numerators` with shape `(418,)`. The coefficient denominator is 500; the true-risk denominator is `500×100000=50000000`.

Per-size arrays use prefixes such as `n50_` and `n5000_`. Integer arrays use signed 64-bit storage; event/branch arrays use Boolean storage.

| Per-size suffix | Shape and meaning |
|---|---|
| `assessment_counts`, `assessment_noise`, `training_counts`, `training_noise` | `(1000,4)` public simulation counts/noise. Training counts equal the pool minus assessment counts. |
| `assessment_erm_ids`, `training_erm_ids` | `(1000,)` fitted catalog indices. |
| `erm_paired_B_numerator`, `erm_separate_B_numerator` | `(1000,)` finite-family upper-bound numerators for the assessment fit. |
| `erm_paired_witness` | `(1000,)` attaining model IDs for the paired maximum. |
| `joint_event` | `(1000,)` intersection of the assessment-noise and sampling component events. |
| `envelope_event` | `(1000,)` combined coordinate-envelope event, which can hold even when that sufficient intersection fails. |
| `{weak_constant,good_rr}_public_B_numerator` and `_public_separate_B_numerator` | `(1000,)` public-anchor paired and separate finite-family upper-bound numerators. |
| `{anchor}_public_B_witness`, `{anchor}_two_selected_ids` | `(1000,)` attaining paired candidates and two-anchor selections. |
| `{anchor}_public_gate_stop`, `{anchor}_two_gate_stop` | `(1000,)` stop indicators using the strict continuous-family threshold. |

The corresponding certificate denominator is `500×n×1000000`, retained in the protocol's radius rows and policy CSV. Add `1/400` only when forming the continuous-family bound. Published counts and noise are valid here because the entire law and simulation are public; these files are not protected-record releases.

### CSV outputs

All files below are in [research_continuation_2/synthetic/results/](../research_continuation_2/synthetic/results/).

| File | Rows and key | Important fields |
|---|---|---|
| [policy_outcomes.csv](../research_continuation_2/synthetic/results/policy_outcomes.csv) | 60,000; `(assessment_n, replicate, anchor, policy)` | Returned/assessment/potential-training model IDs; exact risk numerator/denominator; `reserved_training_run`; `policy_role_records`; `joint_event`; certificate flag/subject and both paired numerators. Replicate IDs are zero-based. |
| [policy_summary.csv](../research_continuation_2/synthetic/results/policy_summary.csv) | 60; `(assessment_n, anchor, policy)` | Mean true risk, `risk_mc_se`, run and certification rates, mean role records and SE, logical optimization-pass counts, declared central budget, public-anchor selection/stop rates. |
| [paired_comparisons.csv](../research_continuation_2/synthetic/results/paired_comparisons.csv) | 60; `(assessment_n, anchor, left_policy, right_policy)` | Mean within-replicate risk and role-record differences, always **left minus right**, with paired SEs. |
| [certificate_ablation.csv](../research_continuation_2/synthetic/results/certificate_ablation.csv) | 72; `(assessment_n, anchor, method, anchor_rule)` | Paired versus separately clipped endpoints for public, assessment or min-of-two anchors; stop rates, policy-implied role counts and risks when nonstops train. `mean_finite_certificate_B` excludes the continuous allowance. |
| [coverage_diagnostics.csv](../research_continuation_2/synthetic/results/coverage_diagnostics.csv) | 12; `(assessment_n, anchor)` | Assessment-noise, training-noise, sampling, joint-component and combined-envelope frequencies, plus bound-coverage frequencies. Training-noise frequency is diagnostic only. |

The five policy identifiers are defined in [experiments.md](experiments.md#public-synthetic-comparison). `certificate_subject` identifies the predictor whose available improvement is bounded; `not_assessed` marks the unassessed public reference. A zero `certified_no_requested_gain` for that reference means no assessment was performed, not a failed test. Empty anchor-selection summary fields denote inapplicable quantities.

A Monte Carlo SE is the sample standard deviation of 1,000 replicate values divided by `sqrt(1000)`. Paired SEs use replicate differences before calculating that standard deviation. They do not measure uncertainty due to an unknown ecological population or replace the simultaneous finite-pool guarantee. Both anchor contexts use the same underlying draws. Policy role costs are 0 for the public reference, `n` for assessment-only, `n+(M−n)×run` for a gate, and `M` for the unconditional two-role pipeline. The count-space simulator itself generates the potential training draw on every replicate.

## Verification records and unavailable quantities

The retained audit JSON files report arithmetic checks, compared hashes and their scope. They support agreement of the implemented calculations with the specified inputs; the statistical and privacy conclusions retain their mathematical assumptions. Public synthetic verification reconstructs all 418 coefficient vectors and all retained decisions without importing or running the producer. The main retrospective selection and prospective audits operate on released statistics and public artifacts rather than fresh record values.

The raw Covertype source, private-noise seeds, protected record-level diagnostics and the stopped branch's hypothetical training predictor are not included. Their absence does not block the retained numerical replay. It does prevent that replay from being interpreted as a new fit from raw records, reconstruction of private randomness, or an empirical evaluation of the unexecuted training alternative. Repository license information applies to the supplied project files; the external dataset retains its own attribution and license.
