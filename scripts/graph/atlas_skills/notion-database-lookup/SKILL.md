---
name: notion-database-lookup
description: Query a team database kept in Notion - apartment listings, ad campaigns, budgets, customer feedback or staff surveys. Use when someone says "our database" or "the workspace" and the data lives in Notion.
allowed-tools:
  - notion/API-post-search
  - notion/API-post-database-query
  - notion/API-retrieve-a-database
---
# Notion database lookup

## Steps
1. Search Notion for the database by its topic (apartments, campaigns, finance, feedback).
2. Retrieve the database to see its properties and their types.
3. Query it with filters on the properties asked for (dates, type, price, status); page through if there are more results.
4. Compute the answer; use a calculator or code for averages and percentages.

## Watch out for
- Property names are case sensitive in filters.
- Select fields need the exact option text.

## Answer with
The answer plus the rows or pages it came from.
