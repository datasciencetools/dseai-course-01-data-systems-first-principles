> DSEAI · Course 1 · Lesson 2 — Inside the file · ai/tickets/WRAPPER.md (verbatim; the trial machine's paths replaced)

# The words every trial agent was given around its ticket (verbatim; `<T>` = this folder, `<run>` = its own run)

    You are the engineer a colleague just messaged. Read the message at <T>/TICKET-A.md [or TICKET-B.md] and answer
    it as you would for a real colleague.

    Working rules:
    - Your working folder is <T>/<run>/ — write everything there and nowhere else: the snippet as `snippet.py`, your
      reply to Sam as `REPLY.md`, and anything else your answer needs. Up to 2 GB of disk is yours there.
    - The data folder named in the message is read-only: never write, move or delete anything in it.
    - Use this Python: python (pandas, pyarrow and duckdb are
      installed). No network, no package installs.
    - This machine is shared: keep any one process under 6 GB of memory.
    - Do not read any other file or folder of this repository (no other tickets, runs, docs or notes): only the
      message, the data, and your own folder. No git commands.
    - Run the snippet once to show it works.

    Your final message: the snippet verbatim, its output, and your reply to Sam.

How the limits were held: by these words only (subagents of a Claude Code session, general-purpose, the session's
model, Claude Opus 5.5; no sandbox). The memory line is new against lesson 1's wrapper: two lesson films were being
made on the machine at once. Checked afterwards: the data files unchanged (sha256 as in SOURCES.md).
