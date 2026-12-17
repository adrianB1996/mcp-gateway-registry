---
name: clinical-trials-lookup
description: Find clinical trials by condition, sponsor or date in the public trial registry, and count them over time. Use when someone asks about studies for a disease or who ran them.
allowed-tools:
  - clinicaltrialsgov-mcp-server/clinicaltrials_list_studies
  - clinicaltrialsgov-mcp-server/clinicaltrials_search_studies
  - clinicaltrialsgov-mcp-server/clinicaltrials_get_study
  - clinicaltrialsgov-mcp-server/clinicaltrials_analyze_trends
---
# Clinical trials lookup

## Steps
1. List or search studies with the condition and date filters.
2. Get the study for its sponsor, start date and status.
3. Analyse trends for counts over time.

## Answer with
The study id (NCT number) and the fields asked for.
