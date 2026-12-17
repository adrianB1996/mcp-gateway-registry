---
name: local-data-with-shell
description: Look into local data files through the sandboxed command-line server when it is the only file access available. Use when the user's files are reachable only through the shell tool.
allowed-tools:
  - cli-mcp-server/show_security_rules
  - cli-mcp-server/run_command
  - calculator/calculate
---
# Local data through the sandboxed shell

## Steps
1. Show the security rules first to learn which commands and paths are allowed.
2. Use allowed commands (`ls`, `cat`, `head`, `grep`) to find and read the file.
3. Do the arithmetic with the calculator, not by hand.

## Watch out for
- Pipes and redirects are usually blocked; run one command at a time.

## Answer with
The answer and the command output it rests on.
