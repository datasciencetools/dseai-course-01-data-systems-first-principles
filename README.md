# Data Systems: First Principles — Course 1 of DSEAI (Data Science & Engineering with AI)

**Data science and data engineering as they are done WITH AI:** the agent scaffolds, you are the architect and the
quality gatekeeper. Every lesson opens on a real failure, directs an AI agent at a real ticket, audits what it really
produced (never staged), hardens the system, and ends on a lab with planted defects. Every number in a video comes
from a notebook in this repository that you can run yourself.

- **Videos:** the YouTube channel [Data Science & Engineering with AI](https://www.youtube.com/@datascience.engineering) (@datascience.engineering)
- **Site:** [dseai.com](https://dseai.com)
- **Start here:** [START-HERE.md](START-HERE.md) — download the files (`.ipynb` and `.py`) and run them on the platform of your choice

## How a lesson is laid out

```
C01-data-systems-first-principles/          a course
  README.md                                 the course map
  M1-where-the-bytes-are/                   a module (its README lists its lessons)
    L01-the-query-that-reads-everything/    a lesson
      README.md                             the lesson page: video, chapters, outcomes, key numbers, glossary, questions
      dseai-C01-L01-the-query-that-reads-everything.ipynb   the notebook behind every number in the video
      lib/                                  the notebook's own Python modules (lesson_tools.py and the rest)
      lab/                                  the lab: its ticket (README), the starting notebook, its tests
      solutions/                            the worked solution (open it after you have tried)
      ai/                                   the exact tickets given to AI agents, what they really wrote, the audit checklist
      CHEATSHEET.md                         one page to keep
data/get_data.py                            downloads the NYC TLC files from the city's own site (checked by SHA-256)
```

Every notebook names itself (file name, first cell, metadata), so a copy found on its own says which course and lesson
it belongs to. Each published lesson has a git tag (`c01-l01-v1`); a video's description links to the lesson AT its
tag, so the link always shows what the video showed.

## The course: Data Systems — First Principles

Every query has a cost you can predict before you run it: the bytes it must read, the rows it must move, the memory it
must hold. In 16 lessons you learn where that cost comes from (how the data is laid out and how the engine plans), so
a slow or expensive query becomes something you diagnose, not something you wait for. In every lesson, AI agents do the
work first, and we audit it: what they got right, what they assumed, and what they missed.

| Module | Lessons |
| --- | --- |
| 1 · Where the bytes are | 1 to 4 |
| 2 · Partitions and files | 5 to 8 |
| 3 · What the planner does with your SQL | 9 to 12 |
| 4 · From bytes to money | 13 to 16 |

**Published here: module 1 (lessons 1 to 4).** Each lesson's notebook, lab and solution appear here when its video is
public on the channel. The full list, lesson by lesson: [the course map](C01-data-systems-first-principles/).

## The data

Real data, never a toy: the NYC Taxi and Limousine Commission's trip records ([data/DATA.md](data/DATA.md)). Nothing
large is committed here: `data/get_data.py` downloads the files from the city's own site and checks each one.

## Licence

Code: MIT ([LICENSE](LICENSE)). Text and teaching material: CC BY 4.0 ([LICENSE-TEXT.md](LICENSE-TEXT.md)). The taxi data is the city's, downloaded from its site, never stored here.

## Checks

Every notebook is run on the sample data, and every lab's tests are proven to PASS on its solution and FAIL on its
starting state, on every push and every week ([.github/workflows/notebooks.yml](.github/workflows/notebooks.yml);
locally: `python tools/check_repo.py`).
