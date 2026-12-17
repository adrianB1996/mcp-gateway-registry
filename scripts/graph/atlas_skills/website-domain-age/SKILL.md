---
name: website-domain-age
description: Find when a website's domain was registered, for example to compare it with when a project or company started. Use when someone asks how old a site is or how long before or after something its domain was created.
allowed-tools:
  - whois/whois_domain
  - fetch/fetch
  - github/get_repository
---
# Website domain age

## Steps
1. If only the project is named, find its official site (its repository page or homepage) and read it.
2. Run a WHOIS lookup on the domain and read the creation date.
3. Give the difference in the unit asked for.

## Watch out for
- Use the registered domain, not a subdomain.

## Answer with
The creation date, the domain and the difference asked for.
