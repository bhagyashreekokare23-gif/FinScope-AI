
import json
import re
from pathlib import Path

import numpy as np



# Project-level vector storage directory
PROJECT_ROOT = Path(__file__).resolve().parents[2].parent
VECTOR_STORE_DIR = PROJECT_ROOT / "vector_store"

VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)

# Embedding model
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

_embedding_model = None


def get_embedding_model():
    """Load the embedding model only when needed."""

    global _embedding_model

    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer(MODEL_NAME)

    return _embedding_model


def create_chunks(pages, chunk_size=1000, overlap=150):
    """
    Split page-wise extracted text into overlapping chunks.
    Each chunk retains its original PDF page number.
    """

    chunks = []

    for page in pages:

        page_number = page["page_number"]
        text = page.get("text", "").strip()

        if not text:
            continue

        start = 0

        while start < len(text):

            end = min(start + chunk_size, len(text))
            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append({
                    "chunk_id": len(chunks),
                    "page_number": page_number,
                    "text": chunk_text
                })

            if end == len(text):
                break

            start = end - overlap

    return chunks


def get_report_directory(stored_filename):
    """Get a separate vector-store directory for each report."""

    safe_name = Path(stored_filename).name

    if safe_name != stored_filename or not safe_name.lower().endswith(".pdf"):
        raise ValueError("Invalid report filename.")

    report_id = Path(safe_name).stem

    report_directory = VECTOR_STORE_DIR / report_id
    report_directory.mkdir(parents=True, exist_ok=True)

    return report_directory


def tokenize(text):
    """Basic tokenization for BM25."""

    return re.findall(r"\b\w+\b", text.lower())


def build_report_index(stored_filename, pages):
    """
    Build and persist:
    1. Sentence Transformer embeddings
    2. FAISS vector index
    3. Chunk metadata for page references
    """

    if not pages:
        raise ValueError("No extracted page text was provided.")

    chunks = create_chunks(pages)

    if not chunks:
        raise ValueError("No text chunks could be created from this report.")

    model = get_embedding_model()

    texts = [chunk["text"] for chunk in chunks]

    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    embeddings = np.asarray(embeddings, dtype="float32")

    dimension = embeddings.shape[1]

    # Inner product with normalized embeddings = cosine similarity
    import faiss
    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings)

    report_directory = get_report_directory(stored_filename)

    faiss.write_index(
        index,
        str(report_directory / "index.faiss")
    )

    with open(report_directory / "chunks.json", "w", encoding="utf-8") as file:
        json.dump(chunks, file, ensure_ascii=False, indent=2)

    return {
        "chunks_created": len(chunks),
        "embedding_dimension": dimension,
        "index_location": str(report_directory)
    }


def load_report_index(stored_filename):
    """Load the saved FAISS index and its chunk metadata."""

    report_directory = get_report_directory(stored_filename)

    index_path = report_directory / "index.faiss"
    chunks_path = report_directory / "chunks.json"

    if not index_path.exists() or not chunks_path.exists():
        raise FileNotFoundError(
            "Report index not found. Index the report before searching."
        )

    import faiss
    index = faiss.read_index(str(index_path))

    with open(chunks_path, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    if index.ntotal != len(chunks):
        raise ValueError("FAISS index and chunk metadata are inconsistent.")

    return index, chunks


def _promote_statement_evidence(query, chunks, scores):
    """Add direct statement evidence even when both retrievers missed it."""
    q = " ".join(query.lower().split())
    cash = re.search(
        r"\b(?:operating cash[- ]?flows?|ocf|cash(?: flows?)? "
        r"(?:(?:generated|provided|used) )?(?:from|by|in) (?:operating activities|operations))\b", q
    )
    profit = re.search(r"\b(net profit|net income|profit for the (?:year|period)|"
                       r"profit after tax|pat)\b", q)
    if not (cash or profit):
        return
    # Adjusted measures and more specific requests need different evidence.
    if re.search(r"\b(adjusted|excluding|before|exceptional|attributable|"
                 r"shareholders?|non-controlling|subsidiar\w*|segment\w*|"
                 r"acquisition\w*|quarter\w*|pro.?forma|average)\b", q):
        return
    if "standalone" in q and "consolidated" in q:
        return
    scope = "standalone" if "standalone" in q else "consolidated"
    years = set(re.findall(r"(?<!\d)20\d{2}\b", q))
    if len(years) > 2:
        return

    from .financial_extraction import detect_statement_scope, detect_statement_type

    pages = {}
    for i, chunk in enumerate(chunks):
        pages.setdefault(chunk["page_number"], []).append(i)

    row = re.compile(
        r"(?im)^[ \t]*(?:profit for the (?:year|period)|net profit|"
        r"net income|profit after tax)[ \t]*\r?\n\s*[(+\-₹$ ]*[\d,]+"
    )
    def has_cash_row(text):
        from .financial_extraction import identify_metric, parse_number
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        count = max(1, len(years))
        for pos, label in enumerate(lines):
            if identify_metric(label) != "operating_cash_flow":
                continue
            values = lines[pos + 1:pos + 1 + count]
            if len(values) == count and all(parse_number(v) is not None for v in values):
                return True
        return False

    for indices in pages.values():
        header = chunks[indices[0]]["text"]
        kind = detect_statement_type(header)
        if not ((cash and kind == "cash_flow") or (profit and kind == "profit_and_loss")):
            continue
        if detect_statement_scope(header) != scope:
            continue
        if years and not years.issubset(set(re.findall(r"\b20\d{2}\b", header))):
            continue
        for i in indices:
            text = chunks[i]["text"]
            match = has_cash_row(text) if kind == "cash_flow" else row.search(text)
            if match:
                # Maximum two-list RRF is 2/61. Only boost actual row evidence.
                scores[i] = scores.get(i, 0.0) + 0.08
                if i != indices[0]:
                    # Include column years and scope when the row is in a later chunk.
                    first = indices[0]
                    scores[first] = scores.get(first, 0.0) + 0.04
                if kind == "cash_flow":
                    break
                # Distinguish the group total from the amount due to shareholders.
                for j in indices:
                    if j != i and re.search(
                        r"(?i)profit for the year attributable to:\s*shareholders",
                        chunks[j]["text"],
                    ):
                        scores[j] = max(scores.get(j, 0.0), 0.037)
                        break
                break


# Query aliases map to statement type and exact row labels. Match totals,
# not headings such as "Non-current assets" or individual borrowings.
_STATEMENT_ROWS = {
    "deposits": (r"deposits?", "balance_sheet", r"(?:total )?deposits"),
    "advances": (r"advances?", "balance_sheet", r"(?:total )?(?:loans and )?advances"),
    "current_assets": (r"(?<!non-)(?<!non )current assets?", "balance_sheet",
                       r"(?:total )?current assets"),
    "current_liabilities": (r"(?<!non-)(?<!non )current liabilit(?:ies|y)", "balance_sheet",
                            r"(?:total )?current liabilities"),
    "total_assets": (r"total assets", "balance_sheet", r"total assets"),
    "total_equity": (r"total equity", "balance_sheet", r"total equity"),
    "owners_equity": (r"shareholders?['’]? equity", "balance_sheet",
                      r"(?:total )?shareholders?['’]? equity|equity attributable to (?:shareholders|owners)(?: of the company)?"),
    "total_debt": (r"total (?:debt|borrowings)", "balance_sheet", r"total (?:debt|borrowings)"),
    "revenue": (r"revenue|net sales", "profit_and_loss",
                r"revenue(?: from operations| from contracts with customers)?|total revenue|net sales"),
    "expenses": (r"total expenses", "profit_and_loss", r"total expenses"),
    "operating_profit": (r"operating (?:profit|income)", "profit_and_loss",
                         r"operating (?:profit|income)|profit from operations"),
    "investing": (r"investing (?:activities|cash flows?)", "cash_flow",
                  r"net cash(?: flows?)? (?:used in|from|generated from|provided by) investing activities"),
    "financing": (r"financing (?:activities|cash flows?)", "cash_flow",
                  r"net cash(?: flows?)? (?:used in|from|generated from|provided by) financing activities"),
}

_RATIO_INPUTS = {
    "credit to deposit ratio": {"advances", "deposits"},
    "current ratio": {"current_assets", "current_liabilities"},
    "net profit margin": {"revenue"},  # Profit row is handled by the existing selector.
    "operating margin": {"operating_profit", "revenue"},
}


def _rank_statement_rows(query, chunks, scores):
    """Find requested rows across the whole index, keeping their column headers."""
    q = " ".join(query.lower().split())
    q = re.sub(r"\b(?:(?:credit|loans?)[\s‐‑–-]+(?:to[\s‐‑–-]+)?deposits?|c/?d)[\s‐‑–-]+ratio\b",
               "credit to deposit ratio", q)
    wanted = {name for name, (alias, _, _) in _STATEMENT_ROWS.items()
              if re.search(r"\b(?:" + alias + r")\b", q)}
    # Specific deposit products and movements are not balance-sheet totals.
    if re.search(r"\b(?:fixed|term|time|savings?|demand|retail|wholesale|average|"
                 r"non-performing|gross|domestic|overseas|casa|incremental)\b", q):
        wanted.difference_update({"advances", "deposits"})
        if "credit to deposit ratio" in q:
            return
    for phrase, inputs in _RATIO_INPUTS.items():
        if phrase in q:
            wanted.update(inputs)
    if not wanted or ("standalone" in q and "consolidated" in q):
        return
    if re.search(r"\b(?:quarter\w*|segment\w*|subsidiar\w*|acquisition\w*)\b", q):
        return

    from .financial_extraction import detect_statement_scope, detect_statement_type, parse_number

    scope = "standalone" if "standalone" in q else "consolidated"
    years = set(re.findall(r"(?<!\d)20\d{2}\b", q))
    if len(years) > 2:
        return
    pages = {}
    for i, chunk in enumerate(chunks):
        pages.setdefault(chunk["page_number"], []).append(i)

    for indices in pages.values():
        first = indices[0]
        header = chunks[first]["text"]
        page_scope = detect_statement_scope(header)
        if page_scope != scope:
            # Apply explicit scope to every chunk on the page, including notes.
            if page_scope != "not_identified" and scope in q:
                for i in indices:
                    scores.pop(i, None)
            continue
        kind = detect_statement_type(header)
        if kind == "notes_or_other":
            continue
        if not years.issubset(set(re.findall(r"\b20\d{2}\b", header))):
            continue
        rules = {name: re.compile(label, re.I)
                 for name, (_, statement, label) in _STATEMENT_ROWS.items()
                 if name in wanted and statement == kind}
        if not rules:
            continue
        hits = {}
        for i in indices:
            lines = [s.strip() for s in chunks[i]["text"].splitlines() if s.strip()]
            for pos, label in enumerate(lines):
                for name, pattern in rules.items():
                    if name in hits or not pattern.fullmatch(label):
                        continue
                    values = lines[pos+1:pos+4]
                    if name in {"deposits", "advances"}:
                        # Require both annual balances. An intervening Schedule
                        # reference is a column identifier, never a balance.
                        if ("schedule" in header.lower() and values
                                and re.fullmatch(r"\d{1,2}[a-z]?", values[0], re.I)):
                            values = values[1:]
                        if len(values) >= 2 and all(
                                parse_number(v) is not None for v in values[:2]):
                            hits[name] = i
                        continue
                    # Revenue often has a separate note number before both years.
                    if name == "revenue" and len(values) == 3 and all(
                            parse_number(v) is not None for v in values):
                        values = values[1:]
                    count = max(1, len(years))
                    if len(values) >= count and all(
                            parse_number(v) is not None for v in values[:count]):
                        hits[name] = i
        if not hits:
            continue
        # A two-list RRF score cannot exceed 2/61. Row and header boosts
        # keep the primary statement ahead of incidental keyword matches.
        for i in set(hits.values()):
            scores[i] = scores.get(i, 0.0) + 0.08
        if first not in hits.values():
            scores[first] = scores.get(first, 0.0) + 0.04

        # A complete direct ratio request needs no unrelated note or chart.
        direct_ratio = any(
            phrase in q and wanted == _RATIO_INPUTS[phrase]
            for phrase in ("current ratio", "credit to deposit ratio")
        )
        if (direct_ratio
                and wanted.issubset(hits)
                and not re.search(r"\b(?:profit|cash|quick|debt|other|industry|why|drivers|benchmark|reported|regulatory|notes)\b", q)):
            keep = set(hits.values()) | {first}
            for i in list(scores):
                if i not in keep:
                    del scores[i]
            return


def _focus_reported_profit(query, chunks, scores):
    """Prefer a complete, explicitly scoped profit row for direct comparisons."""
    from .financial_extraction import detect_statement_scope, detect_statement_type, parse_number

    q = " ".join(query.lower().split())
    if not re.search(r"\b(net profit|net income|profit after tax|pat)\b", q):
        return
    group = bool(re.search(r"\battributable to (?:the )?group\b", q))
    standalone = "standalone" in q
    if standalone and ("consolidated" in q or group):
        return
    if not (standalone or group or "consolidated" in q):
        return
    if "attributable" in q and not group:
        return
    if re.search(r"\b(adjusted|excluding|before|exceptional|minority|non-controlling|"
                 r"shareholders?|segment\w*|acquisition\w*|quarter\w*|forecast\w*|"
                 r"margin|revenue|income tax|cash|assets|equity|deposits|advances|"
                 r"dividend\w*|eps|ratio|why|drivers?|reasons?|per share)\b", q):
        return
    years = set(re.findall(r"(?<!\d)20\d{2}\b", q))
    if len(years) > 2:
        return
    scope = "standalone" if standalone else "consolidated"
    # Match the full line, never a carry-forward balance or a pre-minority subtotal.
    label = re.compile(
        r"(?:standalone )?net profit for the (?:year|period)" if standalone else
        r"(?:consolidated )?net profit for the (?:year|period) attributable to (?:the )?group",
        re.I,
    )
    pages = {}
    for i, chunk in enumerate(chunks):
        pages.setdefault(chunk["page_number"], []).append(i)
    matches = []
    for indices in pages.values():
        first = indices[0]
        header = chunks[first]["text"]
        if detect_statement_type(header) != "profit_and_loss":
            continue
        if detect_statement_scope(header) != scope:
            continue
        if not years.issubset(set(re.findall(r"\b20\d{2}\b", header))):
            continue
        for i in indices:
            lines = [" ".join(s.split()) for s in chunks[i]["text"].splitlines() if s.strip()]
            if any(label.fullmatch(line) and all(parse_number(v) is not None
                    for v in lines[pos+1:pos+3]) for pos, line in enumerate(lines[:-2])):
                matches.append((first, i))
                break
    if len(matches) == 1:
        first, row = matches[0]
        # top_k is a maximum. Avoid filling unused slots with conflicting summaries.
        scores.clear()
        scores[row] = 0.08
        if first != row:
            scores[first] = 0.04


def _risk_overview(query, chunks, top_k):
    """Recover risk/mitigation table entries for broad company risk questions."""
    q = " ".join(query.lower().split()).rstrip(" ?.!")
    if not re.fullmatch(
        r"(?:(?:what(?: are| were)?|list|summari[sz]e|describe|identify|explain) )?"
        r"(?:the )?(?:(?:main|key|principal|major|top|significant|material|biggest) )?"
        r"(?:(?:business|enterprise|corporate|strategic and operational) )?risks"
        r"(?: (?:faced by|facing|for|of|to) (?:the )?[\w.&'-]+(?: [\w.&'-]+){0,3}"
        r"| (?:does|did) (?:the )?[\w.&'-]+ (?:face|discuss|report))?", q
    ) or re.search(r"\b(?:fy\s*\d+|20\d{2}|from|during|in|due|related|and|if|under|by 20\d\d)\b", q):
        return []

    # The same heading can appear in two overlapping chunks. Keep the most
    # complete copy on each page and omit opportunity-only rows.
    marker = re.compile(
        r"\(R(?:\s*&\s*O)?\)\s*Impact On:\s*Financial implications[^\n]*"
        r"\s+Risk:?\s+Mitigation:?\s+", re.I
    )
    pages = {}
    for chunk in chunks:
        text = chunk["text"]
        for match in marker.finditer(text):
            before = text[:match.start()].rstrip().splitlines()
            if not before:
                continue
            title = before[-1].strip()
            if len(before) > 1 and title[:1].islower():
                title = before[-2].strip() + " " + title
            if not title or len(title) > 160:
                continue
            body = text[match.end():match.end()+480].strip()
            if len(body) < 40:
                continue
            rows = pages.setdefault(chunk["page_number"], {})
            key = title.lower()
            if key not in rows or len(body) > len(rows[key][1]):
                rows[key] = (title, body, chunk["chunk_id"])
    if len(pages) < 2:
        return []
    results = []
    for page, rows in sorted(pages.items()):
        entries = list(rows.values())[:4]
        results.append({
            "page_number": page, "chunk_id": entries[0][2],
            "chunk_ids": [r[2] for r in entries],
            "risk_headings": [r[0] for r in entries],
            "text": "\n\n".join(f"{title}\n{body}" for title, body, _ in entries),
            "retrieval_method": "risk_table",
        })
    return results[:top_k]


def hybrid_search(stored_filename, query, top_k=5, *, full_risk_table=False):
    """
    Search report chunks using FAISS and BM25.

    Reciprocal Rank Fusion combines the rankings from
    semantic and keyword search.
    """

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    index, chunks = load_report_index(stored_filename)

    if not chunks:
        return []

    # An overview spans the entire table. Ordinary search still obeys top_k.
    overview = _risk_overview(query, chunks, None if full_risk_table else top_k)
    if overview:
        return overview

    model = get_embedding_model()

    query_embedding = model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    query_embedding = np.asarray(
        query_embedding,
        dtype="float32"
    )

    # FAISS semantic search
    semantic_scores, semantic_indices = index.search(
        query_embedding,
        min(top_k, len(chunks))
    )

    semantic_ranking = [
        int(idx)
        for idx in semantic_indices[0]
        if idx >= 0
    ]

    # BM25 keyword search
    tokenized_chunks = [
        tokenize(chunk["text"])
        for chunk in chunks
    ]

    from rank_bm25 import BM25Okapi
    bm25 = BM25Okapi(tokenized_chunks)

    keyword_scores = bm25.get_scores(tokenize(query))

    keyword_ranking = sorted(
        range(len(chunks)),
        key=lambda idx: keyword_scores[idx],
        reverse=True
    )[:top_k]

    # Reciprocal Rank Fusion
    rrf_scores = {}
    rrf_constant = 60

    for ranking in (semantic_ranking, keyword_ranking):

        for rank, chunk_index in enumerate(ranking, start=1):

            rrf_scores[chunk_index] = (
                rrf_scores.get(chunk_index, 0)
                + 1 / (rrf_constant + rank)
            )

    _promote_statement_evidence(query, chunks, rrf_scores)

    _rank_statement_rows(query, chunks, rrf_scores)

    _focus_reported_profit(query, chunks, rrf_scores)

    combined_ranking = sorted(
        rrf_scores,
        key=rrf_scores.get,
        reverse=True
    )[:top_k]

    results = []

    for chunk_index in combined_ranking:

        chunk = chunks[chunk_index]

        results.append({
            "chunk_id": chunk["chunk_id"],
            "page_number": chunk["page_number"],
            "text": chunk["text"],
            "retrieval_score": round(
                rrf_scores[chunk_index],
                6
            )
        })

    return results
