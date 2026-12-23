# FinScope AI

Explore annual reports with a local React and FastAPI dashboard. Upload a PDF, compare consolidated results, inspect unusual years, and follow citations back to the report.

## How it works

- PyMuPDF extracts page text. Financial statement parsing identifies periods, scope, units and rows. Missing values stay unavailable.
- The dashboard compares companies on a compatible basis. Rule checks flag changes in profitability, leverage, revenue and cash flow. Where sufficient history exists, Isolation Forest highlights unusual annual changes with feature contributions.
- Supported numeric questions use local statement data. Narrative questions can use MiniLM embeddings, FAISS, BM25, statement ranking and Gemini. Check citations against the PDF.
- SQLite stores report metadata and saved analysis. PDFs and search indexes stay on disk. Chat history is scoped to the browser tab and report.

## Run locally on Windows

Use Python 3.12 and Node.js with npm. For a new checkout, in PowerShell at the project root run

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend\requirements-finscope.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
cd frontend
npm ci
cd ..
```

For generated answers, enter your own GEMINI_API_KEY in the root .env and set GEMINI_MODEL if needed. The first embedding download requires internet. Generated answers send questions and retrieved excerpts to the configured provider. Use reports you are permitted to process. Keep this single-user API on localhost because it has no sign-in.

Start the API from the root

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

In a second terminal from the root

```powershell
cd frontend
npm run dev
```

Open http://localhost:5173 and choose **Select Annual Report**. Review Data Coverage before interpreting ratios. Upload a second compatible report for Company Comparison. Back up data and vector_store together with the API stopped.

## Evaluation

On 36 fixed questions from three FY2026 reports, TF-IDF found a target page in the first five passages for 18 questions. Adding statement ranking raised that to 31. All 24 local numeric checks matched their expected text. See the [evaluation report](docs/Evaluation.md) for the misses, limitations and commands.

## Limitations

Scans, complex tables, accounting definitions and industry-specific layouts can leave gaps or produce incorrect values. A missing metric can prevent a risk check. Small historical samples make outlier scores tentative. Verify whether profit includes non-controlling interests and whether debt includes leases before comparing companies. This is a research tool.
