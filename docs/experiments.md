# Experiments and retained results

This repository evaluates private fitting, risk assessment and decisions about a further training stage for fixed public representations and trees. It contains exact finite-law calculations, a retained Covertype analysis, subsequent comparisons using its releases, and one public synthetic simulation. The stages have different data and probability scopes. The original outcomes remain separate from later refinements and comparisons.

The default `python reproduce.py` command verifies the retained numerical record without reading raw Covertype records or drawing new randomness. [The data dictionary](data_dictionary.md) describes the result files, units and schemas. Replaying a retained release reproduces its postprocessing; rebuilding the public construction requires the source data, and making another private release is a separate experiment with its own privacy accounting. Installation and command details are in the [repository README](../README.md).

## Risk, families and decisions

A predictor assigns a label to each retained tree cell, applies randomized response to that label, and decodes the output to a number in `[0,1]`. For a codebook of length `k` and response ratio `r=4`, the assigned output has probability `4/(k+3)` and every other output has probability `1/(k+3)`. The per-output local privacy parameter is `log(4)`. Repeated decoder values are allowed; their probabilities are added when comparing decoded prediction distributions.

For a finite set of `N` records, the reported integrated squared risk is

$$
R(\theta)=\frac1N\sum_{i=1}^N\sum_z Q_\theta(z\mid h_i)\bigl(g_\theta(z)-y_i\bigr)^2.
$$

The inner expectation is evaluated exactly. Assessment does not sample a new prediction message for each record. A fitted predictor's risk differs from the minimum risk over a declared family: the latter optimizes over every permitted pruning, leaf assignment and codebook. A positive lower bound on `baseline class minimum − fitted score-predictor risk` establishes a feasible improvement over that baseline; an upper bound on `baseline class minimum − score-class minimum` can exclude an improvement throughout the score family. These comparisons do not measure the benefit of protected fitting over public-only fitting.

For binary targets, a predictor has one loss coefficient per cell/target pair. Let `p̂` be released counts divided by the assessment size, and suppose the simultaneous event `||p̂ − p||∞ ≤ u` holds for the target finite law. The paired upper bound for improvement still available over anchor `a` is

$$
B(a)=\operatorname{clip}_{[0,1]}\max_{\theta\in\mathcal F}
\left[(c_a-c_\theta)^\top\widehat p+u\lVert c_a-c_\theta\rVert_1\right].
$$

The maximum is over the complete declared finite family. With decoder grid spacing `1/10`, the applicable continuous-family allowance is `h=1/400`. A gate stops when `B(a)+h < γ`, thereby excluding a further improvement of `γ` over that anchor within the continuous family after the same permitted tree summaries. It does not exclude improvement using another tree, encoder or privacy budget. The simultaneous event also covers an anchor selected from the assessment release; a pointwise interval for an independently fixed predictor would not by itself justify that reuse.

## Exact finite-law fixtures

The principal deterministic fixture has representation values `0,…,7`, masses `(1/8,1/8,1/4,0,1/4,0,1/8,1/8)` and targets `(0,0,1,1,0,0,1,1)`. Its complete depth-three threshold tree has 15 nodes and eight finest cells. Both children of the root have target mean `1/2`, but four consecutive two-atom cells determine the target. Two finest cells have zero mass. The catalog consists of all 209 nondecreasing codebooks of lengths one through four on `{0,1/5,…,1}`, plus the singleton `(1/2)`, held fixed for every leaf cap. Exact rational enumeration and the dynamic program agree on the following optima at `r=4`.

| Maximum retained leaves | Minimum integrated risk | Gain over the one-cell class |
|---:|---:|---:|
| 1 | `1/4` | `0` |
| 2 | `1/4` | `0` |
| 3 | `57/250` | `11/500` |
| 4 | `4/25` | `9/100` |

The four-cell solution uses decoder `(1/5,4/5)` and only two pre-randomization labels. Its risk `4/25` equals the unrestricted private optimum on this specified law: local privacy bounds the posterior target probability between `1/5` and `4/5`, and randomized response attains the resulting squared-risk lower bound. The example establishes existence of a useful small summary, rather than a claim about every law.

The retained checks also cover an `r=2` fixture with 55 codebooks of lengths one through three on the `1/4` grid and leaf caps one through eight, repeated decoder values, empty cells, zero query privacy, one-cell trees, signed noisy moments and inconsistent internal moments.

We check the [reconstruction identity](methods.md#kahm-reconstruction) using the scalar reference values 0 and 7. We choose the Gaussian kernel $k(h,x)=\exp[-\log(2)(h-x)^2]$ and the ridge parameter $1/2$ so that the calculation can be verified using rational arithmetic. For these parameters, the fitted coordinate divided by the fitted output for the column of ones reduces to

$$
A(h)=7\frac{s\rho-b}{(s-b)(1+\rho)},\qquad
s=3/2,\quad b=2^{-49},\quad \rho=2^{14h-49}.
$$

The normalized matrix expression agrees with this formula at all 15 inputs $0,1/2,\ldots,7$. The reconstruction $A$ is strictly increasing on the real line, so $h\le a$ if and only if $A(h)\le A(a)$. This preserves the partition even outside the support of the distribution. The check verifies all 56 comparisons of the eight representation values with the seven internal thresholds. See the [retained results](../results/tree_checks_result.json) and [independent audit](../results/tree_checks_independent_audit.json).

A separate tiny execution fixture tested the mechanism's input/output path once on 16 fixed public training records and 16 fixed public assessment records. It uses a depth-one tree, cap two, target grid denominator two, nine decoder codebooks on `{0,1/2,1}`, and response ratio four. Training and assessment sensitivities are 16 and 20, with geometric parameters `16/17` and `20/21`; each role's central parameter is below one. The retained class lower endpoint is zero and fitted-risk upper endpoint is one, so the execution supplies no informative utility result. Its [retained record](../results/exact_release_result.json) also contains one randomized message and decoded value. The replay checks that pair and reproduces the noisy-vector postprocessing without drawing another message or release. Fixed public inputs and a single execution do not estimate statistical coverage or empirical privacy.

Two additional calculations concern resolution and work, without drawing a large assessment sample. With the depth-three tree, cap four, 209 grid codebooks, `131,072` records per role and central budget `1` per role, the declared ideal-Laplace inequalities give risk upper bound `356753/1638400 = 0.2177447509765625 < 0.22`, jointly with assessment coverage at probability at least `0.98`, whenever the permitted continuous-family minimum is at most `4/25`. [planning_bounds.json](../results/planning_bounds.json) records that conditional calculation. A separate discrete calculation at `n=1,000,000`, geometric parameter `15/16` and 31 released statistics gives risk radius `913/200000 = 0.004565`. If released centers equal the fixture centers, its four-cell gain lower bound is `0.08087` and its two-cell class-gain upper bound is `0.00913`; the condition on centers is not an observed outcome. The exact-release checks are in [exact_release_checks_only.json](../results/exact_release_checks_only.json).

At depth three and cap four, the named solver counts are 10,815 node/action evaluations, 3,780 split candidates and 28 streamed states, versus 208,509 exhaustive descriptions. At depth ten and cap sixteen, they are 1,475,887, 3,200,400 and 6,128, versus about `4.2339×10^18` descriptions. The latter enumeration size is calculated, not exhaustively executed. These counts exclude feature evaluation, noise generation, integer bit complexity and verification work.

## Covertype: source, fixed construction and original releases

[Covertype](https://archive.ics.uci.edu/dataset/31/covertype), by Jock Blackard (1998), contains 581,012 forest-cell records with 54 cartographic features. The source DOI is [10.24432/C50K5N](https://doi.org/10.24432/C50K5N), and the UCI record supplies the data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribution to Jock A. Blackard and Colorado State University is retained. The repository does not include the raw dataset. The [source provenance](../application/public/source_provenance.json) pins the compressed archive to SHA-256 `614360d0257557dd1792834a85a1cdebfadc3c4f30b011d56afee7ffb5b15771` and records the official acquisition URL.

The fixed encoder is the identity on the 54 integer features. The target is `Y = 1{Cover_Type = 2}`, where type 2 is Lodgepole Pine. A NumPy PCG64 permutation with public seed `2401`, without target stratification, assigns 20,000 rows to public development, 200,000 to protected training, 200,000 to protected assessment, and 161,012 to an unused pool. This is a new split, not the source's historical split. A protected unit is a complete feature/target record in its fixed role; replacement does not change the role. Public-development records are outside that contract. The source is already public, so the mechanism's guarantee does not conceal information previously published by the source. The [role manifest](../application/public/role_manifest.json) records the index identities.

We use only public development records to standardize the inputs and fit an L2-regularized logistic regression (`C=1`, intercept, L-BFGS, tolerance `1e-8`, at most 1,000 iterations). On the same records, we fit two CART trees with Gini impurity, depth at most three, minimum public leaf size 100 and seed 2401. One tree splits on the logistic regression score. The other can split on any of the 54 original coordinates. The stored binary64 score is evaluated in a fixed 54-term order, multiplied by 4096, clipped to `[-2^20,2^20]`, then rounded to the nearest integer with ties to even. Nonfinite scores map to zero. Integer threshold equality goes left. Always-left padding gives eight finest cells per tree. The [frozen public models](../application/public/models.json) retain the numerical parameters and predicates.

Each family contains every pruning with at most `m∈{1,2,4}` leaves, every leaf assignment and all 1,364 nondecreasing codebooks of lengths one through four on `{0,1/10,…,1}`. The main comparison uses a limit of four leaves for both the score tree and the all-coordinate tree. The baseline includes every permitted pruning of the particular all-coordinate tree fitted on public data.

For the public reference values 0 and 1, the scalar KAHM reconstruction $A$ with kernel $k(s,x)=\exp[-(s-x)^2]$ is strictly increasing for every positive ridge parameter. If $u$ is the integer score and $t$ the integer threshold, then $A(u/4096)\le A(t/4096)$ if and only if $u\le t$. The score tree compares these integers directly and sends equality to the left child. This test requires no kernel evaluation, additional predictor fit or additional private release. The [reconstruction-error features](methods.md#kahm-reconstruction) are optional and are not used in this application.

The original protocol was locally locked before source-body acquisition, and the public construction was frozen before protected fitting. Each method made one training release and one assessment release. These local locks record execution order; they are not externally witnessed preregistrations. The [original protocol](../application/protocol.json) fixes the parameters below.

| Released statistics across both trees | Coordinates | Replacement sensitivity | Two-sided geometric parameter | Exact central privacy per method/role | Assessment count radius |
|---|---:|---:|---:|---:|---:|
| Target-zero/one counts in finest cells | 32 | 4 | `8/9` | `4 log(9/8) < 1/2` | 74 |
| Target-zero/one counts at every node | 60 | 16 | `32/33` | `16 log(33/32) < 1/2` | 305 |

The two methods jointly use `4 log(9/8)+16 log(33/32)<1` in each role; the fixed disjoint training and assessment roles compose by their maximum. Exact integer noise draws use `secrets.randbelow` under the ideal independent-uniform-integer model. Private seeds, raw counts, individual routes/losses, sampler counts and protected-input timing are not part of the release. No noise was redrawn for a better outcome. The all-node objective uses one common second moment from the first tree's released root-one count; it does not sum inconsistent second moments across a pruning.

Failure allocation `1/200` per assessment release gives at least 99% simultaneous coverage for the original finite-benchmark risk and class intervals, conditional on the fixed assessment records and training output. The finest-cell allowance is `8×74/200000 = 0.00296`; the cap-four all-node allowance is `9×305/200000 = 0.013725`. Separate population-calibrated values require the additional, unverified premise of fresh iid assessment independent of the frozen construction and training. The source describes spatial cells and does not establish that ecological sampling premise.

### Original outcomes and later same-event refinement

The original risk target was `0.23`; the requested gain was `0.01`. The original cap-four score predictor retained two cells with decoder `(0.3,0.6)`. Its interval crossed the risk target, and both release methods left the main score-versus-all-coordinate gain comparison unresolved. The later refinement evaluated the nonnegative binary-loss coefficients at the lower and upper corners of the same count-error box, then minimized those objectives for class endpoints. It used the unchanged predictors, releases, families and confidence event, with no new records, randomness, privacy expenditure or confidence allocation. It was derived after the original endpoints had been inspected.

| Cap-four predictor | Assessment calculation | Fitted-risk interval | Certifies risk at most 0.23? |
|---|---|---|---|
| Score | Original finest-cell bound | `[0.22476178, 0.23068178]` | No |
| All-coordinate | Original finest-cell bound | `[0.22951052, 0.23543052]` | No |
| Score | Original all-node bound | `[0.21399801, 0.24144801]` | No |
| All-coordinate | Original all-node bound | `[0.21900930, 0.24645930]` | No |
| Score | Later same-event refinement | `[0.22609378, 0.22934978]` | Yes, for the finite assessment law |
| All-coordinate | Later same-event refinement | `[0.23081588, 0.23412516]` | No |

The gain comparison holds the leaf cap equal in the score and all-coordinate families. Its two endpoints concern different quantities, as defined above.

| Calculation | Leaf cap | Feasible score-predictor gain lower bound over the finite baseline | Finite class-gain upper bound |
|---|---:|---:|---:|
| Original finest-cell | 2 | `0.00739082` | `0.01923082` |
| Original finest-cell | 4 | `−0.00117126` | `0.01066874` |
| Later refinement | 2 | `0.01014362` | `0.01647802` |
| Later refinement | 4 | `0.00146610` | `0.00803138` |

At cap two, the refined finite-baseline gain exceeds `0.01`, but extending that baseline to all permitted private channels lowers the bound to `0.00764362`. At cap four, the refined finite family excludes a gain of `0.01`, but the continuous-family upper bound `0.01053138` remains inconclusive. Within the score tree, increasing the cap from two to four has continuous class-gain upper bound `0.00842` originally and `0.005756` after refinement; the corresponding refined all-coordinate bound is `0.01425592`, which does not resolve the request. Even under the additional iid premise, the refined score-risk upper endpoint is approximately `0.23353314` rounded upward, and no `0.01` population gain request is resolved.

The full cap-one/two/four outcomes and conditional population calculations are retained in [application_result.json](../application/results/application_result.json) and [post_assessment_box_refinement.json](../application/results/post_assessment_box_refinement.json). A later crossing of the threshold does not change the original rule's failure to certify it.

### Matched public-only comparison

After the original assessment had been inspected, a separate comparison minimized the same integrated loss on the 20,000 public-development records, holding the encoder, score, trees, codebooks, leaf caps, query privacy and tie rules fixed. Its fits were locked before their new assessment endpoints. Every public-only predictor has exactly the same decoded prediction distribution as each corresponding original private fit on every finest cell, including empty cells: twelve matched equalities across two trees, three caps and two private mechanisms.

| Family | Cap | Public-only leaves | Finest-cell private leaves | All-node private leaves |
|---|---:|---:|---:|---:|
| Score | 1 | 1 | 1 | 1 |
| Score | 2 | 2 | 2 | 2 |
| Score | 4 | 2 | 2 | 4 |
| All-coordinate | 1 | 1 | 1 | 1 |
| All-coordinate | 2 | 2 | 2 | 2 |
| All-coordinate | 4 | 3 | 3 | 4 |

The extra all-node subdivisions are redundant after equal decoder values are combined. These matched predictors have equal risks for every joint input/target law on their declared domain; the equality does not depend on a confidence event. The original extra 200,000 protected training records produced no predictive benefit for these retained fits. The public-only score predictor therefore inherits the refined interval `[0.22609378,0.22934978]`. Conservative finite-family remaining-improvement bounds are `0.003256` for score and `0.00330928` for all-coordinate at cap four. They are not gains caused by protected training. This retrospective result does not establish that protected fitting is unnecessary for other tasks or public samples. Evidence is in [public-only assessment results](../research_continuation/public_only/results/assessment_results.json) and the [decoded-law audit](../research_continuation/public_only/results/independent_audit.json).

### Prospective finite-pool gate

The next protocol froze the construction, six public-only fits and decision rule before inspecting new assessment outcomes. Its target is the uniform law on the original unused pool of 161,012 records. One partial Fisher–Yates draw selected exactly 100,000 indices uniformly without replacement; the complementary 61,012 indices were reserved for training. The partition is public and independent of record values, uses ideal independent uniform-integer draws without a fixed pseudorandom seed, and was not redrawn. This is a new assessment from the same source and task, not another dataset.

One joint finest-cell release uses sensitivity four, 32 coordinates and geometric parameter `4/5`, giving central parameter `4 log(5/4)<1`. Noise failure `0.01` gives radius `36`. Sampling failure `0.04` gives outward rational proportion radius `187/50000`; the combined count width is `36+100000×187/50000=410`. The full-pool event has coverage at least 95% over partition and noise, conditional on the fixed pool and construction. The selected sample's noise-only event has coverage at least 99%. Neither uses an ecological iid premise.

The primary score/cap-four gate stops only if its paired finite-family upper bound plus `1/400` is strictly below `0.01`; otherwise it fits the reserved complement once with independently drawn noise at the same central parameter. The complete conditional procedure retains `4 log(5/4)` under disjoint-role composition even when it stops.

| Target law | Joint coverage | Public-predictor risk interval | Paired continuous improvement upper bound | Separate-interval continuous upper bound |
|---|---:|---|---:|---:|
| Selected 100,000-record sample | ≥99% over noise | `[0.22561958,0.22878758]` | `0.00250000` | `0.00566800` |
| Full 161,012-record pool | ≥95% over partition and noise | `[0.20916358,0.24524358]` | `0.00603608` | `0.03858000` |

The full-pool paired calculation is `0.00353608+1/400=0.00603608<0.01`. The gate returned the frozen public predictor without indexing any reserved training record. Its mechanisms processed 100,000 records rather than 161,012 for unconditional execution of that same two-role pipeline. The public source had already been ingested; the saving concerns processing in this reserved training stage. It does not erase the earlier 200,000-record training use or establish a globally minimal data requirement. Separate intervals leave the full-pool decision unresolved, and the full-pool absolute-risk bound does not certify `0.23`, although the sample-benchmark interval does. The [gate decision](../research_continuation/prospective_gate/results/gate_decision.json), [completion record](../research_continuation/prospective_gate/results/completion.json) and [all twelve endpoint rows](../research_continuation/prospective_gate/results/assessment_results.json) retain the outcome and secondary settings.

### Selection from the retained assessment release

A subsequent retrospective comparison selected an exact integrated-loss minimizer from that same assessment release, using the original catalog and tie rules. The original uniform count event covers these assessment-dependent fits. All six selected decoded laws equal the corresponding public-only laws. The rule selecting the smaller paired bound chooses the public predictor on every tie; both primary anchors obtain `0.00603608`, while the separate bound remains `0.03858000`. No new protected record, noise draw, privacy budget or confidence allocation is used.

Assessment-only selection can return the same predictor and compute the same certificate. The retained application therefore establishes no prediction, certification or record-use advantage for conditional training over that procedure. The predictor from unconditional reserved training remains unevaluated because that training stage was never executed. The [complete comparison table](../research_continuation_2/retained_comparison/results/comparison_table.csv) and [comparison results](../research_continuation_2/retained_comparison/results/comparison_results.json) identify both anchors and both finite targets explicitly.

## Public synthetic comparison

This separate simulation uses a declared 100,000-record public pool with counts `(32500,17500,17500,32500)` in coordinate order `(H0Y0,H0Y1,H1Y0,H1Y1)`. The fixed tree has two finest cells and cap two. The catalog contains 77 sorted codebooks of lengths one or two on the `1/10` grid, including repeated values, and 418 pruning/assignment descriptions. The exact grid minimum is `0.242`; the continuous private minimum is `0.2419`. The latter follows because local privacy forces `P(H=1|Z)∈[0.2,0.8]`, hence `E[Y|Z]∈[0.41,0.59]` with mean `0.5`; binary randomized response with conditional-mean decoder `(0.41,0.59)` attains the resulting lower bound.

The weak public anchor is constant `0.5`, with risk `0.25` and true continuous remaining improvement `0.0081`. The good public anchor uses decoder `(0.4,0.6)`, with risk `0.242` and remaining improvement `0.0001`. The requested gain is `γ=0.005`; every stopping rule includes `1/400`. The law, anchors, budgets, six assessment sizes, seeds and 1,000 replicates per size were locked before the first outcomes. The [protocol](../research_continuation_2/synthetic/protocol.json), [analytic preflight](../research_continuation_2/synthetic/analytic_preflight.json) and [run record](../research_continuation_2/synthetic/results/run_record.json) retain those choices.

Assessment counts are multivariate hypergeometric draws without replacement; training counts are their exact complement. Separate PCG64 streams, constructed by `SeedSequence([2026121306,n,replicate,stream])`, use stream 0 for counts, 1 for assessment noise and 2 for training noise. Two-sided geometric noise with parameter `2/3` is the difference of two independent geometric failure counts. Each role has sensitivity two and central parameter `2 log(3/2)<1`; disjoint roles compose by their maximum. Noise failure `0.01` gives count radius 15, and sampling failure `0.04` gives a simultaneous finite-pool event of at least 95%. Counts, coefficients, radii and branch comparisons use exact integer/rational arithmetic. These are seeded public pseudorandom draws from the mathematical model, not a protected deployment.

| Policy identifier | Returned predictor | Policy-implied role records | Logical optimization passes |
|---|---|---:|---:|
| `public_only_unassessed` | Fixed public anchor | 0 | 0 |
| `assessment_erm` | Assessment-release minimizer, with its paired certificate | `n` | 2 |
| `public_anchor_gate` | Public anchor if certified; otherwise the common training fit | `n+(M−n)×run` | `1+run` |
| `two_anchor_gate` | Smaller-bound public/assessment anchor if certified; otherwise the common training fit | `n+(M−n)×run` | `3+run` |
| `unconditional_two_role` | Training-complement fit after acquiring the assessment release | `M` | 1 |

The public reference uses no central privacy budget. Every assessed policy retains the same declared budget, including on stop outcomes. Assessment ERM alone requires one minimization; its reported certificate adds one paired maximization without extra records or privacy expenditure. A learner omitting the assessment stage would use `M−n` records and is a different unconditional comparator. The two-anchor rule prefers the public anchor on a bound tie; a smaller certificate does not imply a smaller true risk.

All policies and both public-anchor contexts share each replicate's assessment and potential training draw. Counterfactual training counts and noise were generated even when a policy would stop. The table's records are therefore policy-implied role access, not actual records avoided by the count-space simulator. The two anchor contexts do not provide independent sets of 1,000 replicates.

| Assessment `n` | Assessment ERM mean risk | Risk Monte Carlo SE | Original-gate run fraction, weak / good | Two-anchor run fraction | Two-anchor mean role records |
|---:|---:|---:|---:|---:|---:|
| 50 | `0.259166` | `0.0007069372` | `1.000 / 1.000` | `1.000` | 100,000 |
| 200 | `0.244594` | `0.0001055950` | `1.000 / 1.000` | `1.000` | 100,000 |
| 1,000 | `0.242094` | `0.0000194819` | `1.000 / 1.000` | `1.000` | 100,000 |
| 5,000 | `0.242000` | `0` | `1.000 / 0.127` | `0.127` | 17,065 |
| 20,000 | `0.242000` | `0` | `1.000 / 0.000` | `0.000` | 20,000 |
| 50,000 | `0.242000` | `0` | `1.000 / 0.000` | `0.000` | 50,000 |

The training fit and both gates have risk `0.242` in every retained replicate. At `n=50`, the paired reduction relative to assessment-only fitting is `0.017166` with Monte Carlo SE `0.0007069372`, at 99,950 additional role records. The weak public anchor's risk is reduced by `0.008`; the good public anchor already has risk `0.242` without assessment or training. At `n=5000`, every assessment ERM already attains the grid optimum, yet only 87.3% of paired certificates exclude a further improvement of `0.005`; the two-anchor gate uses 12,065 more records on average than assessment-only fitting. At the two largest sizes, it matches assessment-only risk and records but adds a paired optimization pass. The weak-public gate continues because improvement over its original anchor is still attainable; stopping after selecting the assessment fit concerns a different anchor.

Separate clipped risk endpoints never resolve the threshold at any of the six sizes. A gate using only the assessment ERM as anchor has the same stop rates as the two-anchor gate, so this simulation establishes no additional empirical benefit for the public fallback. With the good public anchor, the original and two-anchor gates make the same decisions at every size. The observed tradeoff is useful extra fitting at small assessment sizes and avoidable extra fitting at larger sizes, with no record-use dominance over assessment-only learning or claim of globally optimal allocation.

For `R=1000` replicates, a reported Monte Carlo SE is the sample standard deviation divided by `√R`; paired SEs apply that formula to within-replicate differences. They measure simulation error in a mean, not a private-risk confidence interval. Zero SE denotes identical retained values, not proven zero variability. Event frequencies are diagnostics: for example, the assessment-noise event occurs in 98.9% of the `n=5000` replicates despite its nominal 99% lower guarantee. This finite Monte Carlo frequency is not substituted for the mathematical coverage statement. Full records include 60,000 policy rows, 60 summaries, 60 paired contrasts, 72 ablation rows and 12 coverage rows, linked by the [result index](../research_continuation_2/synthetic/RESULT_FILE_INDEX.json). The [independent audit](../research_continuation_2/audit/synthetic_independent_audit.json) reconstructs the retained arithmetic without importing or executing the producer or drawing new replicates.

## Computation and reproducibility scope

The original application used Python 3.12.16, NumPy 2.3.5 and scikit-learn 1.8.0 on an AMD EPYC 7763 CPU, approximately 9.7 GiB system RAM, no GPU, and one numerical-library thread for public fitting. The public simulation used Python 3.12.16 and NumPy 2.3.5. Exact optimization uses Python integers and rational endpoints; frozen public score evaluation uses binary64. Environment records are retained in [application/environment.json](../application/environment.json) and [synthetic/results/environment.json](../research_continuation_2/synthetic/results/environment.json).

One application optimization evaluates 1,364 codebooks, 75,075 node/action costs and 24,552 split pairs, with at most 28 scalar/backpointer states for the current codebook. It supplies all three caps. The original study uses eight such passes; the same-event refinement adds four. Feature evaluation, public fitting, record routing, source ingestion, rational bit complexity and verifier work remain separate costs. Stored postprocessing times exclude protected-input-dependent timing. The source ingestion implementation uses role-sized arrays and record lists, so the solver's 28-state count does not bound pipeline memory.

The retained releases suffice to replay selection and certificates. Optional source-based checks can reconstruct public-development routes and fits; raw-source acquisition is separately documented in the [data dictionary](data_dictionary.md#source-data-and-row-identities). The default numerical verification does not rebuild public models from raw data, certify hardware randomness, establish ecological iid sampling, or fit the unevaluated reserved-training predictor. These limits identify the evidence being reproduced rather than changing any retained result.
