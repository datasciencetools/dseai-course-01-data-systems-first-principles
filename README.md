# DSEAI — Data Science, Engineering and AI

**Data science and data engineering as they are done WITH AI:** the agent scaffolds, you are the architect and the
quality gatekeeper. Every lesson opens on a real failure, directs an AI agent at a real ticket, audits what it really
produced (never staged), hardens the system, and ends on a lab with planted defects. Every number in a video comes
from a notebook in this repository that you can run yourself.

- **Videos:** the YouTube channel [@datascience.engineering](https://www.youtube.com/@datascience.engineering)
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

## The program

A shared core of four courses, three tracks of four, and a capstone. Filmed in order: the core first.

| # | Course | Status |
| --- | --- | --- |
| **Core** | | |
| 1 | [Data Systems First Principles](C01-data-systems-first-principles/) | **in production** — lessons 1 and 2 published here |
| 2 | Data Modeling and Analytics Engineering | planned |
| 3 | Statistical Thinking and Experimentation | planned |
| 4 | Engineering with AI Agents | planned |
| **Track A — Data Engineering** | | |
| 5 | Ingestion and Orchestration | planned |
| 6 | Streaming and Real-Time Systems | planned |
| 7 | Data Quality, Observability and Reliability | planned |
| 8 | Lakehouse Performance and Cost | planned |
| **Track B — Data Science and ML** | | |
| 9 | Feature Engineering and Leakage | planned |
| 10 | Model Evaluation and Validation | planned |
| 11 | ML Systems in Production | planned |
| 12 | Causal Inference and Decision Science | planned |
| **Track C — Production AI** | | |
| 13 | Unstructured to Structured Extraction | planned |
| 14 | Retrieval: Embeddings, Vector and Hybrid Search | planned |
| 15 | RAG Systems and LLM Evaluation | planned |
| 16 | Agentic Data Workflows | planned |
| **Capstone** | | |
| 17 | Production System Capstone | planned |

## The data

Real data, never a toy: the NYC Taxi and Limousine Commission's trip records ([data/DATA.md](data/DATA.md)). Nothing
large is committed here: `data/get_data.py` downloads the files from the city's own site and checks each one.

## Licence

Code: MIT ([LICENSE](LICENSE)). Text and teaching material: CC BY 4.0 ([LICENSE-TEXT.md](LICENSE-TEXT.md)). The taxi data is the city's, downloaded from its site, never stored here.

## Checks

Every notebook is run on the sample data, and every lab's tests are proven to PASS on its solution and FAIL on its
starting state, on every push and every week ([.github/workflows/notebooks.yml](.github/workflows/notebooks.yml);
locally: `python tools/check_repo.py`).
