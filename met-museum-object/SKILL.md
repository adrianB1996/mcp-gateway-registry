---
name: met-museum-object
description: Find an artwork at the Metropolitan Museum of Art and read its record - title, artist, date, credit line, dimensions, department. Use when someone asks about a piece in the Met's collection.
allowed-tools:
  - met-museum/search-museum-objects
  - met-museum/get-museum-object
  - met-museum/list-departments
---
# Met Museum object

## Steps
1. Search museum objects by title or artist; list departments first if the department matters.
2. Get the object for its full record.
3. Read the field asked for.

## Watch out for
- Searches return many ids; check the artist and date before using one.

## Answer with
The field asked for and the object's title and id.
