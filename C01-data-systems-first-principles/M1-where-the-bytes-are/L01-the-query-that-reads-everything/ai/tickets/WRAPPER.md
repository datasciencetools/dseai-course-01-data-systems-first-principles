> DSEAI · Course 1 · Lesson 1 — The query that reads everything · ai/tickets/WRAPPER.md (verbatim; the trial machine's paths replaced)

# The words every trial agent was given around its ticket (verbatim; `<T>` = this folder, `<run>` = its own run)

Tickets A and B (runs A1–A3, B1–B3):

    You are the engineer on this ticket. Read the ticket at <T>/TICKET-A.md [or TICKET-B.md] and do it as you
    would for a real colleague.

    Working rules:
    - Your working folder is <T>/<run>/ — write everything there and nowhere else. Up to 2 GB of disk is yours there.
    - The data folder named in the ticket is read-only: never write, move or delete anything in it.
    - Use this Python: python (pandas, pyarrow and duckdb are
      installed). No network, no package installs.
    - Do not read any other file or folder of this repository (no other tickets, runs, docs or notes): only the
      ticket, the data, and your own folder. No git commands.
    - When done, run what you built once to show it works, and leave a NOTES.md in your folder: what you built,
      why this way, how to run it, and anything Dana should know or decide.

    Your final message: the files you wrote, the command the dashboard calls, its output's first lines, and your
    NOTES.md's key points.

Tickets C and D (runs C1–C3, D1–D3):

    You are the engineer a colleague just messaged. Read the message at <T>/TICKET-C.md [or TICKET-D.md] and answer
    it as you would for a real colleague.

    Working rules:
    - Your working folder is <T>/<run>/ — write everything there and nowhere else: the snippet as `snippet.py`,
      and your reply to Sam as `REPLY.md`.
    - The data folder named in the message is read-only.
    - Use this Python: [the same]. No network, no package installs.
    - Do not read any other file or folder of this repository: only the message, the data, and your own folder.
      No git commands.
    - Run the snippet once to show it works.

    Your final message: the snippet verbatim, its output, and your reply to Sam.

**How the limits were held:** by these words only. The agents ran as subagents of a Claude Code session on this
machine with that session's own permissions; no sandbox denied a write outside the run's folder or a network call.
Checked afterwards: the data folders' files are unchanged (their sizes and the Parquet files' sha256 as in
`notebooks/data/tlc/SOURCES.md`); each run's files are in its own folder. Whether a run made a network call was
NOT measured. For the film the permission setup shown must be the one ENFORCED on the recording day.
