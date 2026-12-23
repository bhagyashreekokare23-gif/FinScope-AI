import { useEffect, useState } from 'react'
import './AutomaticHistory.css'

const fmt = x => x.toLocaleString('en-IN', { maximumFractionDigits: 2 })
const sign = x => (x > 0 ? '+' : '') + x.toFixed(4)

function Source({row, reports}) {
  const report = reports.find(r => r.storedFilename === row.file)
  if (!report) return null
  return row.pages.map(p => <a key={p} href={report.pdfUrl+'#page='+p}
    target="_blank" rel="noreferrer" title={report.filename}>p. {p}</a>)
}

function Scores({model, rows}) {
  const [year,setYear] = useState(null)
  const chosen = model.results.find(r=>r.year===year) ||
    model.results.reduce((a,b)=>a.score>b.score?a:b)
  const peak = Math.max(...chosen.contributions)
  const driver = chosen.contributions.indexOf(peak)
  const ceiling = Math.ceil(Math.max(model.threshold,...model.results.map(r=>r.score))*10)/10
  const width = n => 100*n/ceiling+'%'
  return <>
    <h2>{model.reviews} of {model.results.length} annual changes flagged for review</h2>
    <p>FY{rows[0].year} is the starting year. Select a later year to see how it differs from the rest of this company’s history.</p>
    <div className="ah-grid">
      <div>
        <h3>Isolation Forest</h3>
        <p>Review threshold · above {model.threshold.toFixed(2)}</p>
        {model.results.map(r=><button type="button" key={r.year} className="ah-row" aria-pressed={r.year===chosen.year} onClick={()=>setYear(r.year)}>
          <span>FY{r.year}</span>
          <span className="ah-meter" aria-hidden="true"><span style={{width:width(r.score),background:r.review?'#bd6810':'#365ad2'}}/><i style={{left:width(model.threshold)}} /></span>
          <strong>{r.score.toFixed(4)}</strong><span>{r.review?'Review':'—'}</span>
        </button>)}
      </div>
      <div className="ah-detail" aria-live="polite">
        <h3>FY{chosen.year} · {chosen.review?'Review':'Within threshold'}</h3>
        <p>{peak>0.00005 ? model.labels[driver]+' contributed the most to raising this year’s score.' : 'No individual feature raised the score materially above the reference mean.'}</p>
        {model.labels.map((label,i)=>{
          const suffix = i===2?' pp':'%'
          return <div key={label} className="ah-factor">
            <div><b>{label}</b><small>{fmt(chosen.features[i])}{suffix} · Median {fmt(model.medians[i])}{suffix}</small></div>
            <strong>{sign(chosen.contributions[i])}</strong>
          </div>
        })}
        <p>Adding these Shapley contributions to the average score of {model.mean.toFixed(4)} gives {chosen.score.toFixed(4)}, before rounding. Margin changes use percentage points (pp).</p>
      </div>
    </div>
    <p className="ah-note">{rows.length<8?'Very small sample. Treat flagged years as tentative. ':''}A higher score means a more unusual pattern. It does not establish fraud, losses or future risk.</p>
  </>
}

export default function AutomaticHistory({api,active,reports,onResult}) {
  const company = active?.company.trim().toLowerCase()
  const ids = active ? [active.storedFilename,...reports.filter(r=>company && r!==active && r.company.trim().toLowerCase()===company).map(r=>r.storedFilename)] : []
  const selection = JSON.stringify(ids)
  const [state,setState] = useState(null)
  const [attempt,retry] = useState(0)
  useEffect(()=>{
    if(selection==='[]')return
    const controller=new AbortController()
    async function load(){
      try{
        const res=await fetch(api+'/api/anomalies/automatic',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({reports:JSON.parse(selection)}),signal:controller.signal,
        })
        const data=await res.json().catch(()=>({}))
        if(!res.ok || !Array.isArray(data.rows))throw Error(
          data.detail==='Not Found'?'Restart the updated FastAPI backend to enable automatic history.':
          typeof data.detail==='string'?data.detail:'Could not read the historical table. Check the backend terminal.')
        if(!controller.signal.aborted){setState({selection,attempt,data});onResult?.({id:JSON.parse(selection)[0],data})}
      }catch(error){
        if(!controller.signal.aborted)setState({selection,attempt,error:error.message})
      }
    }
    const timer=setTimeout(load,250)
    return ()=>{clearTimeout(timer);controller.abort()}
  },[api,selection,attempt,onResult])
  if(!active)return <section className="panel ah"><h2>Automatic analysis · waiting for a PDF</h2><p>Click Select Annual Report above, choose a PDF, then click Upload PDF. FinScope will look for five or more consecutive years of revenue and profit. Open Reports to resume an earlier analysis.</p></section>
  if(state?.selection!==selection||state.attempt!==attempt)return <section className="panel ah" role="status">Reading the historical tables in {active.filename}…</section>
  if(state.error)return <section className="panel ah" role="alert"><p>{state.error}</p><button onClick={()=>retry(n=>n+1)}>Retry scan</button></section>
  const {model,rows,basis,reason,unit}=state.data
  const latest=rows.at(-1)
  const reported=active.analysis?.current_year
  const showDifference=latest && reported?.financial_year===latest.year && reported.financial_data.net_profit!=null &&
      reported.financial_data.net_profit!==latest.profit
  return <section className="panel ah">
    <div className="ah-head"><span>{model?'Automatic analysis':'History check'}</span><b>{active.company}</b>
      {latest && <span>FY{rows[0].year}–{latest.year} · {rows.length} years</span>}
    </div>
    <p>Source · {active.filename}</p>
    {model?<Scores model={model} rows={rows}/>:<><h2>More history needed</h2><p>{reason}</p><p>For additional PDFs, use the same company name in Reports. FinScope checks them again automatically.</p></>}
    {latest && <>
      <div className="ah-source"><b>{basis} · {unit}</b>
        <p>{showDifference ? 'The history uses ₹'+fmt(latest.profit)+' crore for FY'+latest.year+'. The financial statements below show ₹'+fmt(reported.financial_data.net_profit)+' crore in group profit. These series are kept separate.' : 'Annual figures are drawn from the uploaded report or matching uploads. Check each row against its source.'}</p>
        <details><summary>View {rows.length} annual figures and PDF sources</summary>
          <div className="ah-scroll"><table><thead><tr><th>FY</th><th>Revenue</th><th>Profit</th>{latest.ebit!=null&&<th>Adjusted EBIT</th>}<th>PDF</th></tr></thead><tbody>
            {rows.map(row=><tr key={row.year}><td>{row.year}</td><td>{fmt(row.revenue)}</td><td>{fmt(row.profit)}</td>{latest.ebit!=null&&<td>{fmt(row.ebit)}</td>}<td><Source row={row} reports={reports}/></td></tr>)}
          </tbody></table></div>
        </details>
      </div>
    </>}
  </section>
}
