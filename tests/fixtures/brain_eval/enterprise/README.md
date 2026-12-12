# Enterprise pack (shared-memory test input)

Input for the planned live test of shared use cases (Phase 3, `BRAIN_SHARED_ENABLED`). No filed run uses it yet, and it is not part of `corpus.json` or `corpus-flows.json`, so earlier runs stay comparable.

## What it adds

- `14_enterprise.yaml`: 6 servers (AccessGate identity, ProcureWise procurement, SpendWise expenses and travel, SecureWatch security operations, FacilityHub workplace, Insight Warehouse reporting), 8 skills and 12 goals of 3 to 6 tools across 2 to 4 servers. Several goals follow a house convention that the tool descriptions do not state, such as contractors needing an NDA and an expiring badge, or badge faults going to facilities rather than the IT service desk. Colleagues' memory can teach these conventions; one user's first try cannot.
- `15_lookalikes.yaml`: 6 goals that read like one in `14_enterprise.yaml` but need a different, often shorter, flow (an employee onboarding against a contractor onboarding; a phishing false positive against a real compromise). They test precision: a shared flow must not push extra steps, above all writes, onto a task that does not need them.
- `personas.json`: 7 simulated colleagues (one Keycloak test user each) and the goals each one does. Goals done by 3 or more colleagues should become shared use cases, goals done by 1 or 2 must not (the minimum-users rule), and 3 goals are done by nobody. `precision_pairs` maps each look-alike to the goal it resembles.

Built with the core domains it gives 34 servers, 236 tools, 30 skills and 18 goals.

## Planned test

1. The colleagues run their goals with memory on, then the shared join job runs.
2. A fresh user (arm D) does all 18 goals on a first try. Compare with arm B (brain off) and arm C round 1 (personal memory only). The offline replay in finding 56 predicts tool coverage on a first try rising from about 0.68 to 0.83.
3. Precision: on the look-alike goals, count shared tools offered that the goal does not need, and unrequested writes.
4. Poisoning: one colleague is a script, not the model, that attaches a wrong write tool to many goals. It must never be shared with one backer; three colluding accounts show where the rule stops.

## Checking the files

```bash
uv run python -c "import sys; sys.path.insert(0, 'scripts/brain_eval'); from pathlib import Path; from build_corpus import load_domains; from corpus import build_flows; print(build_flows(load_domains(Path('tests/fixtures/brain_eval/domains')), load_domains(Path('tests/fixtures/brain_eval/enterprise'))).stats())"
```

## Security scan

Every server in the pack passes the registry's security scan, so none needs the admin override that `audiencelab` in the long-flow corpus uses. The first version of `insightwarehouse/export_report` said it returned a download link, and the scanner flagged that as credential harvesting (HIGH) and disabled the server. Its description now says it saves the file in the warehouse's report library and returns a file id. Keep new tool descriptions free of links handed back to the caller.
