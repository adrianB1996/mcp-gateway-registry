# Evaluations

Filed results for features whose quality is measured rather than asserted. What the results taught us, and the draft merge request summary, are written up in [eval_docs/](../eval_docs/README.md). Each feature has a folder with an index of its runs, and each run has its own folder with the raw report and a note on how it was produced. Decisions about a feature, such as which model the eval uses or whether a change helped, cite a run here.

| Feature | Index | Tooling |
|---|---|---|
| Knowledge-graph search | [knowledge-graph-search/README.md](knowledge-graph-search/README.md) | [scripts/brain_eval/](../scripts/brain_eval/README.md) |

## Rules

1. A change that can move a feature's results ships with a run filed here, and its pull request states the paired difference against the current baseline.
2. Compare runs with a paired test on the same items, not by comparing two averages. For knowledge-graph search, `scripts/brain_eval/compare_runs.py` does this.
3. Only compare runs that differ in the one thing being tested. Same corpus, same model, same prompt and same settings, unless the model is what is being tested. The comparison script warns when the model, prompt or corpus differ.
4. A run that was stopped or went wrong is still filed if a decision rests on it, with the problem stated in its note.
5. Reports hold no tokens, passwords or personal data. Check before committing a new kind of report.

## A run folder

`<feature>/runs/<YYYY-MM-DD>-<what>/`, for example `knowledge-graph-search/runs/2026-11-29-tasks-arm-a-nemotron/`:

| File | Contents |
|---|---|
| `report.json` | The report the tool wrote, unedited. A run with several reports names them by what differs, such as `qwen3.6-35b.json` |
| `run.md` | What was tested and why, the exact command, the code commit, the model and its digest, the corpus hash, the machine, the headline numbers, and anything that went wrong |

Then add a row to the feature's index, and update the current baseline there if the run replaces it.
