"""Discover one coherent consolidated history in the uploaded PDFs."""
from functools import lru_cache
from itertools import permutations
from statistics import median
import math
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.config import REPORTS_DIR
from app.services.statement_answers import _pages, _rows

router = APIRouter()
MIN_YEARS = 5


class Sources(BaseModel):
    reports: list[str] = Field(min_length=1, max_length=25)


def amount(s):
    s = s.strip().replace('−', '-')
    if not re.fullmatch(r'(?:-?\d[\d,]*(?:\.\d+)?|\(\d[\d,]*(?:\.\d+)?\))', s):
        return None
    value = float(s.strip('()').replace(',', ''))
    if not math.isfinite(value) or abs(value) > 1e20:
        return None
    return -value if s.startswith('(') else value


def table_rows(text):
    """Recognize year columns in an explicitly scoped INR crore summary."""
    lines = [' '.join(s.split()) for s in text.splitlines() if s.strip()]
    lower = ' '.join(lines).lower()
    if 'consolidated' not in lower or 'standalone' in lower:
        return
    for i, line in enumerate(lines):
        if not re.search(r'(?:₹|INR|Rs\.?|H|`|rupees?)\s*(?:in\s+)?crores?\b', line, re.I):
            continue
        end = next((j for j in range(i+1,len(lines))
                    if re.search(r'(?:US\$|USD|EUR|GBP)\s*(?:million|billion)',lines[j],re.I)),len(lines))
        block = lines[i+1:end]
        for start in range(min(10,len(block))):
            years = []
            for s in block[start:]:
                match = re.fullmatch(r'(?:FY\s*)?(20\d{2})(?:[-–/](\d{2}|20\d{2}))?', s, re.I)
                if not match:
                    break
                year = int(match[1])
                if match[2]:
                    if int(match[2]) not in (year+1,(year+1)%100):
                        break
                    year += 1
                years.append(year)
            if not 5 <= len(years) <= 30 or any(b-a != years[1]-years[0] or abs(b-a)!=1
                                                 for a,b in zip(years,years[1:])):
                continue
            body = block[start+len(years):]
            def read(pattern):
                for j,label in enumerate(body):
                    if re.fullmatch(pattern,label,re.I):
                        vals = [amount(t) for t in body[j+1:j+1+len(years)]]
                        if len(vals)==len(years) and None not in vals:
                            return label,vals
                return None,None
            _, rev = read(r'revenues?(?: from operations)?|net sales')
            label, pat = read(r'net profit|profit for the year|profit after tax|net profit#')
            if not rev or not pat or min(rev)<=0:
                continue
            if '#' in label and 'attributable to owners of the company' in lower:
                basis = 'IFRS profit attributable to owners' if 'ifrs consolidated' in lower else 'Profit attributable to owners'
            elif '#' in label or re.search(r'\badjusted\b|exclud\w+ exceptional',lower):
                continue
            else:
                basis = 'Reported consolidated profit'
            yield basis, sorted(zip(years,rev,pat))
            break


def scan(path):
    stat = path.stat()
    return discover(path,stat.st_mtime_ns,stat.st_size)


@lru_cache(maxsize=25)
def discover(path, stamp, size):
    pages = _pages(path,stamp,size)
    from .services.evidence import rows_for
    rev, pat = (rows_for(path,metric,'consolidated') for metric in ('revenue','net_profit'))
    primary = [dict(year=y,revenue=rev[y][0],profit=pat[y][0],pages=sorted({rev[y][1],pat[y][1]}),
                    file=path.name) for y in sorted(rev.keys() & pat.keys()) if rev[y][0]>0]
    def agrees(rows, check_profit=False):
        if len(primary)<2:
            return False
        values = {r['year']:r for r in rows}
        return all(r['year'] in values and math.isclose(values[r['year']]['revenue'], r['revenue'],abs_tol=.01)
                   and (not check_profit or math.isclose(values[r['year']]['profit'], r['profit'],abs_tol=.01))
                   for r in primary[-2:]) and rows[-1]['year']==primary[-1]['year']

    # Re-read the actual uploaded table, never the example CSV.
    intro = ' '.join(p['text'] for p in pages[:10])
    is_tcs = bool(re.search(r'Tata Consultancy Services',intro,re.I))
    if is_tcs and any(re.search(r'Performance Trend\s*[-–—]\s*10 years',p['text'],re.I) for p in pages):
        from build_tcs_history import build_history
        try:
            values=build_history(path)
            rows=[dict(year=v['financial_year'],revenue=v['revenue'],profit=v['adjusted_pat'],
                       ebit=v['adjusted_ebit'],file=path.name,pages=[v['source_pdf_page'],v['ratio_check_pdf_page']])
                  for v in values]
            if agrees(rows):
                return 'Adjusted profit after tax', rows, primary
        except (ValueError,IndexError,ZeroDivisionError):
            pass
    candidates=[]
    for p in pages:
        for basis,series in table_rows(p['text']):
            rows=[dict(year=y,revenue=r,profit=n,pages=[p['page_number']],file=path.name) for y,r,n in series]
            if agrees(rows,basis.startswith('Reported')):
                candidates.append((basis,rows))
    if len(candidates)==1:
        return (*candidates[0], primary)
    summary=multi_year_summary(pages,path,primary,rows_for(path,"profit_attributable_to_shareholders","consolidated"))
    if summary:
        return summary
    return None,[],primary


def score(rows):
    from sklearn.ensemble import IsolationForest
    import numpy as np
    if not MIN_YEARS<=len(rows)<=100 or any(b['year']!=a['year']+1 for a,b in zip(rows,rows[1:])):
        raise ValueError('Use five or more consecutive annual observations.')
    adjusted=all('ebit' in r for r in rows)
    labels=['Revenue growth','Adjusted profit growth','Adjusted EBIT margin change'] if adjusted else [
        'Revenue growth','Net profit margin','Margin change']
    x=[]
    for a,b in zip(rows,rows[1:]):
        growth=100*(b['revenue']/a['revenue']-1)
        if adjusted:
            other=100*(b['profit']/a['profit']-1)
            change=100*(b['ebit']/b['revenue']-a['ebit']/a['revenue'])
        else:
            other=100*b['profit']/b['revenue']
            change=other-100*a['profit']/a['revenue']
        x.append([round(v,4) for v in (growth,other,change)])
    if not np.isfinite(x).all() or np.max(np.abs(x))>1e12:
        raise ValueError('Check the units and historical amounts.')
    model=IsolationForest(n_estimators=300,random_state=42,n_jobs=1).fit(x)
    # Exact empirical Shapley values over three features, using all transitions as references.
    samples=[[target[j] if mask & (1<<j) else ref[j] for j in range(3)]
             for target in x for mask in range(8) for ref in x]
    v=(-model.score_samples(samples)).reshape(len(x),8,len(x)).mean(axis=2)
    result=[]
    for row,features,vals in zip(rows[1:],x,v):
        impact=[0.0]*3
        for order in permutations(range(3)):
            mask=0
            for j in order:
                update=mask | (1<<j)
                impact[j]+=float(vals[update]-vals[mask])/6
                mask=update
        if not math.isclose(vals[0]+sum(impact),vals[7],abs_tol=1e-10):
            raise ArithmeticError('Could not reconcile the feature contributions.')
        result.append(dict(year=row['year'],score=float(vals[7]),review=bool(vals[7]>-model.offset_),
                           features=features,contributions=impact))
    return dict(labels=labels,threshold=float(-model.offset_),mean=float(v[0,0]),results=result,
                medians=[median(col) for col in zip(*x)], reviews=sum(r['review'] for r in result))


def combine(reports):
    basis,rows,primary=reports[0]
    if rows:
        return basis,rows,''
    basis='Reported consolidated profit'
    if not primary:
        return basis,[],('No compatible revenue and profit pair was identified in the active PDF. '
                         'Try a searchable consolidated report in INR crore or use the optional CSV.')
    years={}
    for _,_,observations in reports:
        for r in observations:
            y=r['year']
            if y in years and any(years[y][k]!=r[k] for k in ('profit','revenue')):
                return basis,primary,f'Conflicting values for FY{y}. Check company labels and restatements before combining reports.'
            years[y]=r
    y=primary[-1]['year']
    series=[]
    while y in years:
        series.append(years[y])
        y-=1
    rows=series[::-1]
    if len(rows)<MIN_YEARS:
        needed=MIN_YEARS-len(rows)
        span=f'FY{y}' if needed==1 else f'FY{y-needed+1}–{y}'
        return basis,rows,f'Found {len(rows)} consecutive years ending in FY{rows[-1]["year"]}. Add {span} for the same company and unit to reach five years.'
    return basis,rows,''


@router.post('/api/anomalies/automatic')
def automatic(request: Sources):
    reports=[]
    for name in dict.fromkeys(request.reports):
        if not re.fullmatch(r'[0-9a-f]{32}\.pdf',name) or not (REPORTS_DIR/name).is_file():
            raise HTTPException(404,'One of the selected uploads is unavailable. Upload it again.')
        reports.append(scan(REPORTS_DIR/name))
        if reports[0][1]:
            break
    basis,rows,reason=combine(reports)
    result=dict(basis=basis,rows=rows,unit='INR crore',reason=reason)
    if not reason:
        try:
            result['model']=score(rows)
        except (ValueError,ArithmeticError) as exc:
            result['reason']=str(exc)
    return result


def multi_year_summary(pages,path,primary,owners):
    """Resolve side-by-side or rotated history blocks by their latest two statement pairs."""
    if len(primary)<2:
        return
    matches=[]
    for page in pages:
        text=page['text']
        if not re.search(r'consolidated',text,re.I) or not re.search(r'(?:₹|INR|Rs\.?|\x60)\s*(?:in\s*)?crores?',text,re.I):
            continue
        lines=[' '.join(s.split()) for s in text.splitlines() if s.strip()]
        for i,label in enumerate(lines):
            if not re.fullmatch(r'(?:results for the )?financial years?|fiscal years?|year ended|year',label,re.I):
                continue
            years=[]
            for s in lines[i+1:i+31]:
                y=re.fullmatch(r'(?:FY\s*)?(20\d\d)(?:\s*[-–/]\s*(\d\d(?:\d\d)?))?[~*$#^@]*',s,re.I)
                if not y:
                    break
                yr=int(y[1])
                if y[2]:
                    if int(y[2])%100!=(yr+1)%100:
                        break
                    yr+=1
                years.append(yr)
            if len(years)<5 or sorted(years)!=list(range(min(years),max(years)+1)):
                continue
            n=len(years)
            rev=profits=None
            for j in range(i+n+1,min(len(lines),i+40*n)):
                k=lines[j].lower()
                if re.fullmatch(r'(?:results for the )?financial years?|balance sheet',k):
                    break
                if re.fullmatch(r'(?:total )?revenues?(?: from operations)?|net sales',k):
                    rev=[amount(s) for s in lines[j+1:j+1+n]]
                if re.fullmatch(r'(?:net )?profit (?:after tax(?: and minority interests?)?|for the year|attributable to owners.*)|net profit',k):
                    profits=[amount(s) for s in lines[j+1:j+1+n]]
                    owner='minority' in k or 'owners' in k
                    break
            if not rev or not profits or len(rev)!=n or len(profits)!=n or None in rev+profits or min(rev)<=0:
                continue
            series={y:(r,t) for y,r,t in zip(years,rev,profits)}
            if max(series)!=primary[-1]['year']:
                continue
            def aligned(row):
                y=row['year']
                target=owners.get(y,(None,))[0] if owner else row['profit']
                return (y in series and target is not None and abs(series[y][0]-row['revenue'])<=.051
                        and abs(series[y][1]-target)<=.051)
            if not all(aligned(row) for row in primary[-2:]):
                continue
            rows=[dict(year=y,revenue=r,profit=t,file=path.name,pages=[page['page_number']])
                  for y,(r,t) in sorted(series.items())]
            matches.append(('Rounded profit attributable to owners' if owner else 'Reported consolidated profit',rows,primary))
    return matches[0] if len(matches)==1 else None
