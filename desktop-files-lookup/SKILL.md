---
name: desktop-files-lookup
description: Find and read files on the user's desktop through Desktop Commander, and compute from them. Use when the user points at files on their desktop or a local project folder handled by Desktop Commander.
allowed-tools:
  - desktop-commander/get_config
  - desktop-commander/list_directory
  - desktop-commander/read_file
  - desktop-commander/search_files
---
# Desktop files lookup

## Steps
1. Get the configuration to learn the allowed directories.
2. List the folder or search files by name, then read the file needed.
3. For calculations over rows, pass the data to a code run.

## Watch out for
- Large files may be read in pages; check you have the whole file.

## Answer with
The answer and the file path used.
