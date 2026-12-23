"""Run the current FinScope backend against fixed PDF-page labels."""
import argparse
import csv
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'backend'))
from app import research
from app.services import rag_service


def summarize(rows):
    values = [r['local_match'] for r in rows if r['local_match'] is not None]
    return dict(questions=len(rows), first=sum(r['rank']==1 for r in rows),
                hits=sum(r['hit'] for r in rows),
                hit5=mean(r['hit'] for r in rows),
                recall5=mean(r['recall'] for r in rows),
                mrr5=mean(r['reciprocal_rank'] for r in rows),
                local_matches=sum(values), local_checks=len(values))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reports', type=Path, default=ROOT/'data'/'reports')
    parser.add_argument('--out', type=Path, default=HERE/'runs')
    parser.add_argument('--hybrid', action='store_true', help='Also build temporary FAISS indexes. May download embedding model.')
    args = parser.parse_args()
    sources = json.loads((HERE/'sources.json').read_text())
    with (HERE/'cases.csv').open(encoding='utf-8-sig', newline='') as f:
        cases = list(csv.DictReader(f))
    paths = {}
    for path in args.reports.glob('*.pdf'):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for company, source in sources.items():
            if digest == source['sha256']:
                paths[company] = path.resolve()
    missing = [s['filename'] for name,s in sources.items() if name not in paths]
    if missing:
        raise SystemExit('Missing exact PDF editions in --reports folder: '+', '.join(missing))
    modes = ['lexical','reranked'] + (['hybrid'] if args.hybrid else [])
    results = []
    refusals = {}
    with tempfile.TemporaryDirectory() as tmp:
        rag_service.VECTOR_STORE_DIR = Path(tmp)
        for company in sources:
            path = paths[company]
            research.REPORTS_DIR = path.parent
            selected = [r for r in cases if r['company']==company]
            if args.hybrid:
                stat = path.stat()
                rag_service.build_report_index(path.name, research._pages(path,stat.st_mtime_ns,stat.st_size))
            for mode in modes:
                payload = [dict(question=r['question'], pages=list(map(int,r['pages'].split(','))),
                                expected=r['expected']) for r in selected]
                out = research.evaluate(path.name, research.Evaluation(cases=payload, mode=mode, k=5))
                for label,row in zip(selected,out['results'],strict=True):
                    results.append(dict(**label, mode=mode, **{k:v for k,v in row.items() if k!='question'}))
            refusal = research.direct_answer(path,'What was the actual consolidated revenue in FY2030?') or {}
            refusals[company] = refusal.get('answer_method')=='outside_statement_period' and '₹' not in refusal.get('answer','')
    summary = {'outside_period':refusals}
    for mode in modes:
        group = [r for r in results if r['mode']==mode]
        summary[mode] = {'all':summarize(group)}
        for key in [*sources,'financial','narrative']:
            summary[mode][key] = summarize([r for r in group if key in (r['company'],r['category'])])
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    with (args.out/'results.csv').open('w',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(summary,indent=2))


if __name__ == '__main__':
    main()
