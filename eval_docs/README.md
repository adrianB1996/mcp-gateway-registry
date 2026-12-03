# Eval docs

What the evaluations taught us, written down as it happens. [evaluations/](../evaluations/README.md) holds the raw results, one folder per run. This folder holds the reading of them: what was found, why it matters, what was changed because of it, and what is still open. At the end of a piece of work its merge request summary is written from here.

| Feature | Findings | Merge request draft |
|---|---|---|
| Knowledge-graph search, eval tooling | [findings-log.md](knowledge-graph-search/findings-log.md) | [merge-request-summary.md](knowledge-graph-search/merge-request-summary.md) |
| Knowledge-graph search, Phase 1a | same log | [merge-request-phase1.md](knowledge-graph-search/merge-request-phase1.md) |

## How to write a finding

Add it to the feature's findings log when it happens, not at the end. One finding per entry, numbered in order, with:

- **Found**: what was observed, with the numbers.
- **Evidence**: the run folder under `evaluations/`, the commit, or the file and line.
- **So what**: why it matters for the feature or the eval.
- **Action**: what was changed, or what is left to do.
- **Status**: fixed, worked around, open, or decided.

A finding that weakens a security control is marked **Security** in its title and also goes in the feature's local setup notes, under the overrides section.

When a finding changes the headline of the work, update the merge request draft in the same change.
