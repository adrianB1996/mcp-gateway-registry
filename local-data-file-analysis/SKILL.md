---
name: local-data-file-analysis
description: Analyse a CSV or text file on the user's computer (movies, sales, crimes, appointments, transactions) and compute statistics from it. Use when the user mentions "my file", "my local data" or a folder on their machine.
allowed-tools:
  - filesystem/list_allowed_directories
  - filesystem/list_directory
  - filesystem/read_file
  - filesystem/read_text_file
  - mcp-code-executor/execute_code
---
# Local data file analysis

## Steps
1. List the allowed directories, then list the data folder to find the file.
2. Read the file.
3. Load it in a code run to filter, group and compute (averages, standard deviation, percentages, maxima). Round as asked.

## Watch out for
- Only allowed directories can be read; start there instead of guessing paths.
- Do the arithmetic in code, not by reading numbers off the text.

## Answer with
The result and the rows or columns it was computed from.
