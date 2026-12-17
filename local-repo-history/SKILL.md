---
name: local-repo-history
description: Answer questions about a git repository on the user's computer - first commit, who committed on a date, what a commit changed, unstaged files. Use when the user asks about the history of a local project or snapshot.
allowed-tools:
  - git/git_log
  - git/git_show
  - git/git_status
  - filesystem/list_allowed_directories
  - filesystem/list_directory
  - filesystem/directory_tree
---
# Local repository history

## Steps
1. Find the repository folder (list the allowed directories or show the tree).
2. Read the log; filter by date or author.
3. Show a commit to see what it changed, or check status for unstaged files.

## Watch out for
- The oldest commit is at the end of the log, not the start.

## Answer with
Commit hash, author, date and the change asked about.
