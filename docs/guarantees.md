# Guarantees and their assumptions

These guarantees concern the encoder, tree, predictor family, output law, and data roles defined in [Methods](methods.md). They separate statistical coverage, exact optimization, and privacy of the complete observable procedure. A checked arithmetic calculation does not by itself establish a sampling assumption or a privacy guarantee.

## Privacy contract

A protected record is the complete pair $(H_i,Y_i)$. Neighboring data sets have the same public size and differ by replacement of one such record. A central release mechanism $A$ is pure $\alpha$-differentially private if, for every neighboring $S,S'$ and measurable output event $O$,

$$
\Pr\{A(S)\in O\}\le e^\alpha\Pr\{A(S')\in O\}.
$$

This contract covers the complete release: protected statistics, fitted models, intervals, decisions, and failure indications. Computations using only the protected release and public information are postprocessing. A raw count, loss, record-dependent timing, or sampler draw count is not automatically a permitted extra output. Dwork and Roth's *The Algorithmic Foundations of Differential Privacy* provides the standard definitions and composition principles.

For each possible returned predictor, local privacy instead requires $Q_\theta(B\mid h)\le e^\varepsilon Q_\theta(B\mid h')$ for all representation inputs $h,h'$ and output sets $B$. The randomized-response rows in [Methods](methods.md#randomized-prediction-and-its-risk) satisfy this inequality entry by entry. Decoding is postprocessing. The guarantee is per randomized query output; repeated outputs about one input need composition. If a protected training record is reused as a query whose input changes under record replacement, its additional local release must also be accounted for.

The encoder and predicates are fixed independently of the protected records. Their earlier acquisition or training is outside this release contract.

## Protected vectors and exact count noise

For the bounded-target node moments, one record contributes nonnegative coordinates $(1-y,y)$ of total mass one at each visited node. Its contribution has $\ell_1$ norm at most $d=L+1$ before normalization. Replacement therefore changes the normalized node vector by at most $2d/n$. Appending the common target second moment increases this bound to $(2d+1)/n$. Independent Laplace coordinates with scale equal to sensitivity divided by a positive central budget give the corresponding private release.

For binary finest-cell counts across $b$ fixed public trees, a record contributes one count to each tree. The concatenated unnormalized vector has replacement sensitivity at most $2b$. Release each coordinate with independent noise

$$
\Pr\{Z=z\}=\frac{1-\beta}{1+\beta}\beta^{|z|},
\qquad z\in\mathbb Z,\quad 0<\beta<1.
$$

A coordinate shift of size $s$ changes its probability by a factor at most $\beta^{-|s|}$. Multiplying coordinate ratios gives pure central parameter $\alpha=2b\log(1/\beta)$ for the joint vector. Binary all-node histograms instead have sensitivity at most $2\sum_jd_j$, where $d_j$ bounds the visited nodes in tree $j$. A target second moment derived from an already released root count is postprocessing; a separately released statistic requires its own sensitivity accounting.

For rational $\beta$, the noise can be generated exactly as the difference of two independent geometric-failure counts with $\Pr\{G=j\}=(1-\beta)\beta^j$ for $j\ge0$. Exact rational arithmetic supports the stated law under ideal independent random bits. The noise law, seeds, stopping behavior, and observable outputs must match the declared mechanism. Public seeded simulations evaluate this mathematical model; they are not private deployments.

## Fixed-sample and finite-pool events

Let $p_{\rm dim}=2\sum_jD_j$ be the number of released binary coordinates. For an integer $t\ge0$,

$$
\Pr\{\max_j|Z_j|>t\}
\le\frac{2p_{\rm dim}\beta^{t+1}}{1+\beta}.
$$

Choose $t$ so that this expression is at most $\delta_z\in(0,1)$. For a fixed sample of $n$ records, let $p_S$ be its cell/target proportions and $\widehat p=\widetilde N/n$. Then

$$
\|\widehat p-p_S\|_\infty\le t/n
$$

with probability at least $1-\delta_z$ over the release randomness. This targets the uniform law on that fixed sample. It requires no independent and identically distributed (iid) sampling premise and makes no statement about an unobserved population.

For a larger finite-source target, fix a pool of $M\ge2$ records and its uniform law $U$. Freeze the public construction, then choose $1\le n<M$ assessment indices uniformly without replacement, independently of their values. The complement can be reserved for training. For $\delta_s\in(0,1)$, choose

$$
s\ge
\sqrt{\frac{[1-(n-1)/M]\log(2p_{\rm dim}/\delta_s)}{2n}},
\qquad
u=s+t/n.
$$

Serfling's inequality, in the moment-generating-function form given by Bardenet and Maillard, bounds each binary indicator's two-sided sampling deviation. A union bound over coordinates and the noise event yield

$$
E_U=\{\|\widehat p-p_U\|_\infty\le u\},
\qquad
\Pr(E_U)\ge1-\delta_s-\delta_z.
$$

Choose the allocations with $\delta_s+\delta_z<1$ for an informative confidence level. Probability is over the random index partition and the protected noise, conditional on the fixed pool and public construction. It is not nominal coverage conditional on the realized partition. Publishing a value-independent partition preserves the separate privacy guarantee conditional on each partition.

Different trees may have dependent coordinates; the union bound needs no independence between coordinates. The finite-source law includes the reserved complement. A large pool, public data availability, or exact arithmetic does not establish ecological representativeness, transfer to another source, or an iid superpopulation premise.

## Uniform risk and class bounds

Write $p$ for the proportions under the chosen fixed-sample or finite-pool law, and assume $E=\{\|\widehat p-p\|_\infty\le u\}$. For every predictor in a declared tree family, binary coefficients satisfy $c_{\theta,\ell,y}\ge0$ and $c_{\theta,\ell,0}+c_{\theta,\ell,1}\le1$. Hence

$$
R^-(\theta)=c_\theta^\top(\widehat p-u\mathbf1)
\le R(\theta)\le
c_\theta^\top(\widehat p+u\mathbf1)=R^+(\theta).
$$

Shifted counts remain signed. This inequality holds for all candidates at once. It therefore covers a predictor selected from the release itself. Taking minima gives the class interval

$$
\operatorname{clip}_{[0,1]}\min_{\theta\in\mathcal F}R^-(\theta)
\le R^*_{\mathcal F}\le
\operatorname{clip}_{[0,1]}\min_{\theta\in\mathcal F}R^+(\theta).
$$

The same minimum recurrence computes both endpoints. A simpler uniform allowance for one tree with $D$ finest cells is $Du$, since $\|c_\theta\|_1\le D$. The shifted-count calculation retains the actual coefficients and can be sharper.

If a declared baseline class has valid endpoints $L_{\mathcal B},U_{\mathcal B}$ and a fitted enhancement has upper endpoint $U_{\widehat\theta}$, the comparison is

$$
L_{\mathcal B}-U_{\widehat\theta}
\le R^*_{\mathcal B}-R(\widehat\theta)
\le R^*_{\mathcal B}-R^*_{\mathcal F}
\le U_{\mathcal B}-L_{\mathcal F}.
$$

The first difference certifies a fitted improvement when it is at least the requested amount. The last excludes that improvement throughout the enhancement family when it is strictly smaller than the request. All endpoints must concern the same target, loss, evaluation law, and stated classes. Enlarging either class requires a justified correction for that class.

## Paired improvement and assessment selection

For an anchor $\vartheta\in\mathcal F$, its attainable improvement is $H(\vartheta;\mathcal F)=R(\vartheta)-R^*_{\mathcal F}$. On $E$, every anchor/candidate pair obeys

$$
\left|R(\vartheta)-R(\theta)
-(c_\vartheta-c_\theta)^\top\widehat p\right|
\le u\|c_\vartheta-c_\theta\|_1.
$$

Maximizing the upper endpoints and clipping gives $H(\vartheta;\mathcal F)\le B(\vartheta)$, where $B$ is defined in [Methods](methods.md#assessment-reuse-and-conditional-training). Clipping is valid because an anchor in the family has headroom in $[0,1]$. This is one deterministic implication of the coordinate event for all pairs, so neither anchor nor candidate must be independent of the release.

Subtracting coefficients before taking their absolute values preserves cancellation. The resulting un-clipped paired interval is contained in the difference of the two un-clipped individual intervals, by the triangle inequality. This does not assert dominance over every alternative interval method or over separately clipped endpoints. Equal coefficient vectors imply equal binary squared risks and zero paired width; equality of full decoded prediction distributions is a stronger statement requiring comparison of those distributions.

For the exact assessment minimizer $\theta_A$, define $g_\theta=(c_\theta-c_{\theta_A})^\top\widehat p\ge0$ and $D_A=\max_{\theta\in\mathcal F}\|c_{\theta_A}-c_\theta\|_1$. For every released vector,

$$
B(\theta_A)=\operatorname{clip}_{[0,1]}
\max_{\theta\in\mathcal F}
\{u\|c_{\theta_A}-c_\theta\|_1-g_\theta\}
\le\min\{1,uD_A\}.
$$

Thus the assessment-only fit already has a diameter-based guarantee, and computing its paired maximum can sharpen it through empirical loss gaps. Since each coefficient vector has total mass at most $D$, the public family diameter is at most $2D$. None of these bounds makes an unresolved result evidence that training will help.

## Comparison with all private channels after the permitted summaries

An optional extension compares the finite catalog with all $\varepsilon$-locally private channels and $[0,1]$-valued decoders after the same allowed summaries. It uses the following structural result from Mohit Kumar and Somayeh Kargaran, *Optimal Private Learning and Prediction from Representations* (2026): for finite positive $\varepsilon$, an optimum can be represented by randomized response with a conditional-mean decoder, positive pre-randomization selection probabilities for all its indices, and at most

$$
K_\varepsilon=
\max\left\{2,\left\lceil\frac{e^{2\varepsilon}+3}{2}\right\rceil-1\right\}
$$

outputs. This structural result is an additional prerequisite for the all-channel extension. The finite-catalog bounds above do not require it.

A summary with at most $m$ states then needs at most $K=\min(m,K_\varepsilon)$ selected indices. For an integer $q\ge1$, suppose the catalog contains every nondecreasing codebook on $\{0,1/q,\ldots,1\}$ of lengths one through $K$, including repeated values and all leaf assignments. At $\varepsilon=0$, use the constant optimum and $K=1$. Write $\mathcal C$ for this larger private-summary class.

For each summary, hold an optimal channel fixed and round each value of its conditional-mean decoder $g^*(Z)=\mathbb E[Y\mid Z]$ to the nearest grid point using a fixed monotone tie rule. Retain its selected index in every summary cell. The channel remains private, and conditional-mean orthogonality gives

$$
R(Q^*,g^{\rm grid})-R(Q^*,g^*)
=\mathbb E[(g^{\rm grid}(Z)-g^*(Z))^2]
\le h_q:=\frac1{4q^2}.
$$

Minimizing over the finite pruning family proves $0\le R^*_{\mathcal F}-R^*_{\mathcal C}\le h_q$. Consequently $B(\vartheta)+h_q$ bounds improvement over any predictor in $\mathcal C$. The correction is an approximation allowance, not an extra confidence term. It does not permit another tree, a larger leaf cap, another privacy level, or arbitrary encoder adaptation. The full grid contains $\sum_{k=1}^K\binom{q+k}{k}$ codebooks, so a fine grid or growing output bound can make exhaustive catalog processing expensive.

## Conditional training: risk, records, and complete privacy

Compare the two-anchor rule with the public-anchor rule using the same release, family, requested $\gamma$, and allowance $h$. Use $\mathcal C=\mathcal F$ and $h=0$ for the finite comparison, or the larger private-summary class and $h=h_q$ for the justified extension. Their run indicators satisfy

$$
I_2=\mathbf1\{\min[B(\theta_0),B(\theta_A)]+h\ge\gamma\}
\le
I_0=\mathbf1\{B(\theta_0)+h\ge\gamma\}
$$

for every release. Couple both to the same potential training invocation, with identical reserved records, fixed mechanism, and random bits. When both run, their output and record-access trace coincide. When only the original rule runs, the revised rule avoids that trace. Thus it indexes no more distinct role records, without conditioning on a confidence event.

Let $\Theta_2,\Theta_0$ be their outputs and $\theta_T\in\mathcal F$ the potential unconditional training output. On $E$, a revised stop has risk less than $R^*_{\mathcal C}+\gamma$, while each comparison output has risk at least $R^*_{\mathcal C}$. On a revised run all outputs coincide. Therefore

$$
R(\Theta_2)\le R(\Theta_0)+\gamma,
\qquad
R(\Theta_2)\le R(\theta_T)+\gamma
$$

on the same event. These are one-sided risk tolerances, not exact risk dominance or confidence conditional on stopping. The potential training output need not be computed on a stopped branch. Against assessment-only fitting, the corresponding tolerance holds on a stop; no such comparison follows on a run. Assessment-only fitting always avoids the reserved role.

For privacy, condition on the public partition. A changed assessment record affects the fit, anchor choice, gate, and later outputs only through the assessment release; with other-role records fixed, the optional training call is randomized postprocessing. A changed training record leaves the assessment and gate law unchanged: the stop branch has no training-dependent output, and the run branch uses the fixed $\alpha_{\rm tr}$-private mechanism. Fixed disjoint roles therefore give central parameter $\max(\alpha_{\rm as},\alpha_{\rm tr})$ for the complete procedure, including its observable skip indication. Overlapping roles or additional releases on the same records require composition. A stop does not retroactively remove earlier acquisition or change the declared global budget.

## Separate iid learning and assessment statements

Population claims about a distribution beyond a declared finite source require an explicit sampling premise. Suppose assessment records are iid from $P$, and the family and evaluated fitted predictor are fixed independently of those records. Let $\widehat a=\min_{\theta\in\mathcal F}\widehat R(\theta)$ and let $\theta^*$ minimize population risk. Since $\widehat a\le\widehat R(\theta^*)$, one-sided Hoeffding concentration gives

$$
\Pr\!\left\{\widehat a>R^*_{P,\mathcal F}+
\sqrt{\frac{\log(1/\delta_L)}{2n}}\right\}\le\delta_L.
$$

Choose $\delta_L,\delta_U\in(0,1)$. If the protected objective uniformly differs from the empirical objective by at most $\eta$ on a noise event of failure at most $\delta_z$, valid endpoints are

$$
\begin{aligned}
L_{\mathcal F}
&=\operatorname{clip}_{[0,1]}
\left(\widetilde a-\eta-\sqrt{\frac{\log(1/\delta_L)}{2n}}\right),\\
U_{\widehat\theta}
&=\operatorname{clip}_{[0,1]}
\left(\widetilde R(\widehat\theta)+\eta+
\sqrt{\frac{\log(1/\delta_U)}{2n}}\right).
\end{aligned}
$$

Their joint coverage is at least $1-\delta_z-\delta_L-\delta_U$. Class-lower coverage uses a fixed population comparator and needs no sampling union bound over the family. Informative width, or a fitted upper bound after assessment-based selection, needs an appropriate uniform argument. This distinction is developed in Kumar and Kargaran's *A Hierarchy of Risk Certificates for Representation-Based Prediction* and is related to the empirical model-falsification analysis of Müller, Luo, and Barber.

For a finite family with a public cardinality upper bound $M_{\mathcal F}$, Hoeffding and a union bound give $\sigma=\sqrt{\log(2M_{\mathcal F}/\delta_s)/(2n)}$ uniformly over all empirical risks. If a noisy empirical minimizer has uniform objective error at most $\eta$ and verified optimization tolerance $\xi$, comparison with a population minimizer gives $R_P(\widehat\theta)\le R^*_{P,\mathcal F}+2\sigma+2\eta+\xi$ on the joint sampling/noise event. Such iid guarantees are different from the without-replacement finite-pool guarantee. They must not be inferred from the size or public availability of a benchmark.

## Verification boundary

Exact enumeration or dynamic-program replay checks the specified arithmetic and optimizer. Exact rational tails verify the declared confidence constants. Neither check proves a sampling design, physical entropy independence, hardware side-channel protection, or production security. The implemented noise law and complete observable interface remain assumptions of the privacy claim.

The bounds concern the stated target scaling, loss, encoder, predicates, decoder family, privacy parameters, and evaluation law. Target quantization or numerical approximation requires a declared error allowance; it cannot be silently substituted into an exact claim. These results do not establish fairness, adversarial robustness, ecological generalization, or globally optimal data and computation allocation. [Experiments](experiments.md) and the [data dictionary](data_dictionary.md) identify the concrete records, parameters, and measured quantities used by the reproducibility checks.

## References

- Cynthia Dwork and Aaron Roth (2014). *The Algorithmic Foundations of Differential Privacy*. Foundations and Trends in Theoretical Computer Science 9(3–4), 211–407. [Author-hosted text](https://www.cis.upenn.edu/~aaroth/Papers/privacybook.pdf).
- Wassily Hoeffding (1963). *Probability Inequalities for Sums of Bounded Random Variables*. Journal of the American Statistical Association 58(301), 13–30. DOI: 10.1080/01621459.1963.10500830.
- Robert J. Serfling (1974). *Probability Inequalities for the Sum in Sampling without Replacement*. The Annals of Statistics 2(1), 39–48. DOI: 10.1214/aos/1176342611.
- Rémi Bardenet and Odalric-Ambrym Maillard (2015). *Concentration Inequalities for Sampling without Replacement*. Bernoulli 21(3), 1361–1385. The moment-generating-function form used above is Proposition 2.2. [arXiv:1309.4029](https://arxiv.org/abs/1309.4029).
- Mohit Kumar and Somayeh Kargaran (2026). *A Hierarchy of Risk Certificates for Representation-Based Prediction*. [arXiv:2611.33333](https://arxiv.org/abs/2611.33333).
- Mohit Kumar and Somayeh Kargaran (2026). *Optimal Private Learning and Prediction from Representations*. No public identifier has been verified for this title; none is inferred here.
- Manuel M. Müller, Yuetian Luo, and Rina Foygel Barber (2025). *Are All Models Wrong? Fundamental Limits in Distribution-Free Empirical Model Falsification*. Proceedings of Machine Learning Research 291, 4271–4308. [Publisher record](https://proceedings.mlr.press/v291/muller25a.html).
