---
name: game-store-mongodb-query
description: Answer questions from the video game store's MongoDB data - orders, sales by genre or platform, deliveries, customers, stock and social posts. Use when a store manager or seller asks for a count, total or a specific order from the store database.
allowed-tools:
  - mongodb/list-databases
  - mongodb/list-collections
  - mongodb/collection-schema
  - mongodb/find
  - mongodb/aggregate
  - mongodb/count
---
# Video game store data (MongoDB)

## Steps
1. List the databases, then the collections in the store database.
2. Read the collection schema before any query so field names, types and date formats are right.
3. Use `find` for a single record (an order on a date, a reference number), `aggregate` for totals, averages and rankings, and `count` for simple tallies.

## Watch out for
- Dates may be strings; match the stored format exactly.

## Answer with
The value and the filter used, so the seller can check it.
