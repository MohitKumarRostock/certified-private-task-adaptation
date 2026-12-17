# Methods

This project studies prediction and adaptation within a declared family under data, computation, and differential-privacy budgets. It distinguishes the risk of a returned predictor from the smallest risk attainable in that family. Protected sufficient statistics support both fitting and assessment; a uniform assessment event can also support a decision about whether to process a reserved training role. [Guarantees](guarantees.md) states the assumptions, derivations, and limits of these conclusions. Executable checks and their commands are described in the [repository README](../README.md).

## Data and public construction

A record is a pair $(H,Y)$, where $H=f(X)$ is a representation in a measurable space $\mathcal H$ and $Y\in[0,1]$ is a scalar target. The encoder $f$ is public and fixed independently of protected training and assessment records. The procedures require representation values and the declared public predicates; they do not require the encoder's parameters, gradients, or training procedure. This interface does not make the downstream predictor family unrestricted.

A public finite rooted full binary tree partitions $\mathcal H$. Every internal predicate is total and measurable, with fixed normalization and equality handling. Let $N$ be the number of nodes, $D$ the number of finest leaves, and $L$ the maximum number of edges on a root-to-leaf path; write $d=L+1$. Empty regions remain admissible input regions. A pruning either stops at a node or retains both children. Its terminal regions define a deterministic summary of $H$. The permitted prunings have at most a public number $m$ of terminal nodes, with $1\le m\le D$. In assignments and sums, $v\in\pi$ denotes a terminal node of pruning $\pi$.

The encoder, tree predicates, leaf budget, decoder catalog, privacy budgets, tie rules, evaluation law, and requested improvement are declared before the relevant protected record access. A public development set may determine the public construction and a reference predictor. Its acquisition and label use are separate parts of the data budget. Learning predicates from protected records would require an additional private construction procedure and a corresponding analysis.

### KAHM reconstruction

A public tree can split on features derived from the reconstruction errors of the Kernel Affine Hull Machine (KAHM). KAHM reconstruction admits an equivalent implementation through multi-output kernel ridge regression. For each public reference set, let $\mathbf X$ be the matrix whose rows are the reference vectors. A single regression uses the encoded reference vectors as inputs and the matrix $[\mathbf X,\mathbf 1]$ as responses. The last column consists of ones.

The regression uses the same kernel and ridge parameter $\lambda>0$ as the reconstruction. Let $K$ be the Gram matrix of the encoded reference vectors, $k_h$ the vector of kernel evaluations between the encoding of $h$ and the encoded reference vectors, and $B=(K+\lambda I)^{-1}$. The regression outputs are

$$
[\widehat x(h)^\top,\widehat 1(h)] = k_h^\top B[\mathbf X,\mathbf 1].
$$

Since $B$ is symmetric, the fitted coordinate vector is the numerator of the KAHM reconstruction. The fitted value for the column of ones is the sum of the unnormalized weights. Whenever this sum is nonzero, dividing the fitted coordinate vector by the fitted value for the column of ones gives

$$
\mathcal A_{\mathbf X}(h)=\frac{\mathbf X^\top B k_h}{\mathbf 1^\top B k_h}
=\frac{\widehat x(h)}{\widehat 1(h)}.
$$

In exact arithmetic, this identity preserves the reconstruction wherever it is defined. For splits based on the combined Euclidean and angular errors, set the reconstruction score to 1 wherever the reconstruction denominator or either norm in the angular term is zero. With this convention and the same threshold tie rule, the split decisions are unchanged for every input. The permitted summaries, predictor family and minimum attainable risk therefore remain unchanged.

The [two-reference example](experiments.md#exact-finite-law-fixtures) illustrates a separate property. For the scalar kernel and reference values in that example, the reconstruction is strictly increasing. This allows each threshold test to be evaluated directly on the input.

## Randomized prediction and its risk

Fix a local privacy parameter $\varepsilon\ge0$ and put $r=e^\varepsilon$. The finite public catalog $\mathcal G$ contains ordered codebooks $g=(g_1,\ldots,g_k)$ with values in $[0,1]$; repeated values are allowed. A model $\theta=(\pi,a,g)$ chooses a pruning, a codebook, and an index $a_v\in\{1,\ldots,k\}$ for each terminal node. When $h$ reaches $v$, its output index has distribution

$$
Q_\theta(z\mid h)=\frac{1+(r-1)\mathbf1\{z=a_v\}}{k+r-1},
\qquad z\in\{1,\ldots,k\},
$$

and the prediction is $g_z$. The finite family $\mathcal F$ contains every permitted pruning, codebook, and assignment. The all-input likelihood ratio is at most $r$, including on empty cells. Thus every member is $\varepsilon$-locally differentially private per randomized output.

For an evaluation law $P$ of $(H,Y)$, define

$$
R_P(\theta)=\mathbb E_{(H,Y)\sim P}\!\left[
\sum_{z=1}^k(Y-g_z)^2Q_\theta(z\mid H)\right].
$$

Prediction randomness is integrated inside the loss. Given $\theta$, an observed record therefore has a deterministic loss in $[0,1]$. Squaring the error of the channel's mean prediction would omit the conditional prediction variance and would assess a different objective.

The fitted risk is $R_P(\widehat\theta)$. The finite-family optimum is $R^*_{P,\mathcal F}=\min_{\theta\in\mathcal F}R_P(\theta)$; the minimum exists because the family is finite and nonempty. For a declared baseline class $\mathcal B$, put $R^*_{P,\mathcal B}=\inf_{\theta\in\mathcal B}R_P(\theta)$. The baseline uses the same evaluation law and bounded squared loss; its information access, privacy budget, and resource restrictions are explicit parts of the comparison. Fitted improvement is $R^*_{P,\mathcal B}-R_P(\widehat\theta)$, while class improvement is $R^*_{P,\mathcal B}-R^*_{P,\mathcal F}$. Comparing two returned predictors instead measures their program-specific risk difference. These comparisons need not agree.

## Sufficient statistics

For a codebook and assigned index, define

$$
\mu_{ga}=\frac{\sum_jg_j+(r-1)g_a}{k+r-1},
\qquad
\nu_{ga}=\frac{\sum_jg_j^2+(r-1)g_a^2}{k+r-1},
\qquad
w_{ga}=\nu_{ga}-2\mu_{ga}.
$$

The integrated loss on a record in terminal node $v$ is

$$
\ell_\theta(h,y)=y^2+\nu_{ga_v}(1-y)+w_{ga_v}y.
$$

For $n$ records and node region $C_v$, the necessary moments are

$$
A_v=\frac1n\sum_i(1-Y_i)\mathbf1\{H_i\in C_v\},
\quad
B_v=\frac1n\sum_iY_i\mathbf1\{H_i\in C_v\},
\quad
T=\frac1n\sum_iY_i^2.
$$

The empirical risk is $T+\sum_{v\in\pi}(\nu_{ga_v}A_v+w_{ga_v}B_v)$. A protected release replaces these moments by noisy values. Selection can omit the common term $T$; an absolute-risk calculation needs it once. With independently noised node moments, summing a separately noised second moment over selected leaves can change the objective. The implementation must preserve the declared common-moment formula.

For binary targets, a consistent alternative releases the finest-cell counts $N_{\ell,0},N_{\ell,1}$. Ancestor counts are sums of these released counts. The binary-loss coefficients of a selected row are

$$
c_{ga,0}=\nu_{ga},\qquad c_{ga,1}=1-2\mu_{ga}+\nu_{ga}.
$$

Both coefficients are nonnegative and their sum is at most one. A predictor assigns one such pair to every finest cell, including cells with zero count. With $p$ the vector of cell/target proportions, its risk is $R(\theta)=c_\theta^\top p$. For a joint release covering several public trees, pad each predictor's coefficient vector with zeros outside its tree block. Signed noisy counts remain signed during optimization.

The randomized-response prediction loss and the optional finite-codebook representation of optimal private prediction are studied by Mohit Kumar and Somayeh Kargaran in *Optimal Private Learning and Prediction from Representations* (2026). The finite family used here is explicitly defined above; the additional assumption needed for an all-channel comparison is stated in [Guarantees](guarantees.md#comparison-with-all-private-channels-after-the-permitted-summaries).

## Exact optimization

For fixed codebook $g$, the cost of stopping at node $v$ is

$$
C_g(v)=\min_{a\in\{1,\ldots,k\}}
\{\nu_{ga}\widetilde A_v+w_{ga}\widetilde B_v\}.
$$

Let $F_g(v,s)$ be the minimum reduced noisy cost for exactly $s$ terminal nodes below $v$. Set $F_g(v,1)=C_g(v)$. For an internal node with children $v_0,v_1$,

$$
F_g(v,s)=\min_{1\le t<s}
\{F_g(v_0,t)+F_g(v_1,s-t)\},
\qquad 2\le s\le m.
$$

Impossible states have value $+\infty$. Minimize the root value over all $g\in\mathcal G$ and $1\le s\le m$, then recover the model using stored choices. The reference tie order prefers fewer terminal nodes, then catalog order; within a codebook it prefers the smaller split count and assigned index. These choices use no additional records.

The recurrence is exact because every pruning either stops at its root or decomposes uniquely into two child prunings with additive costs. The argument permits arbitrary signed released coordinates and does not require parent-child consistency. With $J=|\mathcal G|$ and codebook lengths $k_g$, acquisition and minimization require

$$
O\!\left(nd+N\sum_{g\in\mathcal G}k_g+JNm^2\right)
$$

arithmetic and path-update operations. Streaming codebooks uses $O(Nm)$ dynamic-program storage. Encoder evaluation, predicate evaluation, random-number generation, and exact-integer bit costs are separate. A query evaluates at most $L$ predicates before sampling and decoding its output.

## Assessment reuse and conditional training

In the binary setting, let $\widehat p=\widetilde N/n$ be the released assessment proportions. A simultaneous event of the form $\|\widehat p-p_U\|_\infty\le u$ supports the evaluation law $U$ specified in [Guarantees](guarantees.md#fixed-sample-and-finite-pool-events). The assessment-selected predictor and the paired upper bound for an anchor $\vartheta\in\mathcal F$ are

$$
\begin{aligned}
\theta_A&\in\arg\min_{\theta\in\mathcal F}c_\theta^\top\widehat p,\\
B(\vartheta)&=\operatorname{clip}_{[0,1]}
\max_{\theta\in\mathcal F}
\left\{(c_\vartheta-c_\theta)^\top\widehat p
       +u\|c_\vartheta-c_\theta\|_1\right\}.
\end{aligned}
$$

The maximum bounds how much any member of the family could improve on the anchor. It is computed by the same tree recursion with maxima in place of minima. At candidate node $v$, the local cost for codebook $g$ and index $a$ is

$$
\sum_{\ell\subseteq v}\sum_{y=0}^1
\left[(c_{\vartheta,\ell,y}-c_{ga,y})\widehat p_{\ell,y}
      +u|c_{\vartheta,\ell,y}-c_{ga,y}|\right].
$$

The absolute differences must be formed in the finest cells before summation: the anchor may use different rows inside a candidate's merged terminal node. One paired maximum costs $O(D(L+1)\sum_g k_g+JNm^2)$ operations with $O(Nm+D)$ scalar workspace.

Given a frozen public predictor $\theta_0\in\mathcal F$, select the smaller of $B(\theta_0)$ and $B(\theta_A)$, preferring $\theta_0$ on a tie. For a requested improvement $\gamma>0$, return that anchor without processing reserved training records if its bound plus the declared decoder allowance $h$ is strictly below $\gamma$. Otherwise, execute one predeclared private training mechanism on the reserved role. Use $h=0$ for the finite catalog; use the justified grid allowance for the optional larger class. The training mechanism and its independent randomness are fixed before assessment.

A stop returning $\theta_A$ excludes further improvement over $\theta_A$, rather than improvement over the public predictor. An assessment-only procedure can always return $\theta_A$ without the reserved stage and can compute its own paired certificate. The conditional procedure therefore does not dominate assessment-only fitting in record use. Its comparison with a public-anchor gate and unconditional training includes an explicit risk tolerance.

The combined policy needs one empirical minimization and at most two paired maxima. Coefficient-identical anchors share a bound. Compared with the public-anchor gate, this adds one minimum pass and at most one paired pass. Exact coefficient-diameter diagnostics are additional work if requested. A failure to certify the stop condition leaves the improvement unresolved; it does not establish that further training will help.
