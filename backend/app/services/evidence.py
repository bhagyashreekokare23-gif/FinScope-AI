"""A shared per-file statement index and document retrieval fallback."""
from collections import Counter
from functools import lru_cache
from threading import Lock
import os
import re
import logging
from .pdf_service import extract_pdf_text
from .financial_extraction import extract_financial_metrics

log=logging.getLogger(__name__)
_locks=[Lock() for _ in range(31)]

@lru_cache(maxsize=5)
def _report(path,stamp,size):
    pdf=extract_pdf_text(path)
    return pdf,extract_financial_metrics(pdf['pages'],str(path))

def report(path):
    stat=path.stat()
    with _locks[hash(path)%len(_locks)]:
        return _report(path,stat.st_mtime_ns,stat.st_size)

def facts(path):
    return report(path)[1]['extracted_metrics']

def rows_for(path,metric,scope):
    rows={}
    for item in facts(path):
        if item['metric']!=metric or item['statement_scope']!=scope:
            continue
        if item['currency']!='INR' or item['reporting_unit']!='crore':
            continue
        y=item['financial_year']
        if y in rows and rows[y][0]!=item['value']:
            return {}
        rows[y]=item['value'],item['page_number']
    return rows

METRICS={
 'operating_cash_flow_ratio':r'operating cash flow ratio',
 'operating_profit_margin':r'operating (?:profit )?margin',
 'net_profit_margin':r'net (?:profit )?margin',
 'debt_to_equity_ratio':r'debt (?:to )?equity(?: ratio)?',
 'current_ratio':r'current ratio',
 'current_assets':r'current assets',
 'current_liabilities':r'current liabilities',
 'total_assets':r'total assets',
 'total_equity':r'total equity',
 'shareholders_equity':r"(?:shareholders?|owners?) equity",
 'total_debt':r'total (?:debt|borrowings)',
 'operating_profit':r'operating (?:profit|income)',
 'net_profit':r'net (?:income|profit)|profit (?:after tax|for the year)|pat',
 'operating_cash_flow':r'operating cash flows?|ocf|(?:net )?cash (?:flows? )?(?:generated |provided )?(?:from|by) operating activities',
 'revenue':r'revenues?|net sales|turnover'
}
RATIOS={'current_ratio':('current_assets','current_liabilities',1),
        'debt_to_equity_ratio':('total_debt','shareholders_equity',1),
        'operating_cash_flow_ratio':('operating_cash_flow','current_liabilities',1),
        'net_profit_margin':('net_profit','revenue',100),
        'operating_profit_margin':('operating_profit','revenue',100)}

def lookup(question):
    q=' '.join(question.casefold().replace('’',"'").replace("'s",'').replace("s'",'s').split())
    q=re.sub(r'\b(?:fy\s*)?(20\d\d)\s*[-/–]\s*(\d{2,4})\b',
             lambda m:str(int(m[1])+1) if (int(m[1])+1)%100==int(m[2])%100 else m[0],q)
    q=re.sub(r"\bfy\s*'?(\d\d)\b",r'20\1',q).replace('-',' ')
    q=re.sub(r'\band (?=(?:how did (?:it|this) (?:change|grow)|how much did it (?:change|grow)|(?:fy\s*)?20\d\d\b))',' ',q)
    if re.search(r'\b(?:explain|why|drivers?|factors?|how come|share of|forecast\w*|project\w*|outlook|expected|estimate\w*|budget|quarter\w*|q[1-4]|before|adjusted|excluding|include\w*|breakdown|attributable|segment\w*|region\w*|geograph\w*|subsidiar\w*|converted|million|billion|lakh|usd|per|domestic|international|products?|services|employees?|taxes|customers?|risk\w*|target\w*|cagr|average|median|trend|reasons?|impact|other income|interest|exceptional|non current|ratio of|versus|vs|and|or)\b',q):
        return None
    if 'standalone' in q and 'consolidated' in q:
        return None
    matches=[]
    for metric,pattern in METRICS.items():
        pat=r'\b(?:'+pattern+r')\b'
        if re.search(pat,q):
            matches.append(metric)
            q=re.sub(pat,' ',q)
    if len(matches)!=1 or re.search(r'\b(?:margin|ratio|percentage of|composition|equity|dividends?|cash|debt|liabilities|profit|assets|ebitda|earnings|growth rate of return)\b',q):
        return None
    years=sorted(set(map(int,re.findall(r'(?<!\d)(20\d{2})\b',q))),reverse=True)
    if len(years)>2:
        return None
    if re.search(r'\b(?:fy|year)\s*(?:19|20)\d{2}\s*to\s*date|\b(?:19\d{2}|qtr|how many|who|where|which|mix|trend|proportion|market|distribution|contribution|between segments|break up|split|by division|outstanding|budgeted|subsidiary)\b',q):
        return None
    compare=len(years)==2 or bool(re.search(r'\b(?:grew|grow\w*|increas\w*|decreas\w*|fell|declin\w*|chang\w*|compar\w*|previous|prior|yoy|year on year)\b',q))
    return matches[0],('standalone' if 'standalone' in q else 'consolidated'),years,compare

def structured(path,question):
    from .statement_answers import _money,_response
    query=lookup(question)
    if not query:
        return
    metric,scope,years,compare=query
    ratio=RATIOS.get(metric)
    names=ratio[:2] if ratio else [metric]
    data={}
    records=facts(path)
    if scope=='consolidated' and 'consolidated' not in question.lower() and not any(t['statement_scope']==scope for t in records):
        scope='standalone'
    for item in records:
        if item['statement_scope']==scope and item['metric'] in names:
            data[item['financial_year'],item['metric']]=item
    available=sorted({y for y,k in data if all((y,m) in data for m in names)},reverse=True)
    if ratio and (not available or 'reported' in question.lower()):
        from .layout import disclosures
        latest=max((t['financial_year'] for t in facts(path) if t['statement_scope']==scope),default=None)
        if latest:
            entry=disclosures(report(path)[0]['pages'],scope,latest).get(metric)
            if entry:
                requested=years or [latest]
                if compare and len(requested)==1:
                    requested=[requested[0],requested[0]-1]
                values={latest:entry['current'],latest-1:entry['previous']}
                if set(requested)<=set(values):
                    unit='%' if ratio[2]==100 else '×'
                    page=entry['page_number']
                    text=' '.join(f"Reported {scope} {metric.replace('_',' ')} in FY{y} was {values[y]}{unit} [Page {page}]." for y in requested)
                    return _response(question,text,[page],'reported_ratio')
    if not available:
        return
    if years and years[0]>available[0] and len(available)>=2:
        page=data[available[0],names[0]]['page_number']
        return _response(question,f"I can’t verify FY{years[0]} actual results. The latest figures found cover FY{available[0]} and FY{available[1]} [Page {page}].",[page],'outside_statement_period')
    selected=years or [available[0]]
    if compare and len(selected)==1:
        selected.append(selected[0]-1)
    if not set(selected)<=set(available):
        return
    items=[data[y,m] for y in selected for m in names]
    units={(t['currency'],t['reporting_unit'],t['reporting_multiplier']) for t in items}
    if len(units)!=1:
        return
    currency,unit,_=units.pop()
    if currency=='Not identified' or unit=='reported_unit':
        return
    def money(value):
        if currency=='INR' and unit=='crore':
            return _money(value)
        return f'{currency} {value:,.2f} {unit}'
    pages=set()
    lines=[]
    numbers=[]
    for y in selected:
        rows=[data[y,k] for k in names]
        src=sorted({p for t in rows for p in t.get('source_pages',[t['page_number']])})
        pages.update(src)
        value=rows[0]['value']
        if ratio:
            if rows[1]['value']<=0:
                return
            value=value/rows[1]['value']*ratio[2]
            shown=f'{value:.2f}'+('%' if ratio[2]==100 else '×')
        else:
            shown=money(value)
        numbers.append(value)
        lines.append(f"{scope.capitalize()} {metric.replace('_',' ')} in FY{y} was {shown} "+' '.join(f'[Page {p}]' for p in src)+'.')
    if len(numbers)==2:
        a,b=numbers
        diff=a-b
        if ratio:
            desc=f"{diff:+.2f} "+('percentage points' if ratio[2]==100 else '×')
        else:
            desc=('increase of ' if diff>0 else 'decrease of ' if diff<0 else 'change of ')+money(abs(diff))
            if b>0:
                desc+=f' ({abs(diff)/b*100:.2f}%)'
        lines.append('Calculated '+desc+' '+' '.join(f'[Page {p}]' for p in sorted(pages))+'.')
    if ratio:
        lines.append('Calculated using '+names[0].replace('_',' ')+' divided by '+names[1].replace('_',' ')+('.' if ratio[2]==1 else ', expressed as a percentage.'))
    for label in dict.fromkeys(t['label'] for t in items if t.get('source')=='physical_layout' and ' + ' in t['label']):
        lines.append('Basis — '+label)
    return _response(question,'\n\n'.join(lines),pages,'statement_row')

@lru_cache(maxsize=3)
def _sparse(path,stamp,size):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from .statement_answers import _pages
    from .rag_service import create_chunks
    chunks=create_chunks(_pages(path,stamp,size),1400,220)
    vec=TfidfVectorizer(stop_words='english',sublinear_tf=True,ngram_range=(1,2),max_features=90000)
    return chunks,vec,vec.fit_transform(c['text'] for c in chunks)

def retrieve(path,question,k):
    from .rag_service import hybrid_search,build_report_index
    from .statement_answers import _pages
    stat=path.stat()
    args=(path,stat.st_mtime_ns,stat.st_size)
    try:
        chunks=hybrid_search(path.name,question,k,full_risk_table=True)
    except FileNotFoundError:
        try:
            import faiss,rank_bm25,sentence_transformers
            with _locks[hash(path)%len(_locks)]:
                try:
                    chunks=hybrid_search(path.name,question,k,full_risk_table=True)
                except FileNotFoundError:
                    build_report_index(path.name,_pages(*args))
                    chunks=hybrid_search(path.name,question,k,full_risk_table=True)
        except Exception as err:
            log.warning('Hybrid index unavailable (%s), using local text search',type(err).__name__)
            chunks=[]
    except Exception as err:
        log.warning('Hybrid retrieval unavailable (%s)',type(err).__name__)
        chunks=[]
    query=question
    if re.search(r'\brisks?\b',question,re.I):
        query+=' emerging risks mitigation impact enterprise risk management'
    try:
        corpus,vec,matrix=_sparse(*args)
        scores=(matrix @ vec.transform([query]).T).toarray().ravel()
        lexical=[corpus[int(i)] for i in (-scores).argsort()[:k*3] if scores[i]>0]
    except ValueError:
        lexical=[]
    out=[]
    counts=Counter()
    for item in (chunks[:k]+lexical+chunks[k:]):
        p=item['page_number']
        if counts[p]>=2 or any(t['text']==item['text'] for t in out):
            continue
        out.append(item)
        counts[p]+=1
        if len(out)>=min(16,k+5):
            break
    return out

def answer(path,question,k):
    from .profit_bridge import reconcile_profit
    from .gemini_service import generate_financial_answer
    from .statement_answers import _response
    result=reconcile_profit(path,question)
    if result:
        return result
    try:
        result=structured(path,question)
        if result:
            return result
    except (ValueError,ArithmeticError,KeyError):
        log.exception('Structured lookup unavailable')
    chunks=retrieve(path,question,k)
    if not chunks:
        return _response(question,'I could not find supporting text. For an image-only PDF, enable OCR or upload a searchable version.',[],'no_evidence')
    if os.getenv('GEMINI_API_KEY'):
        # Supply statement facts alongside passages for compound or qualitative questions.
        try:
            grouped={}
            for t in facts(path):
                if t['statement_scope']!='consolidated' and 'standalone' not in question.lower():
                    continue
                if t['currency']=='Not identified' or t['reporting_unit']=='reported_unit':
                    continue
                refs=t.get('source_pages',[t['page_number']])
                if len(refs)>1:
                    continue
                grouped.setdefault(t['page_number'],[]).append(
                    f"{t['statement_scope']} FY{t['financial_year']} {t['metric']} = {t['value']} {t['currency']} {t['reporting_unit']} ({t['label']})")
            if re.search(r'profit|asset|revenue|cash|liabilit|equity|sales|margin|debt|financial|ratio',question,re.I):
                chunks=chunks+[dict(page_number=p,text='Unverified statement extractions. Check against source. '+'; '.join(items)) for p,items in list(grouped.items())[:8]]
        except (ValueError,ArithmeticError,KeyError):
            log.warning('Using passage search without structured context')
        try:
            result=generate_financial_answer(question,chunks)
            return dict(success=True,question=question,retrieved_chunks=len(chunks),answer_method='rag',**result)
        except Exception as err:
            log.warning('Generation failed (%s)',type(err).__name__)
            reason='Gemini is unavailable. Check your model, key and quota.'
    else:
        reason='Gemini is not configured. Set GEMINI_API_KEY in the project .env and restart the API.'
    if re.search(r'\brisks\b',question,re.I):
        from .statement_answers import direct_answer
        table=direct_answer(path,question)
        if table and table.get('answer_method')=='risk_table':
            return table
    selected=chunks[:3]
    excerpts=[f"[Page {t['page_number']}] "+' '.join(t['text'].split())[:450]+'…' for t in selected]
    return _response(question,reason+'\n\nSearch excerpts for review only\n\n'+'\n\n'.join(excerpts),
                     [t['page_number'] for t in selected],'search_only')
