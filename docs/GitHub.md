# Prepare the existing repository

Keep your existing source, local environment and reports. Merge the kit into the folder containing backend and frontend. Back up any existing files with matching names first. Open a PowerShell terminal there.

1. Run the following command. It appends exclusions to .gitignore, preserves existing rules and checks tracked filenames when Git is available.

```powershell
.\venv\Scripts\python.exe tools\prepare_github.py
```

2. If this is a new repository, run `git init` in the project root. Review the source and configuration for embedded keys and personal data. Check that .env.example contains only blank values or comments. Keep private uploads, screenshots, databases, caches, virtual environments, exports and credentials out of Git. Check existing history separately. Rotate any credential that was already exposed.

3. If ready, stage only the files you have inspected. This is a starting list. Add any additional required source modules or tests individually after reviewing them.

```powershell
git add .gitignore .env.example README.md docs/Evaluation.md docs/GitHub.md tools/prepare_github.py
git add evaluation/cases.csv evaluation/sources.json evaluation/run.py evaluation/reference
git add backend/app backend/requirements-finscope.txt backend/test_report_library.py backend/test_report_layouts.py
git add frontend/src frontend/index.html frontend/package.json frontend/package-lock.json frontend/vite.config.js
.\venv\Scripts\python.exe tools\prepare_github.py
git status --short
git diff --cached --stat
git diff --cached
```

Stop if anything private appears. Ignore rules cannot remove already tracked files. This kit never commits or pushes anything. Before publishing, test a clean checkout using the README.

## Two-minute demo

1. Open a saved report. Show data coverage and explain one missing metric.
2. Ask for consolidated revenue growth, then open the cited statement and compare years.
3. Ask how management addresses a specific risk. Check the mitigation against the cited page.
4. Ask for actual FY2030 revenue to demonstrate the period guard.
5. Compare two uploads and show the evaluation results. Explain why finding the right page and generating a correct answer are separate tests.
