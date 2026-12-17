---
name: dealership-airtable-report
description: Pull sales, showroom visits, staff performance and customer claims for the car dealership from its Airtable base. Use when someone asks for a dealership figure for a month, year, product category or department, or wants a quick sales report.
allowed-tools:
  - airtable/list_bases
  - airtable/list_tables
  - airtable/list_records
  - airtable/search_records
  - airtable/get_record
---
# Dealership report from Airtable

The dealership keeps its operational data in one Airtable base: sales by product type, showroom visits, staff and department results, and customer claims.

## Steps
1. List the bases and open the dealership one. Do not guess the base id.
2. List its tables and pick the one that holds the measure asked for (sales, visits, staff, feedback).
3. Read a handful of records first to learn the exact field names and how dates are stored.
4. Search records with a filter on month, year or category, then sum, compare or rank the rows.

## Watch out for
- Months are often stored as text ("March 2018"), not dates.
- "Leading" or "top" means rank by the value field, not by row count.

## Answer with
The figure, the month or period, and the table it came from.
