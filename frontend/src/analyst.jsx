import { useState } from 'react'
import './Analyst.css'

const prompts = [
  'What was the latest consolidated net profit?',
  'How did consolidated revenue change from the previous year?',
  'What risks does management discuss?',
]

async function post(url, payload) {
  const response = await fetch(url, {
    method: 'POST',
    ...(payload ? {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    } : {}),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok || !data.success) {
    const detail = typeof data.detail === 'string' ? data.detail : ''
    const error = new Error(response.status >= 500
      ? 'The server could not complete this request. Check the FastAPI terminal and try again.'
      : detail || 'The report request failed. Please try again.')
    error.needsIndex = response.status === 404 && detail.startsWith('Report index not found')
    throw error
  }
  return data
}

async function askReport(base, question, status) {
  const ask = () => post(base + '/ask', { question, top_k: /\brisks\b/i.test(question) ? 8 : 5 })
  try {
    return await ask()
  } catch (error) {
    if (!error.needsIndex) throw error
    status('Indexing this PDF for the first time. Large reports can take a few minutes…')
    await post(base + '/index')
    status('Reading the indexed report…')
    return ask()
  }
}

// Render common answer formatting as React text nodes, never raw HTML.
function AnswerText({ text, pages, pdfUrl }) {
  function inline(line) {
    return line.split(/(\*\*[^*]+\*\*|\*[^*]+\*|\[Page\s+\d+\])/gi).map((part, i) => {
      const tag = part.match(/^\[Page\s+(\d+)\]$/i)
      if (tag && pages.includes(Number(tag[1]))) {
        return <a key={i} href={pdfUrl + '#page=' + tag[1]} target="_blank" rel="noopener noreferrer">{part}</a>
      }
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4)
        return <strong key={i}>{inline(part.slice(2, -2))}</strong>
      if (part.startsWith('*') && part.endsWith('*') && part.length > 2)
        return <em key={i}>{inline(part.slice(1, -1))}</em>
      return part
    })
  }

  const blocks = []
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim()
    if (!line) continue
    const bullet = line.match(/^[-*•]\s+(.+)/)
    if (bullet) {
      const indent = raw.length - raw.trimStart().length
      if (!blocks.at(-1)?.items) blocks.push({ items: [] })
      blocks.at(-1).items.push({ indent, content: bullet[1] })
    } else {
      blocks.push({ line: line.replace(/^#{1,6}\s+/, '') })
    }
  }
  return (
    <div className="fa-answer">
      {blocks.map((block, i) => block.items ? (
        <ul key={i}>
          {block.items.map(({ content, indent }, j) => (
            <li key={j} style={{ marginLeft: Math.min(indent * 6, 24) }}>{inline(content)}</li>
          ))}
        </ul>
      ) : <p key={i}>{inline(block.line)}</p>)}
    </div>
  )
}

function Response({ entry, pdfUrl }) {
  const pages = [...new Set((entry.sources || []).map(s => Number(s.page_number))
    .filter(n => Number.isInteger(n) && n > 0))]
  return (
    <article className="fa-entry">
      <p className="fa-question">{entry.question}</p>
      <strong>FinScope AI</strong> <small>{entry.method==='search_only'?' · Search excerpts':entry.method==='rag'?' · Report search':' · Report evidence'}</small>
      <AnswerText text={entry.answer} pages={pages} pdfUrl={pdfUrl} />
      {pages.length > 0 && (
        <div className="fa-pages">
          <span>Check the PDF</span>
          {pages.map(page => (
            <a key={page} href={pdfUrl + '#page=' + page} target="_blank" rel="noopener noreferrer">
              Page {page} ↗
            </a>
          ))}
        </div>
      )}
    </article>
  )
}

function Conversation({ apiBase, report }) {
  const [draft, setDraft] = useState('')
  const cache = 'finscope.chat.'+report.storedFilename
  const [entries, setEntries] = useState(()=>{
    try {const items=JSON.parse(sessionStorage.getItem(cache)||'[]');return Array.isArray(items)?items:[]}
    catch{return []}
  })
  function update(items){
    setEntries(items)
    try{sessionStorage.setItem(cache,JSON.stringify(items.slice(0,30)))}catch{ /* storage may be disabled */ }
  }
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    const question = draft.trim()
    if (busy || !question) return
    setError('')
    setBusy('Searching the report…')
    try {
      const base = apiBase + '/api/reports/' + encodeURIComponent(report.storedFilename)
      const data = await askReport(base, question, setBusy)
      if (!data.answer) throw new Error('The server returned an empty answer. Try again.')
      update([{ question, answer: data.answer, sources: data.sources,method:data.answer_method }, ...entries])
      setDraft('')
    } catch (err) {
      setError(err instanceof TypeError ? 'Cannot reach FastAPI. Check that the backend is running.' : err.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <>
      <form onSubmit={submit}>
        <div className="fa-prompts">
          {prompts.map(text => <button key={text} type="button" disabled={!!busy}
            onClick={() => setDraft(text)}>{text}</button>)}
        </div>
        <textarea aria-label="Question about selected report" rows={3} maxLength={2000}
          value={draft} disabled={!!busy} onChange={e => setDraft(e.target.value)}
          placeholder="Ask about a figure, a financial year or a business risk…" />
        <div className="fa-actions">
          <small>Each question stands alone. Include the year and metric when relevant.</small>
          <button type="submit" disabled={!!busy || !draft.trim()}>{busy ? 'Working…' : 'Ask report'}</button>
        </div>
        {busy && <p role="status">{busy}</p>}
        {error && <p role="alert">{error}</p>}
      </form>
      {entries.length>0 && <div className="spread"><strong>Conversation</strong><button type="button" disabled={!!busy} onClick={()=>update([])}>Clear conversation</button></div>}
      <div aria-live="polite">
        {entries.map((entry, i) => <Response key={entries.length - i} entry={entry} pdfUrl={report.pdfUrl} />)}
      </div>
    </>
  )
}

export default function Analyst({ apiBase, reports, current }) {
  return (
    <section className="panel fa-chat">
      <h2>Ask your annual report</h2>
      {!reports.length ? (
        <p>Use Select Annual Report above, then Upload PDF. You can ask questions here once the file is uploaded.</p>
      ) : (
        <>
          <p>Choose a suggested question or write your own. Answers link to the selected PDF.</p>
          {reports.map(r => (
            <div key={r.storedFilename} hidden={r.storedFilename !== current}>
              <Conversation apiBase={apiBase} report={r} />
            </div>
          ))}
          <small>The last 30 answers per report stay in this tab through refresh. Check the linked PDF pages.</small>
        </>
      )}
    </section>
  )
}
