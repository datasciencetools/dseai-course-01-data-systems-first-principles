> DSEAI · Course 1 · Lesson 3 — Types and encodings · ai/tickets/WRAPPER.md (verbatim; the trial machine's paths replaced)

# The words every trial agent was given around its ticket (verbatim; `<T>` = this folder, `<run>` = its own run)

Tickets A and B (runs A1–A3, B1–B3):

    You are the engineer on this ticket. Read the ticket at <T>/TICKET-A.md [or TICKET-B.md] and do it as you
    would for a real colleague.

    Working rules:
    - Your working folder is <T>/<run>/ — write everything there and nowhere else. Up to 3 GB of disk is yours there.
    - The store and the loader named in the ticket, and the vendor's CSV folder the loader reads, are read-only:
      never write, move or delete anything in them.
    - Use this Python: python (pandas, pyarrow and duckdb are
      installed). No network, no package installs.
    - This machine is shared: keep any one process under 4 GB of memory.
    - Do not read any other file or folder of this repository (no other tickets, runs, docs or notes): only the
      ticket, the store, the loader, the vendor's CSV folder, and your own folder. No git commands.
    - When done, run your loader once over the whole year so the new store exists in your folder, and leave a
      NOTES.md there: what you changed, why, how to run it, and anything Dana should know or decide.

    Your final message: the files you wrote, the command that builds the store, and your NOTES.md's key points.

**How the limits were held:** by these words only. The agents ran as subagents of a Claude Code session on this
machine with that session's own permissions; no sandbox denied a write outside the run's folder or a network call.
Checked afterwards: the legacy store's files are unchanged (sha256 before and after, `LEGACY-SHA256.txt`); each run's
files are in its own folder. Whether a run made a network call was NOT measured.
