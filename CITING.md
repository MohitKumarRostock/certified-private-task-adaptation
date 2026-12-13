# Software citation

Cite the software authors, title, repository, and the exact commit used:

Mohit Kumar and Somayeh Kargaran. *Certified Private Task Adaptation*. 2026. https://github.com/MohitKumarRostock/certified-private-task-adaptation.

Obtain the immutable revision with:

```bash
git rev-parse HEAD
```

Include that full commit identifier in the citation or experimental record. GitHub exposes the immutable source tree at the repository URL followed by `/tree/` and that identifier. The branch `reproducibility/reference-v0.6` selects the initial retained-result implementation but may later move; the commit identifies the exact revision.

A reproducible result should additionally identify the stage, protocol or result file, relevant SHA-256 digest from `REPLAY_INPUTS.json`, and any locally regenerated report. The public simulation's master seed is part of its declared protocol. Seeds for the protected releases are not published. Running the retained-result checker and generating a fresh randomized experiment are different operations and should be described accordingly.

`CITATION.cff` supplies software metadata for citation tools. The MIT identifier concerns the Python-code license described in `LICENSE_SCOPE.md`; it does not relicense an external dataset. No archival DOI is assigned by this repository.
