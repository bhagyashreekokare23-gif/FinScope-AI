
import { useEffect, useRef, useState } from 'react'

import {
  LayoutDashboard,
  ChartNoAxesCombined,
  ShieldAlert,
  Bot,
  GitCompareArrows,
  FileText,
  ListChecks,
  Activity,
  Menu,
  Plus,
  Upload,
  CheckCircle,
  LoaderCircle,
  XCircle,
} from 'lucide-react'

import Analyst from './analyst'
import AutomaticHistory from './AutomaticHistory'
import './App.css'
import { Comparison, History, Evaluation } from './Workspace'
import './Workspace.css'
import {Dashboard,Shelf} from './Dashboard'
import './Design.css'

// FastAPI backend URL
const API_BASE_URL = 'http://127.0.0.1:8000'

// Sidebar navigation
const navigation = [
  { name: 'Overview', icon: LayoutDashboard },
  { name: 'Financial Analysis', icon: ChartNoAxesCombined },
  { name: 'Risk Intelligence', icon: ShieldAlert },
  { name: 'AI Financial Analyst', icon: Bot },
  { name: 'Company Comparison', icon: GitCompareArrows },
  { name: 'RAG Evaluation', icon: ListChecks },
]

function App() {
  const [activePage, setActivePage] = useState('Overview')
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 870)

  const [selectedFile, setSelectedFile] = useState(null)
  const [uploadedReports, setUploadedReports] = useState([])

  const [uploadMessage, setUploadMessage] = useState('')
  const [uploadStatus, setUploadStatus] = useState('')
  const [isUploading, setIsUploading] = useState(false)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [activeId, setActiveId] = useState('')
  const active = uploadedReports.find(r => r.storedFilename === activeId)
  const analysisData = active?.analysis
  const [company, setCompany] = useState('')
  const [older,setOlder]=useState([])
  const [restoring,setRestoring]=useState(true)
  const [libraryError,setLibraryError]=useState('')
  const [history,setHistory]=useState(null)
  const pdfLink = id => API_BASE_URL+'/api/library/'+id+'/pdf'
  const select = id => {setActiveId(id); setUploadMessage('')}
  const open = id => {select(id);setActivePage('Overview')}

  useEffect(()=>{
    const controller=new AbortController()
    async function restore(){
      try {
        const response=await fetch(API_BASE_URL+'/api/library',{signal:controller.signal,cache:'no-store'})
        if(!response.ok)throw Error()
        const data=await response.json()
        if(controller.signal.aborted)return
        const reports=data.reports.map(r=>({...r,pdfUrl:pdfLink(r.storedFilename)}))
        setUploadedReports(reports)
        setOlder(data.older)
        let last=''
        try{last=localStorage.getItem('finscope.active')}catch{last=''}
        setActiveId(reports.find(r=>r.storedFilename===last)?.storedFilename || reports[0]?.storedFilename || '')
      }catch{
        if(!controller.signal.aborted)setLibraryError('Cannot load the report library. Start the updated FastAPI server, then reload.')
      }finally{if(!controller.signal.aborted)setRestoring(false)}
    }
    restore()
    return ()=>controller.abort()
  },[])
  useEffect(()=>{
    if(activeId)try{localStorage.setItem('finscope.active',activeId)}catch{ /* optional selection */ }
  },[activeId])
  useEffect(()=>{
    if(uploadStatus!=='success'||!uploadMessage)return
    const timer=setTimeout(()=>setUploadMessage(''),5000)
    return ()=>clearTimeout(timer)
  },[uploadStatus,uploadMessage])
  useEffect(()=>{window.scrollTo(0,0)},[activePage,activeId])

  async function save(item,label,legacy){
    const id=item.storedFilename||item.id
    const r=await fetch(API_BASE_URL+'/api/library/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({company:label})})
    if(!r.ok)throw Error('Could not save the company name. Check the PDF is still available.')
    if(legacy){
      const entry={storedFilename:id,filename:id,company:label,pdfUrl:pdfLink(id),size:item.size,uploadedAt:new Date(item.date*1000).toISOString()}
      setUploadedReports(old=>[entry,...old])
      setOlder(old=>old.filter(v=>v.id!==id))
      select(id)
    }else setUploadedReports(old=>old.map(v=>v.storedFilename===id?{...v,company:label}:v))
  }

  const fileInputRef = useRef(null)

  // Handle PDF selection
  const handleFileChange = (event) => {
    const file = event.target.files?.[0]

    if (!file) return

    if (
      file.type !== 'application/pdf' &&
      !file.name.toLowerCase().endsWith('.pdf')
    ) {
      setSelectedFile(null)
      setUploadStatus('error')
      setUploadMessage('Please select a valid PDF file.')
      event.target.value = ''
      return
    }

    if (file.size > 100 * 1024 * 1024) {
      setSelectedFile(null)
      setUploadStatus('error')
      setUploadMessage('File size exceeds the 100 MB limit.')
      event.target.value = ''
      return
    }

    setCompany(file.name.replace(/\.pdf$/i, '').split(/[_ -](?:annual|integrated|ar(?:[-_ ]|$)|rev[-_ ]|fy\d|20\d\d)/i)[0].replace(/[-_]+/g, ' ').trim().slice(0,100))
    setSelectedFile(file)
    setUploadStatus('selected')
    setUploadMessage('PDF selected successfully. Click Upload PDF to continue.')
  }

  // Open file selection window
  const handleUploadClick = () => {
    fileInputRef.current?.click()
  }

  // Upload PDF to FastAPI backend
  const handleUpload = async () => {
    if (!selectedFile) {
      setUploadStatus('error')
      setUploadMessage('Please select a PDF file first.')
      return
    }

    setIsUploading(true)
    setUploadStatus('uploading')
    setUploadMessage('Uploading your annual report...')

    try {
      const formData = new FormData()
      formData.append('file', selectedFile)

      const response = await fetch(
        `${API_BASE_URL}/api/reports/upload?company=${encodeURIComponent(company.trim()||selectedFile.name)}`,
        {
          method: 'POST',
          body: formData,
        }
      )

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(
          data.detail || 'Unable to upload the PDF.'
        )
      }

      if (!data.success) {
        throw new Error('The backend could not confirm the upload.')
      }

      const storedFilename = data.stored_filename || data.filename
      if (!storedFilename) {
        throw new Error('The upload succeeded, but the backend did not return a stored filename.')
      }

      setActiveId(storedFilename)
      const pdfUrl = pdfLink(storedFilename)
      setUploadedReports((previousReports) => [
        {
          filename: data.original_filename || data.filename || selectedFile.name,
          company: company.trim() || selectedFile.name,
          pdfUrl,
          storedFilename,
          size: data.size_bytes || selectedFile.size,
          uploadedAt: new Date().toISOString(),
        },
        ...previousReports,
      ])

      setSelectedFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''

      await analyse(storedFilename)
    } catch (error) {
      console.error('Upload error:', error)

      setUploadStatus('error')

      if (error instanceof TypeError) {
        setUploadMessage(
          'Cannot connect to the backend. Make sure FastAPI is running at http://127.0.0.1:8000.'
        )
      } else {
        setUploadMessage(error.message || 'Something went wrong during upload.')
      }

    } finally {
      setIsUploading(false)
      setIsAnalyzing(false)
    }
  }

  async function analyse(storedFilename){
    setIsUploading(true)
    setActiveId(storedFilename)
    try{
      // Extract report data, then run consolidated financial analysis.
      setIsAnalyzing(true)
      setUploadStatus('uploading')
      setUploadMessage('Reading statements and checking financial data…')

      let analysisResponse = await fetch(
        `${API_BASE_URL}/api/reports/${encodeURIComponent(storedFilename)}/analysis?statement_scope=consolidated`,
        { method: 'POST' }
      )
      if (analysisResponse.status === 422) {
        analysisResponse = await fetch(API_BASE_URL+'/api/reports/'+encodeURIComponent(storedFilename)+'/analysis?statement_scope=standalone', {method:'POST'})
      }
      const analysis = await analysisResponse.json().catch(() => ({}))
      if (!analysisResponse.ok || !analysis.success) {
        throw new Error(analysisResponse.status===422 ? 'PDF saved. No comparable statement pair was found. You can still search the report in AI Financial Analyst. Scans may require OCR.' : analysis.detail || analysis.message || 'Financial analysis failed.')
      }

      setUploadedReports(old => old.map(r => r.storedFilename === storedFilename ? { ...r, analysis } : r))
      setUploadStatus('success')
      const missingCount = (analysis.data_quality?.missing_metrics || []).length
      setUploadMessage(
        missingCount > 0
          ? `Analysis completed. ${missingCount} standard metric(s) were not available; review Data Coverage before interpreting the results.`
          : 'Annual report analysed. Open Risk Intelligence for the automatic history check.'
      )

    }catch(err){
      setUploadStatus('error')
      setUploadMessage(err.message)
    }finally{setIsUploading(false);setIsAnalyzing(false)}
  }

  const formatCrore = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
    const meta = analysisData?.comparison_compatibility
    return `${meta?.currency === 'inr' ? '₹' : (meta?.currency?.toUpperCase() || '') + ' '}${Number(value).toLocaleString('en-IN')} ${meta?.reporting_unit === 'crore' ? 'Cr' : meta?.reporting_unit || ''}`
  }

  const indicators = analysisData?.indicators
  const riskChecks = analysisData?.risk_checks || []
  const dataQuality = analysisData?.data_quality || {}
  const currentCoverage = dataQuality.metric_coverage?.current_year
  const previousCoverage = dataQuality.metric_coverage?.previous_year
  const missingMetrics = dataQuality.missing_metrics || []
  const assessed = (analysisData?.risk_summary?.normal || 0) + (analysisData?.risk_summary?.warnings || 0)
  const reported = analysisData?.reported_ratios || {}
  function sourceLinks(year, key) {
    const ref = year.sources?.[key]
    if (!ref || !active?.pdfUrl) return null
    return <small style={{display:'block',fontSize:12}}>
      {(ref.source_pages || [ref.page_number]).filter(Boolean).map(p =>
        <a key={p} title={ref.label} target="_blank" rel="noreferrer" href={active.pdfUrl+'#page='+p}> p. {p} </a>)}
    </small>
  }
  return (
    <div className="app-container">

      {sidebarOpen && <button className="shade" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}
      {/* Sidebar */}
      <aside className={`sidebar ${sidebarOpen ? '' : 'sidebar-closed'}`}>

        <div className="brand">
          <div className="brand-icon">
            <ChartNoAxesCombined size={23} />
          </div>

          <div>
            <h2>
              FinScope <span>AI</span>
            </h2>
            <p>FINANCIAL INTELLIGENCE</p>
          </div>
        </div>

        <div className="nav-section">
          <p className="nav-heading">WORKSPACE</p>

          {navigation.map((item) => {
            const Icon = item.icon

            return (
              <button
                key={item.name}
                className={`nav-item ${
                  activePage === item.name ? 'active' : ''
                }`}
                onClick={() => {setActivePage(item.name); if(window.innerWidth <= 870) setSidebarOpen(false)}}
              >
                <Icon size={19} />
                <span>{item.name}</span>
              </button>
            )
          })}
        </div>

        <div className="sidebar-bottom">

          <button
            className={activePage==='Reports'?'nav-item active':'nav-item'}
            onClick={() => {setActivePage('Reports'); if(window.innerWidth <= 870) setSidebarOpen(false)}}
          >
            <FileText size={19} />
            <span>Reports</span>
          </button>

          <div className="profile">
            <div className="avatar">FA</div>

            <div>
              <strong>Financial Analyst</strong>
              <p>Workspace</p>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="main-content">

        {/* Top Navigation */}
        <header className="topbar">

          <button
            aria-label="Toggle navigation" className="icon-button"
            aria-expanded={sidebarOpen} onClick={() => setSidebarOpen(!sidebarOpen)}
          >
            <Menu size={20} />
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> {activePage}
          </div>

          <div className="topbar-actions">
            {active && <select aria-label="Active company report" value={activeId} disabled={isUploading || restoring} onChange={e => select(e.target.value)}>
              {uploadedReports.map(r => <option key={r.storedFilename} value={r.storedFilename}>{r.company} · {r.analysis ? 'FY'+r.analysis.current_year.financial_year : r.filename}</option>)}
            </select>}
            <div className="top-avatar">FA</div>
          </div>
        </header>

        {/* Dashboard */}
        <div className="dashboard-content">

          {/* Welcome Section */}
          <section className="welcome-section">

            <div>
              <p className="eyebrow">{activePage==='Overview'?'Financial overview':'Research workspace'}</p>

              <h1>{activePage==='Overview' && active ? active.company : activePage}</h1>

              <p className="welcome-description">
                {analysisData ? 'FY'+analysisData.current_year.financial_year+' · '+analysisData.statement_scope+' · '+analysisData.currency+' '+analysisData.reporting_unit : active?.filename || 'Annual reports and financial analysis'}
              </p>
            </div>

            {/* PDF Upload Controls */}
            <div className="upload-controls">
              {selectedFile && <input maxLength={100} aria-label="Company name" placeholder="Company name" value={company} onChange={e => setCompany(e.target.value)} />}

              <input
                type="file"
                accept=".pdf,application/pdf"
                ref={fileInputRef}
                onChange={handleFileChange}
                hidden
              />

              <button
                className="upload-button"
                onClick={handleUploadClick}
                disabled={isUploading || restoring || !!libraryError}
              >
                <Plus size={18} />
                Select Annual Report
              </button>

              {selectedFile && (
                <button
                  className="upload-button"
                  onClick={handleUpload}
                  disabled={isUploading || restoring}
                >
                  {isUploading ? (
                    <LoaderCircle size={18} className="spin-icon" />
                  ) : (
                    <Upload size={18} />
                  )}

                  {isAnalyzing ? 'Analyzing…' : isUploading ? 'Uploading…' : 'Upload PDF'}
                </button>
              )}

            </div>

          </section>

          {libraryError&&<div role="alert" className="upload-status error">{libraryError}<button className="plain" onClick={()=>window.location.reload()}>Reload</button></div>}
          {/* Upload Status */}
          {uploadMessage && (
            <div role="status" className={`upload-status ${uploadStatus}`}>

              {uploadStatus === 'success' ? (
                <CheckCircle size={21} />
              ) : uploadStatus === 'error' ? (
                <XCircle size={21} />
              ) : uploadStatus === 'uploading' ? (
                <LoaderCircle size={21} className="spin-icon" />
              ) : (
                <FileText size={21} />
              )}

              <div>
                <strong>
                  {selectedFile?.name ||
                    (uploadStatus === 'success'
                      ? 'Upload complete'
                      : uploadStatus === 'error'
                        ? 'Attention needed'
                        : isUploading ? 'Processing report' : 'Selected report')}
                </strong>

                <p>{uploadMessage}</p>
              </div>

            </div>
          )}

          <div hidden={activePage !== 'AI Financial Analyst'}>
            <Analyst apiBase={API_BASE_URL} reports={uploadedReports} current={activeId} />
          </div>

          <div className="ah-wrap" hidden={activePage !== 'Risk Intelligence'}>
             {analysisData?.statement_scope==='standalone' ? <section className="panel"><h2>Standalone financial statements</h2><p>Automatic history requires consolidated statements. Use the optional manual entry for a consistent standalone series.</p></section> : <AutomaticHistory key={activeId} api={API_BASE_URL} active={active} reports={uploadedReports} onResult={setHistory} />}
            {activePage === 'Risk Intelligence' && active && <>
              <details><summary>Optional · enter figures or import a CSV</summary>
                <History key={JSON.stringify(uploadedReports.map(r=>[r.company,r.analysis?.filename]))+activeId} active={active} reports={uploadedReports} api={API_BASE_URL} />
              </details>
            </>}
          </div>

          {/* Overview Page */}
          {activePage === 'Overview' ? (

            <>

              <Dashboard key={activeId} active={active} reports={uploadedReports} go={setActivePage} open={open} format={formatCrore} history={history?.id===activeId?history.data:null} loading={restoring||isUploading} older={older}/>
            </>
          ) : activePage === 'Financial Analysis' ? (

            <section style={{ display: 'grid', gap: '22px' }}>
              {!analysisData ? (
                <section className="panel page-placeholder">
                  <div className="risk-icon"><Activity size={28} /></div>
                  <h3>Financial Analysis</h3>
                  <p>Upload an annual report to calculate and view financial indicators.</p>
                </section>
              ) : (
                <>
                  <section className="panel reports-panel">
                    <div className="panel-heading">
                      <div>
                        <h3>Data Coverage</h3>
                        <p>How much of the standard financial data was available in this report</p>
                      </div>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '14px' }}>
                      <div style={{ background: '#f8fafc', borderRadius: '10px', padding: '16px' }}>
                        <p style={{ margin: '0 0 8px', color: '#7b8493', fontSize: '13px' }}>Previous year</p>
                        <strong style={{ fontSize: '21px' }}>{previousCoverage ? `${previousCoverage.available} / ${previousCoverage.total}` : 'Not reported'}</strong>
                      </div>
                      <div style={{ background: '#f8fafc', borderRadius: '10px', padding: '16px' }}>
                        <p style={{ margin: '0 0 8px', color: '#7b8493', fontSize: '13px' }}>Current year</p>
                        <strong style={{ fontSize: '21px' }}>{currentCoverage ? `${currentCoverage.available} / ${currentCoverage.total}` : 'Not reported'}</strong>
                      </div>
                      <div style={{ background: '#f8fafc', borderRadius: '10px', padding: '16px' }}>
                        <p style={{ margin: '0 0 8px', color: '#7b8493', fontSize: '13px' }}>Standard metrics unavailable</p>
                        <strong style={{ fontSize: '21px' }}>{missingMetrics.length}</strong>
                      </div>
                    </div>
                    {missingMetrics.length > 0 && (
                      <p style={{ marginTop: '14px', color: '#7b8493', fontSize: '13px' }}>
                        Missing statement amounts: {missingMetrics.map((metric) => metric.replaceAll('_', ' ')).join(', ')}. Published ratios may still be available below. Missing amounts stay blank. Some metrics may not apply to certain industries, such as current assets/current liabilities for banks.
                      </p>
                    )}
                  </section>

                  <section className="metrics-grid">
                    {[
                      { title: 'Revenue Growth', value: indicators?.revenue_growth, suffix: '%' },
                      { title: 'Net Profit Margin', value: indicators?.net_profit_margin, suffix: '%' },
                      { title: 'Operating Profit Margin', value: indicators?.operating_profit_margin ?? reported.operating_profit_margin?.current, note: reported.operating_profit_margin, suffix: '%' },
                      { title: 'Current Ratio', value: indicators?.current_ratio, suffix: 'x' },
                      { title: 'Debt-to-Equity', value: indicators?.debt_to_equity_ratio ?? reported.debt_to_equity_ratio?.current, note: reported.debt_to_equity_ratio, suffix: 'x' },
                      { title: 'Operating Cash Flow Ratio', value: indicators?.operating_cash_flow_ratio, suffix: 'x' },
                    ].map((item) => (
                      <div className="metric-card" key={item.title}>
                        <div className="metric-top"><span>{item.title}</span><div className="metric-icon"><Activity size={19} /></div></div>
                        <h2>{item.value == null ? '—' : `${item.value}${item.suffix}`}</h2>
                        <p className="metric-change">{item.value == null ? 'Insufficient evidence' : item.note ? <a href={active.pdfUrl+'#page='+item.note.page_number} target="_blank" rel="noreferrer">Report lists {item.note.current}{item.suffix} · p. {item.note.page_number}</a> : 'Calculated from uploaded report'}</p>
                      </div>
                    ))}
                  </section>

                  <section className="panel reports-panel">
                    <div className="panel-heading">
                      <div><h3>Financial Statement Comparison</h3><p>{analysisData.statement_scope} figures · {analysisData.currency} · {analysisData.reporting_unit}</p></div>
                    </div>
                    <div style={{ overflowX: 'auto' }}>
                      <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '520px', textAlign: 'left' }}>
                        <thead><tr style={{ borderBottom: '1px solid #e5e7eb' }}>
                          <th style={{ padding: '13px 10px' }}>Metric</th>
                          <th style={{ padding: '13px 10px', textAlign: 'right' }}>FY{analysisData.previous_year.financial_year}</th>
                          <th style={{ padding: '13px 10px', textAlign: 'right' }}>FY{analysisData.current_year.financial_year}</th>
                        </tr></thead>
                        <tbody>
                          {[
                            ['Revenue', 'revenue'], ['Net Profit', 'net_profit'], ['Operating Profit', 'operating_profit'],
                            ...[['Total Assets','total_assets'],['Total Equity','total_equity'],['Profit attributable to owners','profit_attributable_to_shareholders']].filter(([,k]) => analysisData.current_year.financial_data[k]!=null || analysisData.previous_year.financial_data[k]!=null),
                            ['Current Assets', 'current_assets'], ['Current Liabilities', 'current_liabilities'],
                            [analysisData.current_year.sources?.total_debt?.label?.includes('excludes separate lease') ? 'Borrowings (excluding separate leases)' : 'Total Debt', 'total_debt'], ["Shareholders’ Equity", 'shareholders_equity'], ['Operating Cash Flow', 'operating_cash_flow'],
                          ].map(([label, key]) => (
                            <tr key={key} style={{ borderBottom: '1px solid #eef0f3' }}>
                              <td style={{ padding: '13px 10px', fontWeight: 600 }}>{label}</td>
                              <td style={{ padding: '13px 10px', textAlign: 'right' }}>{formatCrore(analysisData.previous_year.financial_data?.[key])}{sourceLinks(analysisData.previous_year, key)}</td>
                              <td style={{ padding: '13px 10px', textAlign: 'right' }}>{formatCrore(analysisData.current_year.financial_data?.[key])}{sourceLinks(analysisData.current_year, key)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {Object.entries(analysisData.current_year.sources || {}).some(([,r])=>r.source==='physical_layout') &&
                        <details style={{marginTop:14,fontSize:14}}><summary>How these figures were extracted</summary>
                          {Object.entries(analysisData.current_year.sources).filter(([,r])=>r.source==='physical_layout').map(([k,r])=>
                            <p key={k} style={{marginTop:9}}><b>{k.replaceAll('_',' ')}</b> · {r.label} · {r.confidence_reason}</p>)}
                        </details>}
                    </div>
                  </section>

                  <section className="panel reports-panel">
                    <div className="panel-heading"><div><h3>How to read these indicators</h3><p>Definitions of the calculated financial ratios</p></div></div>
                    <div style={{ display: 'grid', gap: '12px' }}>
                      <p><strong>Revenue growth:</strong> Year-on-year change in revenue.</p>
                      <p><strong>Net profit margin:</strong> Net profit divided by revenue, multiplied by 100.</p>
                      <p><strong>Operating profit margin:</strong> Operating profit divided by revenue, multiplied by 100.</p>
                      <p><strong>Current ratio:</strong> Current assets divided by current liabilities.</p>
                      <p><strong>Debt-to-equity:</strong> Total debt divided by shareholders’ equity.</p>
                      <p><strong>Operating cash flow ratio:</strong> Operating cash flow divided by current liabilities.</p>
                    </div>
                    <p style={{ marginTop: '16px', color: '#7b8493', fontSize: '13px' }}>A dash means the required source value was not available to the extractor; it does not mean zero. Extracted values should be checked against the cited report pages before relying on them.</p>
                  </section>
                </>
              )}
            </section>

          ) : activePage === 'Risk Intelligence' ? (active && (

            <section style={{ display: 'grid', gap: '22px' }}>
              <h2 style={{fontSize:19,margin:0}}>Current report · rule-based checks</h2>
              {!analysisData ? (
                <section className="panel page-placeholder">
                  <div className="risk-icon"><ShieldAlert size={28} /></div>
                  <h3>Risk Intelligence</h3>
                  <p>{isAnalyzing ? 'Reading the current financial statements…' : 'Current-year checks require two compatible financial statement years.'}</p>
                </section>
              ) : (
                <>
                  <section className="metrics-grid">
                    <div className="metric-card">
                      <div className="metric-top"><span>Warnings</span><div className="metric-icon"><ShieldAlert size={19} /></div></div>
                      <h2>{assessed ? analysisData.risk_summary?.warnings : '—'}</h2>
                      <p className="metric-change">Risk checks requiring attention</p>
                    </div>
                    <div className="metric-card">
                      <div className="metric-top"><span>Normal Checks</span><div className="metric-icon"><CheckCircle size={19} /></div></div>
                      <h2>{analysisData.risk_summary?.normal ?? 0}</h2>
                      <p className="metric-change">No issue detected by these checks</p>
                    </div>
                    <div className="metric-card">
                      <div className="metric-top"><span>Insufficient Data</span><div className="metric-icon"><FileText size={19} /></div></div>
                      <h2>{analysisData.risk_summary?.insufficient_data ?? 0}</h2>
                      <p className="metric-change">More financial data required</p>
                    </div>
                  </section>

                  <section className="panel reports-panel">
                    <div className="panel-heading">
                      <div><h3>Financial Risk Assessment</h3><p>Rule-based checks from the {analysisData.statement_scope} financial statements · FY{analysisData.current_year?.financial_year}</p></div>
                    </div>
                    <div style={{ display: 'grid', gap: '14px' }}>
                      {riskChecks.map((risk) => {
                        const status = String(risk.status || 'insufficient_data').toLowerCase()
                        const statusLabel = status === 'normal' ? 'Normal' : status === 'warning' ? 'Warning' : 'Insufficient data'
                        const statusColor = status === 'normal' ? '#15803d' : status === 'warning' ? '#b45309' : '#64748b'
                        const statusBackground = status === 'normal' ? '#ecfdf3' : status === 'warning' ? '#fff7ed' : '#f1f5f9'
                        return (
                          <div key={risk.risk} style={{ border: '1px solid #e7eaf0', borderRadius: '12px', padding: '18px', display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '18px', flexWrap: 'wrap' }}>
                            <div style={{ flex: '1 1 280px' }}>
                              <h4 style={{ margin: '0 0 8px' }}>{risk.risk}</h4>
                              <p style={{ margin: 0, color: '#7b8493', lineHeight: 1.5 }}>{risk.observation}</p>
                            </div>
                            <span style={{ color: statusColor, background: statusBackground, borderRadius: '20px', padding: '6px 12px', fontSize: '13px', fontWeight: 700, whiteSpace: 'nowrap' }}>{statusLabel}</span>
                          </div>
                        )
                      })}
                    </div>
                  </section>

                  <section className="panel reports-panel">
                    <div className="panel-heading"><div><h3>Key supporting figures</h3><p>Current-year values used by the risk checks · FY{analysisData.current_year?.financial_year}</p></div></div>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '14px' }}>
                      {[
                        ['Revenue', 'revenue'], ['Net Profit', 'net_profit'], ['Current Assets', 'current_assets'],
                        ['Current Liabilities', 'current_liabilities'], [analysisData.current_year.sources?.total_debt?.label?.includes('excludes separate lease') ? 'Borrowings (excluding separate leases)' : 'Total Debt', 'total_debt'], ['Operating Cash Flow', 'operating_cash_flow'],
                      ].map(([label, key]) => (
                        <div key={key} style={{ background: '#f8fafc', borderRadius: '10px', padding: '16px' }}>
                          <p style={{ margin: '0 0 8px', color: '#7b8493', fontSize: '13px' }}>{label}</p>
                          <strong style={{ fontSize: '18px' }}>{formatCrore(analysisData.current_year?.financial_data?.[key])}</strong>
                        </div>
                      ))}
                    </div>
                    <p style={{ marginTop: '16px', color: '#7b8493', fontSize: '13px' }}>These are rule-based screening signals, not an investment recommendation or a definitive assessment of financial health. Extracted figures are currently marked unverified and should be checked against the cited report pages.</p>
                  </section>
                </>
              )}
            </section>

          )) : activePage === 'Company Comparison' ? (
            <Comparison reports={uploadedReports} />
          ) : activePage === 'RAG Evaluation' ? (
            <Evaluation key={activeId} active={active} api={API_BASE_URL} />
          ) : activePage === 'Reports' ? (
            <Shelf api={API_BASE_URL} reports={uploadedReports} open={open} older={older} save={save} run={analyse} busy={isUploading||restoring} />
          ) : null}

          <footer>
            FinScope AI <span>•</span> Financial intelligence platform
          </footer>

        </div>
      </main>
    </div>
  )
}

export default App