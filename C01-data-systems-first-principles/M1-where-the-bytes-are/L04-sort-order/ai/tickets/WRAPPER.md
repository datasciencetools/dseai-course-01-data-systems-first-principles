> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · ai/tickets/WRAPPER.md (verbatim; the trial machine's paths replaced)

# The words every trial agent was given around its ticket (verbatim; `<T>` = this folder, `<run>` = its own run)

    You are the engineer a colleague just messaged. Read the message at <T>/TICKET-A.md [or TICKET-B.md] and answer
    it as you would for a real colleague.

    Working rules:
    - Your working folder is <T>/<run>/ — write everything there and nowhere else: the new table under `table/`, the
      code that wrote it as `rewrite.py`, the two queries as `queries.py`, your reply to Sam as `REPLY.md`, and
      anything else your answer needs. Up to 4 GB of disk is yours there.
    - The table named in the message is read-only: never write, move or delete anything in its folder.
    - Use this Python: python (pandas, pyarrow and duckdb are
      installed). No network, no package installs.
    - This machine is shared: keep any one process under 6 GB of memory (DuckDB: SET memory_limit='5GB').
    - Do not read any other file or folder of this repository (no other tickets, runs, docs or notes): only the
      message, the table, and your own folder. No git commands.
    - Run your code once to show it works.

    Your final message: what you built, the two queries verbatim, their output, and your reply to Sam.

How the limits were held: by these words only (subagents of a Claude Code session, general-purpose, the session's
model, Claude Opus 5.5; no sandbox). As lessons 1 and 2's wrapper, with the files' names changed for a rewrite and
the memory line given DuckDB's own setting. Checked afterwards: the table unchanged (`table.sha256`).
