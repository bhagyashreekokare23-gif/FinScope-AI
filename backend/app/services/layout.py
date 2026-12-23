"""Reconstruct primary statement rows from physical lines, including two-page spreads."""
import re
from collections import defaultdict, Counter
from decimal import Decimal
from unicodedata import normalize
import pymupdf

TITLE = re.compile(r'^(?:(consolidated|standalone|separate|group|company|parent company) )?'
    r'(balance sheets?|statements? of financial position|statements? of (?:profit (?:and|or|&) loss|income|operations|earnings|comprehensive income|cash flows?)|'
    r'income statements?|profit (?:and|&) loss (?:account|statement)|cash flow statements?)'
    r'(?:\s*[\(\-–:]?\s*(?:contd\.?|continued)\)?)?(?:\s+(?:as at|for the year|as of)\b.*)?$',re.I)
NUMBER = re.compile(r'^(?:[-–—]|\(?[-−+]?\d[\d,]*(?:\.\d+)?\)?)$')
D = Decimal

def clean(s):
    return ' '.join(normalize('NFKC',s).replace('\u00ad','').split())

def physical(page):
    words = page.get_text('words')
    if not words:
        return []
    mid = (page.rect.width/2)
    # Split landscape spreads only where both halves contain financial headings.
    split = page.rect.width > page.rect.height and all(
        re.search(r'\b(?:particulars|balance sheet|statement of|cash flow statement|notes? as at)\b',
                  ' '.join(w[4] for w in words if (w[0]<mid)==side and w[1]<page.rect.height*.33),re.I)
        for side in (True,False))
    lines=[]
    for side in range(2 if split else 1):
        groups=[]
        for w in sorted(words,key=lambda a:(a[1]+a[3],a[0])):
            if split and int(w[0]>=mid)!=side:
                continue
            y=(w[1]+w[3])/2
            if not groups or y-groups[-1][0] > max(1.6, min(4,(w[3]-w[1])*.36)):
                groups.append((y,[]))
            groups[-1][1].append(w)
        lines.extend(clean(' '.join(w[4] for w in sorted(g,key=lambda a:a[0]))) for _,g in groups)
    return lines

def years(lines):
    result=[]
    for line in lines[:15]:
        if re.match(r'^(?:income|expenses|assets|revenue|sales|inventories|profit|net cash)\b',line,re.I):
            break
        for m in re.finditer(r'(?<!\d)((?:19|20)\d\d)(?:\s*[-–/]\s*(\d{4}|\d{2}))?(?!\d)',line):
            y=int(m[1])
            if m[2] and int(m[2])%100==(y+1)%100:
                y+=1
            if y not in result:
                result.append(y)
    if len(result)==2 and abs(result[0]-result[1])==1:
        return tuple(result)

def amount(x):
    if x in ('-','–','—'):
        return None
    x=x.replace('−','-').replace(',','')
    return -D(x[1:-1]) if x.startswith('(') and x.endswith(')') else D(x)

def parse(line):
    parts=line.split()
    if len(parts)<2 or not all(NUMBER.fullmatch(x) for x in parts[-2:]):
        return line,None
    try:
        pair=tuple(map(amount,parts[-2:]))
    except ArithmeticError:
        return line,None
    label=' '.join(parts[:-2])
    label=re.sub(r'\s+(?:note\s*)?\d{1,3}(?:\.\d+)*[a-z]?(?:\([a-z]\))?$','',label,flags=re.I)
    return label,pair

def key(label):
    s=label.lower().replace('’',"'").replace('−','-')
    s=re.sub(r'^\s*(?:\([a-z0-9ivx]+\)|[a-z0-9ivx]+[.)])\s*','',s)
    s=re.sub(r'\s*\((?:[ivx\d +\-]+|[a-z])\)$','',s)
    return ' '.join(re.sub(r"[-–:'*#]",' ',s).split())

def combine(rows):
    return tuple(sum((row[i] or D(0)) for row in rows) for i in (0,1))

def agrees(a,b,n=1):
    return all(x is not None and y is not None and abs(x-y)<=D('.01')*n for x,y in zip(a,b))

def sections(lines):
    headers=[(i,TITLE.fullmatch(s)) for i,s in enumerate(lines) if TITLE.fullmatch(s)]
    for pos,(i,m) in enumerate(headers):
        end=headers[pos+1][0] if pos+1<len(headers) else len(lines)
        block=lines[i+1:end]
        if len(block)<3 or any(re.search('quarter ended|three months ended',s,re.I) for s in block[:8]):
            continue
        scope=(m[1] or '').lower()
        if not scope:
            ss=set(re.findall(r'\b(?:consolidated|standalone)\b',' '.join(lines[:6]).lower()))
            if len(ss)!=1:
                continue
            scope=ss.pop()
        typ=m[2].lower()
        kind='bs' if 'balance' in typ or 'position' in typ else 'cf' if 'cash' in typ else 'pl'
        yield ('consolidated' if scope in ('group','consolidated') else 'standalone'),kind,block

def scan_pdf(path,pages):
    from .financial_extraction import detect_currency, detect_reporting_unit
    buckets=defaultdict(list)
    previous={}
    with pymupdf.open(path) as doc:
        for item in pages:
            raw=item['text']
            if not re.search(r'balance\s+sheets?|statements?\s+of|cash\s+flow|income\s+statement|profit\s+and\s+loss',raw,re.I):
                continue
            p=item['page_number']
            lines=physical(doc[p-1]) if not item.get('ocr') else []
            for view in (lines,[clean(t) for t in raw.splitlines() if t.strip()]):
                accepted=False
                for scope,kind,block in sections(view):
                    ys=years(block)
                    if not ys or sum(parse(s)[1] is not None for s in block)<2:
                        continue
                    head=' '.join(block[:10])
                    if re.search(r'\bstandalone\b',head,re.I) and re.search(r'\bconsolidated\b',head,re.I):
                        continue
                    head=re.sub(r'(?:\x60|\bH\b)(?=\s*(?:in\s+)?(?:crore|lakh|million|thousand))','₹',head,flags=re.I)
                    currency=detect_currency(head)
                    unit,scale=detect_reporting_unit(head)
                    prior=previous.get((scope,kind,ys))
                    if prior and prior[0]==p-1 and re.search(r'contd|continued',raw,re.I):
                        if currency=='Not identified':
                            currency=prior[1]
                        if unit=='reported_unit':
                            unit,scale=prior[2:]
                    if currency=='Not identified' or unit=='reported_unit':
                        continue
                    previous[scope,kind,ys]=(p,currency,unit,scale)
                    accepted=True
                    buckets[scope,kind,ys,currency,unit,scale].extend((p,s) for s in block)
                if accepted:
                    break
    for group,rows in buckets.items():
        yield from interpret(group,rows)

def interpret(group,rows):
    scope,kind,ys,currency,unit,scale=group
    out=defaultdict(list)
    section=''
    entries=[]
    def add(name,v,p,label,method='statement row',refs=None):
        if v and None not in v:
            out[name].append((v,p,label,method,refs or [p]))
    attribution=False
    for p,line in rows:
        label,v=parse(line)
        k=key(label)
        if not v:
            attribution=k in ("profit for the year attributable to","profit for the period attributable to","profit attributable to")
            if k in ('current assets','non current assets','current liabilities','non current liabilities','equity','liabilities'):
                section=k
                entries=[]
            continue
        if kind=='bs':
            if not label and section in ('current assets','current liabilities','non current assets','non current liabilities'):
                if len(entries)>=2 and agrees(combine(entries),v,len(entries)):
                    add(section.replace(' ','_'),v,p,section,'subtotal checked against component rows')
                entries=[]
                section=''
                continue
            if section and label:
                entries.append(v)
            if k in ('current assets','current liabilities','total current assets','total current liabilities','total assets','total equity','total non current assets','total non current liabilities'):
                add(k.removeprefix('total ').replace(' ','_') if 'current' in k else k.replace(' ','_'),v,p,label)
            elif re.fullmatch(r'(?:total )?equity attributable to (?:equity holders|owners|shareholders)(?: of (?:the )?(?:parent|company|group))?|(?:total )?(?:shareholders|stockholders) equity',k):
                add('shareholders_equity',v,p,label)
            elif k in ('non controlling interests','non controlling interest','minority interest'):
                add('minority',v,p,label)
            elif k in ('borrowings','loans and borrowings','interest bearing loans and borrowings') and section in ('current liabilities','non current liabilities'):
                add('short' if section=='current liabilities' else 'long',v,p,label)
            elif k in ('current borrowings','short term borrowings','short term debt'):
                add('short',v,p,label)
            elif k in ('non current borrowings','long term borrowings','long term debt'):
                add('long',v,p,label)
            elif k in ('total debt','total borrowings'):
                add('total_debt',v,p,label)
        if kind=='pl':
            if attribution and k in ('owners of the company','owners of the parent','shareholders of the company'):
                add('profit_attributable_to_shareholders',v,p,label)
            attribution=False
            fields={
                'revenue':r'(?:total )?(?:revenues?|net sales|sales revenue|turnover|operating revenue|revenue from (?:operations|contracts with customers)|net revenues?)',
                'net_profit':r'(?:net )?(?:profit|profit/\(loss\)|profit or loss|loss|net income)(?: after (?:tax|taxation|taxes))?(?: for the (?:year|period))?(?: after tax)?',
                'operating_profit':r'(?:total )?(?:operating profit|operating income|profit from operations|income from operations|profit from operating activities)',
                'income':r'total income','other':r'other income(?:,? net)?',
                'sales':r'(?:revenue from )?sales? of (?:products|goods|finished goods)',
                'services':r'(?:revenue from )?(?:sales? of services|rendering of services|services rendered)',
                'other_sales':r'other operating (?:revenues?|income)',
            }
            for name,pattern in fields.items():
                if re.fullmatch(pattern,k) and k not in ('profit','loss'):
                    add(name,v,p,label)
        if kind=='cf' and re.fullmatch(r'net cash (?:flows? )?(?:generated |provided |used )?(?:from|by|in|from / \(used in\)) operating activities',k):
            add('operating_cash_flow',v,p,label)
    def one(name):
        items=out.get(name,[])
        return items[0] if items and len({t[0] for t in items})==1 else None
    def derive(name,parts,label,check=None):
        items=[one(k) for k in parts]
        if not all(items) or max(x[1] for x in items)-min(x[1] for x in items)>2:
            return
        v=combine([x[0] for x in items])
        if check and not agrees(v,check,len(items)):
            return
        add(name,v,items[0][1],label,'sum of statement components',sorted({x[1] for x in items}))
    if one('income') and one('other') and one('sales'):
        diff=tuple(a-b for a,b in zip(one('income')[0],one('other')[0]))
        parts=[k for k in ('sales','services','other_sales') if one(k)]
        derive('revenue',parts,' + '.join(one(k)[2] for k in parts)+' (checked against total income less other income)',diff)
    if not one('total_debt'):
        derive('total_debt',['short','long'],'Current + non-current borrowings (excludes separate lease liabilities)')
    if not one('total_equity'):
        derive('total_equity',['shareholders_equity','minority'],'Owners’ equity + non-controlling interests')
    for metric in ('profit_attributable_to_shareholders','revenue','net_profit','operating_profit','current_assets','current_liabilities','total_assets','total_equity','shareholders_equity','total_debt','operating_cash_flow'):
        item=one(metric)
        if not item:
            continue
        values,page,label,method,refs=item
        for year,value in zip(ys,values):
            yield dict(metric=metric,financial_year=year,value=float(value),currency=currency,
                       reporting_unit=unit,reporting_multiplier=scale,statement_scope=scope,
                       label=label,page_number=page,source_pages=refs,source='physical_layout',
                       table_number=None,verified=False,confidence='medium',warnings=[],
                       validation_status='unverified',extraction_method=method,confidence_reason=method)

def merge(path,pages,old):
    extra=list(scan_pdf(path,pages))
    def identity(x):
        return tuple(x[k] for k in ('statement_scope','financial_year','metric'))
    index={identity(t):t for t in extra}
    banks={t['statement_scope'] for t in old if t['metric'] in ('advances','deposits')}
    result=[]
    for t in old:
        k=identity(t)
        label=key(t['label'])
        if t['statement_scope'] not in banks and (
            (t['metric']=='total_debt' and label=='borrowings') or
            (t['metric']=='revenue' and label=='total income') or
            (t['metric']=='shareholders_equity' and label=='total equity' and k in index)):
            continue
        new=index.get(k)
        if new and new['extraction_method']!='statement row' and (label in ('current assets','current liabilities','borrowings','revenue from operations') or 'borrowings +' in label):
            continue
        result.append(t)
        index.pop(k,None)
    return result+list(index.values())

def disclosures(pages,scope,year):
    """Accept explicit paired ratio tables only. Never backsolve amounts from rounded ratios."""
    found={}
    for page in pages:
        text=page['text']
        if not re.search(r'operating (?:profit )?margin|debt[ -]equity ratio',text,re.I):
            continue
        lines=[clean(s).lower() for s in text.splitlines() if s.strip()]
        for i,line in enumerate(lines[:-1]):
            if {line,lines[i+1]}!={'standalone','consolidated'}:
                continue
            header=' '.join(lines[i+2:i+12])
            dates=[int(y) for y in re.findall(r'\b(20\d\d)\b',header)][:4]
            if dates!=[year,year-1]*2:
                continue
            start=0 if scope==line else 2
            for j in range(i+2,min(len(lines)-4,i+65)):
                k=lines[j]
                if re.fullmatch(r'operating (?:profit )?margin\s*\(%\).*',k):
                    name='operating_profit_margin'
                elif re.fullmatch(r'debt[ -](?:to[ -])?equity ratio[\d ()a-z*]*',k):
                    name='debt_to_equity_ratio'
                else:
                    continue
                nums=lines[j+1:j+5]
                if not all(re.fullmatch(r'-?\d+(?:\.\d+)?%?',a) for a in nums):
                    continue
                entry=dict(page_number=page['page_number'],label=k,current=float(nums[start].rstrip('%')),
                           previous=float(nums[start+1].rstrip('%')))
                if name in found and found[name]!=entry:
                    found[name]=None
                else:
                    found[name]=entry
    return {k:v for k,v in found.items() if v}
