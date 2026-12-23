"""Append local file exclusions and flag sensitive filenames already in Git."""
from pathlib import Path
import fnmatch
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
if not (root/'backend/app/main.py').is_file() or not (root/'frontend/package.json').is_file():
    raise SystemExit('Copy the kit contents into the existing FinScope root first.')
rules = """
# FinScope local files
.env
.env.*
*.env
!.env.example
venv/
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
node_modules/
dist/
.vite/
data/
vector_store/
*.faiss
*.pdf
*.sqlite*
*.db
*.db-*
*.key
*.pem
*.log
*.zip
evaluation/runs/
exports/
# End FinScope local files
"""
target = root/'.gitignore'
old = target.read_bytes() if target.exists() else b''
if b'\0' in old:
    raise SystemExit('Save .gitignore as UTF-8 first.')
if rules.strip() not in old.decode('utf-8-sig').replace('\r\n','\n'):
    with target.open('ab') as f:
        f.write(rules.encode())
print('FinScope exclusions are present. Existing rules were preserved.')
if shutil.which('git') and (root/'.git').exists():
    names = subprocess.check_output(['git','ls-files','-z'], cwd=root).decode(errors='replace').split('\0')
    patterns = [s for s in rules.splitlines() if s and not s.startswith(('#','!'))]
    def risky(name):
        parts = name.lower().split('/')
        return any(('/'+p in '/'+name.lower()+'/' if '/' in p else
                    any(fnmatch.fnmatchcase(v,p) and v!='.env.example' for v in parts))
                   for p in patterns)
    flagged = [n for n in names if n and risky(n)]
    if flagged:
        print('Stop and review these tracked or staged paths before publishing:')
        print(*flagged,sep='\n')
        raise SystemExit(1)
else:
    print('No Git repository detected here or Git unavailable. Rerun after git init.')
print('Review file contents manually. This script checks names only and never publishes.')
