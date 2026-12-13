# Contributing

Changes should identify the mathematical object or computational behavior affected and the evidence needed to verify it. Use explicit, economical prose. State the prediction law, family, privacy level, confidence event, and comparator whenever a result depends on them. Distinguish exact arithmetic, numerical approximation, and statistical uncertainty.

Preserve retained releases, fitted models, protocols, random draws and source locks. A change to an algorithm or study protocol belongs in a new source version and a separate output directory; it does not replace an unfavorable or unresolved retained result. A new experiment reports all predeclared outcomes and its full data, computation and privacy accounting. Documentation changes should not silently strengthen a guarantee.

Run `python reproduce.py` after changing the replay interface or its dependencies. For a focused change, `--stage NAME` selects the relevant checks. Update a runtime manifest only after inspecting why its files changed; an unexpected hash mismatch is not resolved by blindly replacing the expected digest. New tests should address a concrete risk, such as an objective mismatch, an omitted candidate, an invalid privacy boundary, or incorrect artifact reconstruction.

`REPLAY_INPUTS.json` binds the scientific inputs and executable checks. `FILE_MANIFEST.json` inventories the distributed files, excluding itself and local build/output directories. Refresh the distribution inventory after an authorized source or documentation change and record the resulting commit. Protocol locks retain their original coverage; `PROVENANCE.json` identifies export boundaries explicitly.

Keep the documentation self-contained. A new method defines its inputs, objective, assumptions, output, ties and exceptional cases. A result states what was measured, what was held fixed, what is averaged, and what the comparison establishes. Link to the corresponding local guide or field definition rather than leaving an unexplained internal label.
