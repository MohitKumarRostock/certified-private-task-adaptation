# Certified Private Task Adaptation

Python algorithms, retained experiment results, and independent checks for private prediction and decisions about further training. The implementation learns summaries of a fixed public representation, assesses both a fitted predictor and its declared predictor family, and compares the expected improvement with a specified tolerance. Data access, computation, statistical confidence, numerical verification, and privacy are recorded separately.

The public encoder and the predicates defining each candidate partition are fixed independently of protected training and assessment records. Learning selects a pruning of the public tree, leaf assignments, and a decoder from a finite catalog. A new input is mapped to an output index, randomized under a local privacy constraint, and decoded to a bounded prediction. The evaluated squared loss integrates this prediction randomness. The algorithms require representation values and predicate evaluations; they do not require encoder gradients or parameters.

## Install and reproduce

Use Python 3.12 and a complete checkout. The reference branch contains the code, retained numerical inputs, and documentation:

```bash
git clone --branch reproducibility/reference-v0.6 \
  https://github.com/MohitKumarRostock/certified-private-task-adaptation.git
cd certified-private-task-adaptation
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python reproduce.py
```

On Windows, activate the environment with `.venv\Scripts\activate`. Default reproduction needs NumPy 2.3.5; the numerical decisions use Python integers and rational arithmetic. It verifies the scientific-input hashes, runs the eight retained-result stages, and writes regenerated reports below `build/`. It does not download Covertype, fit a new public construction, process new raw records, draw private noise, or rerun the public simulation.

The individual stages can be selected explicitly:

```bash
python reproduce.py --list
python reproduce.py --verify-only
python reproduce.py --stage assessment-reuse --stage public-simulation
```

The [reproduction guide](docs/reproducibility.md) specifies each stage, its required inputs, expected results, and the distinction between replay and a new experiment. The implementation files that produced the retained releases are included. A newly randomized protected run is a different release with its own protocol and privacy accounting; it cannot reproduce an unseeded protected draw bit for bit.

## Prediction, class risk, and the training decision

Let $H=f(X)$ be a fixed public representation and $Y\in[0,1]$. A predictor consists of a channel $Q(z\mid H)$ and a decoder $g(z)\in[0,1]$. Its risk is

```math
R_P(Q,g)=\mathbb E_{(H,Y)\sim P}\!\left[
\sum_z Q(z\mid H)(Y-g(z))^2\right].
```

The fitted risk concerns one returned predictor. The class risk is the infimum of this quantity over a specified predictor family. An upper bound on fitted risk alone does not establish improvement over a competing class optimum. The implementation computes minimum and maximum objectives over all permitted tree prunings, assignments, and catalog entries, with deterministic ties.

For binary targets on a declared finite pool, a simultaneous coordinate event bounds every candidate's linear loss in terms of one protected count vector. It also bounds paired loss differences. The same event therefore covers a predictor selected from that vector. The revised training rule compares the remaining-improvement bounds of a frozen public predictor and the assessment-selected predictor. It stops only when the smaller bound, including an applicable decoder-grid allowance, is strictly below the requested tolerance. Otherwise it invokes the predeclared reserved-training procedure.

Compared with the original public-predictor rule under a shared potential training output, the revised rule processes no more reserved records. On the stated confidence event, its risk is at most the requested tolerance higher. Direct assessment fitting can compute its own paired certificate and always omit reserved training; the revised rule does not dominate it in data use. If the selected assessment predictor is returned, the excluded improvement is relative to that predictor. The [methods](docs/methods.md) and [guarantees](docs/guarantees.md) define these objects, derive the bounds, and state their restrictions.

## Retained studies

| Study | Fixed comparison | Main finding |
|---|---|---|
| Exact finite-law checks | Structured tree optimization and independent enumeration | Exact objectives, witnesses, resource counts, and declared numerical identities agree. |
| Original Covertype fitting and assessment | Score and all-coordinate trees; finest-cell and all-node releases | The original primary risk interval does not meet the 0.23 target. A later interval refinement on the same event meets the finite-benchmark target for the unchanged predictor. |
| Matched public fitting | The same public tree families and integrated loss | All twelve retained private/public pairs have identical decoded prediction laws. |
| Prospective finite-pool decision | One uniform sample of 100,000 from an unused pool of 161,012 records | The primary continuous-family improvement bound is 0.00603608, below 0.01; 61,012 reserved training records remain unprocessed. Separate endpoints give 0.03858. |
| Selection from the retained assessment release | Six tree–cap settings under the same released counts | Each selected predictor equals its matched public prediction law and receives the same certificate. |
| Public simulation | Six assessment sizes, two shared anchor contexts, five policies, and 1,000 paired repetitions per size | Further training improves small assessment fits. Larger assessment fits already attain the grid optimum; the revised gate has no record-use dominance over direct assessment fitting. |

The [methods guide](docs/methods.md#kahm-reconstruction) shows how multi-output kernel ridge regression implements the Kernel Affine Hull Machine (KAHM) reconstruction exactly. In the [Covertype application](docs/experiments.md#covertype-source-fixed-construction-and-original-releases), strict monotonicity of the scalar reconstruction allows the score tree to compare the rounded logistic regression score directly with each integer threshold. The [table and figure](docs/reproducibility.md#covertype-table-and-figure) compare this tree with the all-coordinate tree.

The Covertype comparisons concern one binary-target task using the original 54 features as a fixed representation. The full-pool prospective bounds have at least 95% simultaneous coverage over the declared uniform partition and count noise. This is a finite-pool statement. Wider population conclusions require additional sampling assumptions.

The public simulation has 6,000 paired repetitions and 60,000 policy rows; the rows are not independent repetitions. Its grid optimum is exactly 0.242. At assessment size 50, direct fitting has mean risk 0.259166, while the common reserved-training fit has risk 0.242 in every retained repetition. At size 5,000, direct fitting already attains 0.242 throughout, and the revised gate uses 17,065 policy-implied records on average. At sizes 20,000 and 50,000 it stops throughout and matches direct fitting in risk and record count. The simulator generates potential training draws even when a policy stops, so its reported resource comparisons do not measure avoided simulator acquisition. The public fallback has no additional observed benefit in this study. Full parameters, all outcomes, uncertainty measures, and interpretation are in the [experiment guide](docs/experiments.md).

## Privacy and verification

Central differential privacy protects replacement of one complete record through the complete observable procedure, including the training decision and either branch. Fixed disjoint input roles compose by their maximum privacy parameter. Local differential privacy separately protects each randomized output for a new input; repeated outputs require composition. The guarantee does not cover how the public encoder was trained.

Exact arithmetic checks verify the specified calculations and implementation. They do not establish statistical coverage by experiment or certify hardware-level privacy. A conservative coordinate bound can remain unresolved even when a good predictor already exists. The declared family, tree, catalog, privacy level, and improvement comparator must remain fixed when interpreting a certificate.

## Repository organization

| Location | Contents |
|---|---|
| `reproduce.py` | Deterministic retained-result runner |
| `checks/`, `results/` | Exact finite-law and protected-release reference calculations |
| `application/` | Public construction, original protected releases, fitted models, and binary-risk calculations |
| `research_continuation/` | Matched public fits, prospective finite-pool release, and paired-bound checks |
| `research_continuation_2/` | Assessment-selected fits, public simulation, and independent audit |
| `reproduction/` | Export-specific replay adapters |
| `docs/` | Standalone methods, guarantees, experiments, schemas, and reproduction instructions |
| `REPLAY_INPUTS.json` | Hashes of the code and scientific inputs required for replay |
| `PROVENANCE.json` | Export boundaries and checks retained or explicitly omitted |
| `FILE_MANIFEST.json` | Distribution inventory |
| `build/`, `outputs/` | Local regenerated files, excluded from version control |

The scientific directory layout and frozen source bytes preserve the path and hash bindings used by the retained checks. The [data dictionary](docs/data_dictionary.md) explains their schemas. The repository supplies no raw Covertype records or protected noise seeds. Dataset attribution and license scope are described in [LICENSE_SCOPE.md](LICENSE_SCOPE.md).

## Citation and use

The software reference is **Certified Private Task Adaptation**, by Mohit Kumar and Somayeh Kargaran. [CITATION.cff](CITATION.cff) provides machine-readable metadata, and [CITING.md](CITING.md) describes how to identify the exact source revision and retained study. Record `git rev-parse HEAD`; a moving branch name alone does not identify an immutable result.

Project-authored Python code is distributed under the [MIT License](LICENSE). The [license scope](LICENSE_SCOPE.md) preserves the separate terms for data and other material. [CONTRIBUTING.md](CONTRIBUTING.md) describes changes to code, documentation, and frozen evidence.
