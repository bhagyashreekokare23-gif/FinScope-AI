import { useState } from 'react'
import examples from './examples.json'

const num = n => n == null ? '—' : n.toLocaleString('en-IN', {maximumFractionDigits:2})
const id = r => r.storedFilename || r.company
const key = s => s.toLowerCase().trim()
const unit = a => [a.comparison_compatibility.currency.toUpperCase(), a.comparison_compatibility.reporting_unit].join(' ')
const compatible = a => JSON.stringify([a.statement_scope,unit(a),a.comparison_compatibility.reporting_multiplier])
const percent = n => (n*100).toFixed(0)+'%'
function Bar({value,max,alt}) {
  const width = max ? Math.min(100, 100*Math.abs(value)/max) : 0
  return <div className="track" aria-hidden="true"><i style={{width:width+'%',background:value<0?'#c35338':alt?'#068578':'#385ae2'}} /></div>
}
export function Revenue({data,format}) {
  const rows=[data.previous_year,data.current_year]
  const max=Math.max(...rows.map(y=>Math.abs(y.financial_data.revenue||0)))
  return <div className="revenue-bars">{rows.map((y,i)=><section key={y.financial_year}>
    <div className="spread"><span>FY{y.financial_year}</span><strong>{format(y.financial_data.revenue)}</strong></div>
    <Bar value={y.financial_data.revenue} max={max} alt={!i}/>
  </section>)}<p>Annual growth · {data.indicators.revenue_growth==null?'Unavailable':num(data.indicators.revenue_growth)+'%'}</p></div>
}

export function Reports({reports,rename,open}) {
  return <section className="panel lab"><h2>Report library</h2>
    <p>Reports in this tab stay available until refresh. Use the same company label for several years of one business.</p>
    {!reports.length && <p>Choose an annual report above to begin.</p>}
    {reports.map(r=><div className="report-row" key={id(r)}>
      <label>Company<input maxLength={100} value={r.company} onChange={e=>rename(id(r),e.target.value)}/></label>
      <div><a href={r.pdfUrl} target="_blank" rel="noreferrer">{r.filename}</a><p>{r.analysis ? 'FY'+r.analysis.current_year.financial_year+' · '+unit(r.analysis) : 'No comparable analysis yet'}</p></div>
      <button onClick={()=>open(id(r))}>Open report</button>
    </div>)}
  </section>
}

const metrics=[
  ['Revenue','revenue',''],['Net profit','net_profit',''],['Operating cash flow','operating_cash_flow',''],
  ['Revenue growth','revenue_growth','%'],['Net profit growth','net_profit_growth','%'],
  ['Net profit margin','net_profit_margin','%'],['Current ratio','current_ratio','×'],
  ['Operating cash flow ratio','operating_cash_flow_ratio','×']
]
function comparisonRows(reports){
  return metrics.map(([title,metric,suffix])=>{
    const values=reports.map(r=>suffix?r.analysis.indicators[metric]:r.analysis.current_year.financial_data[metric])
    return {title,metric,suffix,values,max:Math.max(...values.map(n=>Math.abs(n||0)))}
  })
}
function download(name, rows){
  const text=rows.map(row=>row.map(cell=>{
    let s=String(cell??'')
    if(typeof cell==='string' && /^\s*[=+@-]/.test(s)) s="'"+s
    return '"'+s.replaceAll('"','""')+'"'
  }).join(',')).join('\r\n')
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob(['\uFEFF'+text],{type:'text/csv;charset=utf-8'}))
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
export function Comparison({reports}) {
  const ready=reports.filter(r=>r.analysis && key(r.company))
  const [demo,setDemo]=useState(false)
  const sample=demo||ready.length<2
  const list=sample?examples:ready
  const [left,setLeft]=useState('')
  const [right,setRight]=useState('')
  if(ready.length<2 && !demo)return <section className="panel lab intro"><h2>Compare two companies</h2>
    <p>{ready.length?'Add a second analysed PDF for the same fiscal period.':'Upload or recover two reports with matching years, scope and units.'}</p>
    <button onClick={()=>setDemo(true)}>Preview a sample comparison</button></section>
  const a=list.find(r=>id(r)===left)||list[0]
  const b=list.find(r=>id(r)===right && id(r)!==id(a))||list.find(r=>id(r)!==id(a))
  const pair=[a,b]
  const [x,y]=pair.map(r=>r.analysis)
  const samePeriod=x.current_year.financial_year===y.current_year.financial_year && x.previous_year.financial_year===y.previous_year.financial_year
  const reason=key(a.company)===key(b.company)?'Select two distinct companies. Edit company labels in Reports.':
    !samePeriod?'Choose reports covering the same fiscal years.':
    compatible(x)!==compatible(y)||!x.comparison_compatibility.reporting_multiplier||/unknown|not identified|reported_unit/i.test(unit(x))?'Currency, statement scope and units must match.':''
  const rows=comparisonRows(pair)
  const fy=x.current_year.financial_year
  return <section className="lab">
    <div className="spread"><span className="chip">{sample?'Example · extracted FY2026 data':'Uploaded reports'}</span>
      {<button onClick={()=>setDemo(!demo)}>{demo?'Back to uploads':'See example'}</button>}</div>
    <p>{sample?'TCS and Infosys figures come from the supplied annual reports. Upload two compatible PDFs to compare your own.':'Choose two reports. Confirm that fiscal year-end dates and accounting definitions align.'}</p>
    <div className="twins">{pair.map((r,i)=><div className="panel company-box" key={i}>
      <label>{i?'Company B':'Company A'}
        <select disabled={sample} value={id(r)} onChange={e=>{
          if(e.target.value===id(pair[1-i])) (i?setLeft:setRight)(id(r))
          ;(i?setRight:setLeft)(e.target.value)
        }}>{list.map(o=><option key={id(o)} value={id(o)}>{o.company} · FY{o.analysis.current_year.financial_year} · {o.filename}</option>)}</select>
      </label>
      <p>FY{r.analysis.current_year.financial_year} revenue · {unit(r.analysis)}</p>
      <h2>{num(r.analysis.current_year.financial_data.revenue)}</h2>
      <small>{r.analysis.indicators.revenue_growth==null?'Growth unavailable':num(r.analysis.indicators.revenue_growth)+'% annual growth'}</small>
    </div>)}</div>
    {reason?<p role="alert">{reason}</p>:<div className="panel">
      <div className="spread"><h3>FY{fy} · {x.statement_scope} · {unit(x)}</h3>
      <button onClick={()=>download('comparison-'+fy+'.csv',[['FY'+fy,unit(x),a.company,b.company,'A minus B'],...rows.map(r=>[r.title,r.suffix||unit(x),...r.values,r.values.every(Number.isFinite)?+(r.values[0]-r.values[1]).toFixed(2):null])])}>Export CSV</button></div>
      <div className="scroll"><table><thead><tr><th>Metric</th><th>{a.company}</th><th>{b.company}</th><th>A − B</th></tr></thead>
      <tbody>{rows.map(({title,metric,suffix,values,max})=><tr key={metric}><th>{title}</th>
        {values.map((v,i)=>{
          const r=pair[i], page=r.analysis.current_year.sources?.[metric]?.page_number
          return <td key={i}>{num(v)}{v!=null&&suffix} {page && (r.pdfUrl?<a href={r.pdfUrl+'#page='+page} target="_blank" rel="noreferrer">p.{page}</a>:<small>p.{page}</small>)}
            {v!=null && <Bar value={v} max={max} alt={i===1}/>}</td>
        })}<td>{values.every(Number.isFinite)?num(values[0]-values[1])+(suffix==='%'?' pp':suffix):'—'}</td>
      </tr>)}</tbody></table></div>
      <p>Bars compare magnitude within each row. Orange indicates a negative value. Percentage gaps use percentage points (pp). A dash means the metric was unavailable. Check amounts against the cited pages.</p>
    </div>}
  </section>
}

async function request(url,body){
  const res=await fetch(url,{method:'POST',...(body?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})})
  const data=await res.json().catch(()=>({}))
  if(!res.ok){
    const err=new Error(typeof data.detail==='string'?data.detail:data.detail?.[0]?.msg||'Check FastAPI and your input.')
    err.index=res.status===404 && err.message.startsWith('Report index not found')
    throw err
  }
  return data
}

function collect(reports,active){
  const rows=new Map(), conflicts=new Set()
  if(active?.analysis && key(active.company)) for(const r of reports){
    if(!r.analysis||key(r.company)!==key(active.company)||compatible(active.analysis)!==compatible(r.analysis)) continue
    for(const y of [r.analysis.previous_year,r.analysis.current_year]){
      const {revenue,net_profit}=y.financial_data
      if(revenue==null||net_profit==null)continue
      const row=[y.financial_year,revenue,net_profit].join(',')
      if(rows.has(y.financial_year)&&rows.get(y.financial_year)!==row)conflicts.add(y.financial_year)
      else rows.set(y.financial_year,row)
    }
  }
  return {text:[...rows.values()].sort().join('\n'),conflicts:[...conflicts]}
}

export function History({api,active,reports}){
  const initial=collect(reports,active)
  const [company,setCompany]=useState(active?.company||'')
  const [units,setUnits]=useState(active?.analysis?unit(active.analysis):'INR crore')
  const [text,setText]=useState(initial.text)
  const [result,setResult]=useState(null)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const [year,setYear]=useState(null)
  const selected=result?.results.find(r=>r.year===year)
  function change(value){setText(value);setResult(null);setError('')}
  async function run(){
    setBusy(true);setError('');setResult(null)
    try{
      const lines=text.trim().split(/\r?\n/).filter(l=>l.trim())
      if(/^year\s*,/i.test(lines[0]))lines.shift()
      const rows=lines.map(l=>{
        const parts=l.split(',').map(s=>s.trim())
        if(parts.length!==3 || !parts.every(s=>s && Number.isFinite(Number(s))))throw Error('Use three numeric columns and omit thousands separators.')
        const [year,revenue,profit]=parts.map(Number)
        return {year,revenue,profit}
      })
      if(rows.length<5)throw Error('Add at least five consecutive years. Each pair produces one model observation.')
      const data=await request(api+'/api/anomalies/history',{company:company.trim(),unit:units.trim(),rows})
      setResult(data);setYear([...data.results].sort((a,b)=>b.score-a.score)[0].year)
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  return <section className="panel lab">
    <span className="chip">Company history</span><h2>Which years stand out?</h2>
    <p>We combine the active company’s matching uploads by label, scope and unit. Check the figures or paste at least five consecutive years of one company. Use the same accounting basis throughout.</p>
    <fieldset disabled={busy}>
    <div className="twins"><label>Company<input value={company} onChange={e=>{setCompany(e.target.value);change(text)}}/></label>
    <label>Reporting unit<input value={units} onChange={e=>{setUnits(e.target.value);change(text)}}/></label></div>
    {initial.conflicts.length>0&&<p role="alert">Reports disagree on {initial.conflicts.join(', ')}. The newest upload is shown. Verify those years before running.</p>}
    <label>Year, revenue, net profit · one row per year<textarea rows={5} value={text} placeholder="Year,Revenue,Profit" onChange={e=>change(e.target.value)}/></label>
    <div className="spread"><input type="file" accept=".csv" aria-label="Import annual CSV" onChange={async e=>{const f=e.target.files[0]; if(f&&f.size<100000)change(await f.text());else setError('Use a CSV smaller than 100 KB.')}}/>
    <button onClick={run} disabled={!company.trim()||!units.trim()||!text.trim()}>{busy?'Calculating…':'Run Isolation Forest'}</button></div>
    </fieldset>
    {error&&<p role="alert">{error}</p>}
    {result&&<><h3>{result.company} · {result.reviews} of {result.results.length} years above {result.threshold.toFixed(2)}</h3>
    <p>Higher scores indicate more unusual patterns. Select a year to compare its inputs with historical medians.</p>
    <div className="twins"><div>{result.results.map(r=><button className="year-row" key={r.year} aria-pressed={year===r.year} onClick={()=>setYear(r.year)}>FY{r.year}<Bar value={r.score} max={1} alt={!r.review}/>{r.score.toFixed(4)} {r.review?'Review':''}</button>)}</div>
    <div className="soft"><h3>FY{year} · inputs</h3>{selected && ['Revenue growth (%)','Net margin (%)','Margin change (pp)'].map((label,i)=><p key={label}>{label}<br/><b>{num(selected.features[i])}</b> · median {num(result.medians[i])}</p>)}</div></div>
    <p>Small samples can be unstable. This retrospective screen cannot establish fraud or predict future risk. Medians describe the inputs only.</p></>}
  </section>
}

function Scores({data}){
  const checked=data.results.filter(r=>r.local_match!=null)
  return <>
    <div className="scorecards">{[['Hit rate',percent(data.hit)],['Mean page recall',percent(data.recall)],['Mean reciprocal rank',data.reciprocal_rank.toFixed(2)],['Local value matches',checked.length?checked.filter(r=>r.local_match).length+' / '+checked.length:'—']].map(([title,n])=><div className="soft" key={title}><small>{title}</small><h2>{n}</h2></div>)}</div>
    <div className="spread"><h3>{data.count} questions · top {data.k}</h3>
      <button onClick={()=>download('retrieval-'+data.mode+'.csv',[['Question','Expected pages','Found pages','First rank','Recall','Reciprocal rank','Local match'],...data.results.map(r=>[r.question,r.expected_pages.join(' '),r.found.join(' '),r.rank,r.recall,r.reciprocal_rank,r.local_match])])}>Export CSV</button></div>
    <div className="scroll"><table><thead><tr><th>Question</th><th>Target pages</th><th>Retrieved pages</th><th>First hit</th></tr></thead>
    <tbody>{data.results.map((r,i)=><tr key={i}><td>{r.question}</td><td>{r.expected_pages.join(', ')}</td><td>{r.found.join(', ')||'—'}</td><td>{r.rank?'#'+r.rank:'Miss'}</td></tr>)}</tbody></table></div>
  </>
}

export function Evaluation({api,active}){
  const report=active?.analysis
  const reference=examples.findIndex(r=>key(r.company)===key(active?.company||'') && r.analysis.current_year.financial_year===report?.current_year?.financial_year && report?.statement_scope==='consolidated')
  const [template,setTemplate]=useState(active ? reference : 0)
  const [mode,setMode]=useState('reranked')
  const [custom,setCustom]=useState(null)
  const [data,setData]=useState(null)
  const [status,setStatus]=useState('')
  const [error,setError]=useState('')
  const year=report?.current_year
  const draft=['revenue','net_profit','operating_cash_flow','current_assets','current_liabilities','shareholders_equity','total_debt']
    .filter(k=>year?.sources?.[k]?.page_number && year.financial_data[k]!=null)
    .map(k=>({question:'What was '+report.statement_scope+' '+k.replaceAll('_',' ')+' in FY'+year.financial_year+'?',
      pages:year.sources[k].source_pages||[year.sources[k].page_number],expected:String(year.financial_data[k])}))
  const sample=template===-1?{cases:draft}:examples[template]
  const text=custom??sample.cases.map(r=>[r.question,r.pages.join(','),r.expected].join(' | ')).join('\n')
  function reset(){setError('');setData(null)}
  async function run(){
    reset();setStatus('Measuring retrieval…')
    const base=api+'/api/reports/'+encodeURIComponent(active.storedFilename)
    try{
      const cases=text.split(/\r?\n/).filter(l=>l.trim()).map(line=>{
        const [question,pages,expected='']=line.split('|').map(s=>s.trim())
        if(!question||!pages||!/^\d+(\s*,\s*\d+)*$/.test(pages))throw Error('Provide a question and PDF page numbers separated by a vertical bar.')
        return {question,pages:pages.split(',').map(Number),expected}
      })
      const evaluate=()=>request(base+'/evaluate',{cases,mode,k:5})
      try{setData(await evaluate())}catch(e){
        if(!e.index)throw e
        setStatus('Building the local search index…')
        await request(base+'/index')
        setData(await evaluate())
      }
    }catch(e){setError(e.message)}finally{setStatus('')}
  }
  if(!active)return <section className="panel intro"><h2>Select a report first</h2><p>Upload a PDF or choose one from Reports to evaluate retrieval.</p></section>
  return <section className="lab panel">
    <span className="chip">{active?'Active upload':'Saved measurements'}</span>
    <h2>Can search find the right page?</h2>
    <p>{active?active.filename+' · Check every target page against this PDF before running.':'Explore the two saved FY2026 runs, or upload a report for a fresh evaluation.'}</p>
    <fieldset disabled={!!status}>
      <div className="twins"><label>Question set<select value={template} onChange={e=>{setTemplate(+e.target.value);setCustom(null);reset()}}>{active&&<option value={-1}>Current PDF · draft checks</option>}{examples.map((r,i)=><option key={r.company} value={i}>{r.company} FY2026</option>)}</select></label>
      <label>Search method<select value={mode} onChange={e=>{setMode(e.target.value);reset()}}>
        <option value="lexical">TF-IDF baseline</option><option value="reranked">TF-IDF + statement ranking</option>
        {active&&<option value="hybrid">Live FAISS + BM25 + ranking</option>}
      </select></label></div>
      {active&&<>{template===-1&&<p>These draft checks use extracted figures. Verify or edit them against the PDF before evaluation. They are not an independent accuracy test.</p>}<label>Question | expected PDF pages separated by commas | optional expected value
        <textarea rows={7} value={text} onChange={e=>{setCustom(e.target.value);reset()}}/></label>
        <button onClick={run}>{status||'Evaluate top 5'}</button></>}
    </fieldset>
    {error&&<p role="alert">{error}</p>}
    {!active?<Scores data={mode==='lexical'?sample.benchmark:sample.improved}/>:data&&<Scores data={data}/>}
    <p>Hit rate counts questions with any target page. Recall measures how many target pages were found. Reciprocal rank rewards earlier matches. Repeated page numbers mean different text passages. Value matching separately checks the local statement answer for the expected text. These scores do not measure Gemini answer quality.</p>
  </section>
}
