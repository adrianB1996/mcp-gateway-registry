---
name: book-and-author-facts
description: Find a book's author and facts about the author - birth, death, other works - with Open Library. Use when someone asks who wrote a book or about its author's life dates.
allowed-tools:
  - open-library/get_book_by_title
  - open-library/get_authors_by_name
  - open-library/get_author_info
  - open-library/get_author_photo
---
# Book and author facts

## Steps
1. Get the book by title to find its author and first publication year.
2. Look up the author by name, then get the author's details.

## Watch out for
- Several authors can share a name; match on the book.

## Answer with
The author and the fact asked for.
