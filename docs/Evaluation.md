# FinScope evaluation

The [36 fixed questions](../evaluation/cases.csv) use three FY2026 report editions identified by [SHA-256](../evaluation/sources.json). Each report contributes eight financial and four narrative questions. These reports were used during development. Some financial prompts overlap the dashboard checks. Treat this as a regression benchmark. Performance on unseen companies remains unmeasured.

| Search method | First hit at rank 1 | Hit@5 | Mean page recall@5 | MRR@5 |
|---|---:|---:|---:|---:|
| TF-IDF | 4/36 | 18/36 (50.0%) | 47.2% | 0.263 |
| TF-IDF with statement ranking | 21/36 | 31/36 (86.1%) | 83.3% | 0.689 |

| Questions | TF-IDF hits | With ranking |
|---|---:|---:|
| TCS | 5/12 | 11/12 |
| Infosys | 7/12 | 10/12 |
| Asian Paints | 6/12 | 10/12 |
| Financial across all reports | 7/24 | 21/24 |
| Narrative across all reports | 11/12 | 10/12 |

A hit requires at least one labeled PDF page among the first five passages. Several passages can share a page. Recall averages the fraction of distinct required pages found per question. MRR averages the reciprocal of the earliest matching rank, counting misses as zero. Three questions require two pages. An alternative page may also contain valid evidence. For example, Asian Paints PDF page 260 gives the revenue total explicitly while page 233 lists components.

The local statement route matched expected numeric text in 24/24 answers after digit-grouping normalization. This check runs separately from retrieval and counts each question once across modes. It can pass even when retrieval misses. The local route also declined FY2030 actual revenue for all three companies. The reference run did not test Gemini generation, citation entailment or live hybrid retrieval.

## Where ranking missed

| Company | Question topic | Target PDF page |
|---|---|---:|
| TCS | Reported and adjusted income | 35 |
| Infosys | Shareholders’ equity | 286 |
| Infosys | Labour Codes and operating margin | 81 |
| Asian Paints | Prior-year current assets | 232 |
| Asian Paints | Revenue growth | 260 |

Ranking helped financial lookups and lost one narrative hit overall. A useful next experiment is to limit statement promotion for explanatory questions and test on previously unseen reports with independently labeled pages.

[Per-question results](../evaluation/reference/results.csv) · [Summary](../evaluation/reference/summary.json)

## Reproduce from the root

Place the three matching PDFs together in data/reports or supply another directory via --reports. Uploaded random filenames work. The runner uses file hashes to check edition and page numbering. Outputs go into evaluation/runs by default.

```powershell
.\venv\Scripts\python.exe evaluation\run.py
```

Optional hybrid comparison builds temporary indexes and may download MiniLM. It can take several minutes.

```powershell
.\venv\Scripts\python.exe evaluation\run.py --hybrid --out evaluation\runs\hybrid
```

To test the backend modules from the repository root

```powershell
cd backend
..\venv\Scripts\python.exe -m unittest test_report_library test_report_layouts
```
