import {useState} from 'react'
import {ArrowUpRight, FileText, ShieldCheck, ChartNoAxesCombined, Search, ArrowRight, FolderOpen} from 'lucide-react'

const number = value => value.toLocaleString('en-IN',{maximumFractionDigits:2})
const label = r => r.company || r.filename
const date = time => new Date(time).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})

function Trends({data,history,format}){
  const [metric,choose]=useState('revenue')
  const [focus,point]=useState(null)
  const years=[data.previous_year,data.current_year]
  const extended=metric==='revenue' && data.comparison_compatibility?.currency==='inr' && data.comparison_compatibility.reporting_unit==='crore' && history?.rows?.length>2
  const rows=extended ? history.rows.map(r=>[r.year,r.revenue]) : years.map(y=>[y.financial_year,y.financial_data[metric]])
  const values=rows.map(r=>r[1])
  const valid=values.every(Number.isFinite)
  const low=Math.min(0,...values),high=Math.max(0,...values)
  const pct=v=>100*(v-low)/(high-low||1)
  const chosen=rows[focus] || rows.at(-1)
  const coords=values.map((v,i)=>[1000*i/(values.length-1),200-pct(v)*2])
  const line=coords.map(([x,y])=>x+','+y).join(' ')
  return <section className="panel trend">
    <div className="spread"><h3>Performance</h3><select aria-label="Chart metric" value={metric} onChange={e=>{choose(e.target.value);point(null)}}>
      <option value="revenue">Revenue</option><option value="net_profit">Net profit</option><option value="operating_cash_flow">Operating cash flow</option>
    </select></div>
    {valid ? <>
      <p className="readout">FY{chosen[0]} <strong>{format(chosen[1])}</strong></p>
      <div className="plot" onMouseLeave={()=>point(null)}>
        {extended && <svg preserveAspectRatio="none" viewBox="0 0 1000 200" aria-hidden="true">
          <defs><linearGradient id="area" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#3764eb" stopOpacity=".22"/><stop offset="1" stopColor="#3764eb" stopOpacity=".01"/></linearGradient></defs>
          <polygon points={'0,200 '+line+' 1000,200'} fill="url(#area)" />
          <polyline points={line} stroke="#315fe3" strokeWidth="3" vectorEffect="non-scaling-stroke" fill="none" strokeLinejoin="round"/>
        </svg>}
        {rows.map(([year,v],i)=><button type="button" key={year} onFocus={()=>point(i)} onBlur={()=>point(null)} onMouseEnter={()=>point(i)} onClick={()=>point(i)}
          aria-label={'FY'+year+' '+format(v)} style={{left:(extended?i*100/(rows.length-1):25+50*i)+'%',width:(extended?90/rows.length:45)+'%'}}>
          {extended?<i className={year===chosen[0]?'dot now':'dot'} style={{bottom:pct(v)+'%'}}/>:<><span className="bar" style={{bottom:Math.min(pct(0),pct(v))+'%',height:Math.abs(pct(v)-pct(0))+'%',background:v<0?'#ce7028':i?'#315fe3':'#94b4ff'}}/><b style={{bottom:Math.max(pct(v),pct(0))+'%'}}>{number(v)}</b></>}
          {(!extended || rows.length<=6 || i%Math.ceil(rows.length/5)===0 && i<rows.length-2 || i===rows.length-1)&&<small>{year}</small>}
        </button>)}
      </div>
      <small>{extended?'Annual history · select a point to see its value':data.statement_scope+' · '+data.currency+' '+data.reporting_unit}</small>
    </>:<p>Two comparable values are needed for this chart. Check Financial Analysis for available figures.</p>}
  </section>
}

function Summary({data,go}){
  const r=data.risk_summary
  const total=data.risk_checks.length
  return <section className="panel overview-risk">
    <div className="spread"><h3>Risk checks</h3><ShieldCheck size={20}/></div>
    <div className="risk-strip" aria-hidden="true">{['normal','warnings','insufficient_data'].map(k=><i key={k} style={{flex:r[k]||0}} className={k}/>)}</div>
    {data.risk_checks.map(row=><div key={row.risk} className="checkline"><span>{row.risk}</span><b className={'signal '+row.status}>{row.status==='normal'?'Normal':row.status==='warning'?'Review':'Unavailable'}</b></div>)}
    <button className="plain" onClick={()=>go('Risk Intelligence')}>View risk analysis · {total-r.insufficient_data}/{total} assessed <ArrowRight size={15}/></button>
  </section>
}

export function Dashboard({active,reports,go,open,format,history,loading,older}){
  const data=active?.analysis
  const k=data?.indicators
  const y=data?.current_year
  const change=(v,suffix='%')=>Number.isFinite(v)?<span className={'change '+(v<0?'down':'')}>{v>0?'+':''}{number(v)}{suffix}</span>:null
  const prior=data?.previous_year.financial_data
  const delta=prior?.revenue>0 && prior.net_profit!=null && k.net_profit_margin!=null?k.net_profit_margin-prior.net_profit/prior.revenue*100:null
  const coverage=data?.data_quality.metric_coverage.current_year
  return <>
    {!data ? <section className="panel intro">
      <div className="intro-mark"><ChartNoAxesCombined size={34}/></div>
      <h2>{loading?'Preparing your workspace…':active?'Report saved':'Start with an annual report'}</h2>
      <p>{active?'Open Reports to run analysis or ask a question about the PDF.':'Select an annual report PDF above. Your figures, source pages and risk checks will appear here.'}</p>
      {!loading&&(active||older.length>0)&&<button className="plain" onClick={()=>go('Reports')}><FolderOpen size={17}/> {active?'Open reports':'Recover earlier uploads ('+older.length+')'}</button>}
    </section>:<>
      <div className="kpis">
        {[
          ['Revenue',format(y.financial_data.revenue),change(k.revenue_growth)],
          ['Net profit',format(y.financial_data.net_profit),change(k.net_profit_growth)],
          ['Net margin',k.net_profit_margin==null?'—':number(k.net_profit_margin)+'%',change(delta,' pp')],
          ['Operating cash flow',format(y.financial_data.operating_cash_flow),change(k.operating_cash_flow_growth)]
        ].map(([name,value,diff])=><button key={name} onClick={()=>go('Financial Analysis')} className="panel kpi">
          <span>{name}<ArrowUpRight size={16}/></span><strong>{value}</strong>
          <small>{diff||'No comparison'} {diff&&'vs FY'+data.previous_year.financial_year}</small>
        </button>)}
      </div>
      <div className="overview-grid">
        <Trends data={data} format={format} history={history}/>
        <Summary data={data} go={go}/>
      </div>
      <div className="source-strip">
        <a href={active.pdfUrl} target="_blank" rel="noreferrer"><FileText size={16}/>{active.filename} ↗</a>
        <button className="plain" onClick={()=>go('Financial Analysis')}>{coverage?.available} of {coverage?.total} figures available <ArrowRight size={14}/></button>
      </div>
    </>}
    {reports.length>0 && <section className="panel recent"><div className="spread"><h3>Recent reports</h3><button className="plain" onClick={()=>go('Reports')}>All reports <ArrowRight size={15}/></button></div>
      {reports.slice(0,4).map(r=><button key={r.storedFilename} className="recent-item" onClick={()=>open(r.storedFilename)}>
        <b>{label(r).slice(0,2).toUpperCase()}</b><strong>{label(r)}</strong><span>{r.analysis?'FY'+r.analysis.current_year.financial_year:'PDF only'}</span>
        <time>{date(r.uploadedAt)}</time><ArrowUpRight size={16}/>
      </button>)}</section>}
  </>
}

function Entry({item,legacy,api,save,open,run,busy}){
  const name=item.storedFilename||item.id
  const [company,setCompany]=useState(item.company||'')
  const [working,setWorking]=useState(false)
  const [failure,setFailure]=useState('')
  async function submit(e){
    e.preventDefault()
    setWorking(true);setFailure('')
    try {await save(item,company.trim(),legacy)}
    catch(err){setFailure(err.message)}
    finally{setWorking(false)}
  }
  return <form className="shelf-row" onSubmit={submit}>
    <div><a target="_blank" rel="noreferrer" href={api+'/api/library/'+name+'/pdf'}>{legacy?'Preview PDF · '+name.slice(0,8):item.filename} ↗</a>
    <small>{date(legacy?item.date*1000:item.uploadedAt)} · {number(item.size/1048576)} MB {item.analysis&&' · FY'+item.analysis.current_year.financial_year+' · '+item.analysis.statement_scope}</small></div>
    <input aria-label={'Company for '+name} value={company} required maxLength={100} placeholder="Company name" onChange={e=>setCompany(e.target.value)}/>
    <button disabled={working||busy||!company.trim()||company.trim()===item.company}>{working?'Saving…':legacy?'Add to library':'Save name'}</button>
    {!legacy&&<><button type="button" disabled={busy} onClick={()=>run(name)}>{item.analysis?'Reanalyse':'Analyse'}</button>
      <button disabled={busy} type="button" onClick={()=>open(name)}>Open</button></>}
    {failure&&<p role="alert">{failure}</p>}
  </form>
}

export function Shelf({reports,older,...props}){
  const [filter,search]=useState('')
  const list=reports.filter(r=>(r.company+' '+r.filename).toLowerCase().includes(filter.trim().toLowerCase()))
  return <section className="panel lab shelf">
    <div className="spread"><h2>Saved reports · {reports.length}</h2><label><Search size={15}/><input placeholder="Find a company or PDF" aria-label="Find a report" value={filter} onChange={e=>search(e.target.value)}/></label></div>
    <p>Saved on this computer. Use the same company name for reports from different years.</p>
    {list.map(r=><Entry key={r.storedFilename} item={r} {...props}/>)}
    {!list.length && <p>{filter?'No matching reports.':'Select a PDF above or recover a previous upload below.'}</p>}
    {!!older.length&&<details open={!reports.length}><summary>Earlier uploads · {older.length}</summary>
      <p>Older uploads have no saved name. Preview the PDF, enter its company and choose Add to library. Then select Analyse.</p>
      {older.map(r=><Entry key={r.id} legacy item={r} {...props}/>)}
    </details>}
  </section>
}
