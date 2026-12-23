"""Per-company historical screening and page-level retrieval evaluation."""
from statistics import median
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, FiniteFloat
from typing import Literal
from app.services.statement_answers import _pages
from app.services.evidence import structured as direct_answer
from app.services.rag_service import create_chunks, hybrid_search
from app.config import REPORTS_DIR

router = APIRouter()


class Annual(BaseModel):
    year: int = Field(ge=1900, le=2200)
    revenue: FiniteFloat = Field(ge=1e-12, le=1e20)
    profit: FiniteFloat = Field(ge=-1e20, le=1e20)


class History(BaseModel):
    company: str = Field(min_length=1, max_length=160)
    unit: str = Field(min_length=1, max_length=60)
    rows: list[Annual] = Field(min_length=5, max_length=100)


@router.post('/api/anomalies/history')
def history(data: History):
    from sklearn.ensemble import IsolationForest
    import numpy as np
    rows = sorted(data.rows, key=lambda r: r.year)
    if any(b.year != a.year + 1 for a,b in zip(rows,rows[1:])):
        raise HTTPException(422, "Use consecutive years with no duplicates.")
    x = []
    for a,b in zip(rows, rows[1:]):
        margin = 100*b.profit/b.revenue
        x.append([100*(b.revenue/a.revenue-1), margin, margin-100*a.profit/a.revenue])
    if not np.isfinite(x).all() or np.max(np.abs(x)) > 1e12:
        raise HTTPException(422, "Check revenue values and reporting units.")
    forest = IsolationForest(n_estimators=300, random_state=42, n_jobs=1).fit(x)
    scores = -forest.score_samples(x)
    mid = [median(c) for c in zip(*x)]
    results = [dict(year=row.year, score=round(float(score),6), review=bool(score > -forest.offset_),
                    features=values) for row,score,values in zip(rows[1:], scores,x)]
    return dict(company=data.company, unit=data.unit, threshold=float(-forest.offset_),
                medians=mid, results=results, reviews=sum(r["review"] for r in results))


class Case(BaseModel):
    question: str = Field(min_length=1,max_length=1000)
    pages: list[int] = Field(min_length=1,max_length=50)
    expected: str = Field(default='',max_length=200)


class Evaluation(BaseModel):
    cases: list[Case] = Field(min_length=1,max_length=30)
    mode: Literal['lexical','reranked','hybrid'] = 'lexical'
    k: int = Field(default=5, ge=1, le=10)


def measure(found, expected):
    expected=set(expected)
    hits=expected.intersection(found)
    rank=next((i for i,p in enumerate(found,1) if p in expected),None)
    return dict(hit=int(bool(hits)), recall=len(hits)/len(expected),
                reciprocal_rank=1/rank if rank else 0, found=found, rank=rank)


def normalized(text):
    return re.sub(r'(?<=\d),(?=\d)', '', text.casefold()).strip()


@router.post('/api/reports/{name}/evaluate')
def evaluate(name: str, data: Evaluation):
    path=REPORTS_DIR/name
    if path.name!=name or not name.endswith('.pdf') or not path.is_file():
        raise HTTPException(404,'Upload the report first.')
    stat=path.stat()
    pages=_pages(path,stat.st_mtime_ns,stat.st_size)
    available={p['page_number'] for p in pages}
    if any(not c.question.strip() or not set(c.pages)<=available for c in data.cases):
        raise HTTPException(422,'Each question needs a nonempty PDF text page in this report.')
    if data.mode!='hybrid':
        from sklearn.feature_extraction.text import TfidfVectorizer
        chunks=create_chunks(pages)
        vectorizer=TfidfVectorizer(stop_words='english',sublinear_tf=True)
        matrix=vectorizer.fit_transform(c['text'] for c in chunks)
    results=[]
    for case in data.cases:
        if data.mode!='hybrid':
            similarities=(matrix @ vectorizer.transform([case.question]).T).toarray().ravel()
            order = [int(i) for i in (-similarities).argsort(kind='stable')[:data.k] if similarities[i]>0]
            if data.mode == 'reranked':
                from app.services.rag_service import (_promote_statement_evidence,
                    _rank_statement_rows, _focus_reported_profit)
                scores = {i:1/(61+rank) for rank,i in enumerate(order)}
                for boost in (_promote_statement_evidence,_rank_statement_rows,_focus_reported_profit):
                    boost(case.question,chunks,scores)
                order = sorted(scores,key=scores.get,reverse=True)[:data.k]
            found=[chunks[i]['page_number'] for i in order]
        else:
            try:
                found=[r['page_number'] for r in hybrid_search(name,case.question,data.k)]
            except FileNotFoundError as exc:
                raise HTTPException(404,'Report index not found. Index the report before searching.') from exc
        row=measure(found,case.pages)
        # Independently check the local statement path. No generative API calls.
        direct=direct_answer(path,case.question) if case.expected.strip() else None
        match=None
        if case.expected.strip():
            match=bool(direct and re.search(r'(?<![\w.])'+re.escape(normalized(case.expected))+r'(?!\w|\.\d)',normalized(direct['answer'])))
        results.append(dict(question=case.question,expected_pages=case.pages,
                            local_match=match,**row))
    return dict(mode=data.mode,k=data.k,count=len(results),results=results,
                **{key:sum(r[key] for r in results)/len(results)
                   for key in ('hit','recall','reciprocal_rank')})
