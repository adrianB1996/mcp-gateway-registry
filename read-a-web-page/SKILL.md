---
name: read-a-web-page
description: Read a specific web page or list the user links to, and pull out the part they need. Use when the user gives a URL or names a page to read.
allowed-tools:
  - fetch/fetch
  - ddg-search/fetch_content
  - oxylabs/universal_scraper
---
# Read a web page

## Steps
1. Fetch the URL.
2. If the page is long or blocked, use the scraper, then extract the part asked for.

## Answer with
The extract and the URL.
