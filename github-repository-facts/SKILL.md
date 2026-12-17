---
name: github-repository-facts
description: Look up facts about a public GitHub repository - creation date, commits, branches, pull requests, issues, owner. Use when someone asks when a project started on GitHub, who maintains it or what was merged.
allowed-tools:
  - github/search_repositories
  - github/get_repository
  - github/list_commits
  - github/list_pull_requests
  - github/search_issues
  - github/list_issues
  - github/search_users
---
# GitHub repository facts

## Steps
1. Search repositories by name or topic and pick the official one (owner, stars).
2. Get the repository for its creation date, default branch and owner.
3. List commits, pull requests or issues, filtered by date when the question has one; search users for a person.

## Watch out for
- Forks and mirrors share names; prefer the one the project's site links to.

## Answer with
The fact, the repository's full name and the date.
