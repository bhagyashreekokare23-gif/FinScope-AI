"""Check same-year group vs adjusted shareholder profit in Board's Report tables."""
import re

import pymupdf


def _row(text, label, column):
    number = r"(?:[0-9][0-9,]*|NA|-)"
    match = re.search(r"(?im)^" + label + r"\s*\n" +
                      r"\s+".join([f"({number})"] * 4) + r"(?=\s*\n|$)", text)
    if match:
        value = match.group(1 + column).replace(",", "")
        if value.isdigit():
            return int(value)
    return None


def _match(text, amounts, year):
    # Only support an explicit two-year standalone + two-year consolidated layout.
    if not re.search(r"Standalone\s+Consolidated", text, re.I) or not re.search(
            r"\bcrore\b", text[:300], re.I):
        return
    years = re.findall(r"\(FY\s*(20\d\d)\)", text[:500], re.I)
    if len(years) != 4 or years[:2] != years[2:] or len(set(years)) != 2:
        return
    if not re.search(r"Shareholders of the Company\s+-\s*Excluding exceptional items",text,re.I):
        return
    for col in (2, 3):
        if year and years[col] != year:
            continue
        group, adjusted, reported, minority = (
            _row(text, label, col) for label in (
                'Profit for the year', r'-\s*Excluding exceptional items',
                r'-\s*Reported', 'Non-controlling interests'))
        if None in (group, adjusted, reported, minority):
            continue
        if {group, adjusted} != amounts or group != reported + minority or adjusted <= reported:
            continue
        return years[col], group, adjusted, reported, minority


def reconcile_profit(path, question):
    """Return None for unsupported questions, formats or ambiguous matches."""
    q = question.lower()
    if not (re.search(r"\b(?:profit|income|pat)\b", q)
            and re.search(r"\b(?:why|reconcile|reconciliation|difference|different|differ|gap)\b", q)):
        return
    if re.search(r"\b(?:standalone|quarter\w*|forecast\w*|million|billion|lakh|growth|yoy)\b", q):
        return
    # Require two explicit rupee amounts. Never infer a financial year from an amount.
    amounts = {int(n.replace(',', '')) for n in re.findall(
        r"(?:₹|\binr\b|\brs\.?)\s*([0-9][0-9,]{0,18})(?![\d,]|\.\d)", q)}
    years = set(re.findall(r"\b(?:fy\s*)?(20\d{2})\b", re.sub(
        r"(?:₹|\binr\b|\brs\.?)\s*[\d,]+", "", q)))
    if len(amounts) != 2 or len(years) > 1:
        return
    matches = []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            text = page.get_text()
            if "excluding exceptional items" not in text.lower():
                continue
            result = _match(text, amounts, next(iter(years), None))
            if result:
                matches.append((page.number + 1, result))
    if len(matches) != 1:
        return
    page, (year, group, adjusted, reported, minority) = matches[0]
    cite = f"[Page {page}]"
    answer = (
        f"FY{year} consolidated profit was ₹{group:,} crore. The ₹{adjusted:,} crore figure "
        f"is profit attributable to the company’s shareholders excluding exceptional items. {cite}\n\n"
        f"- Subtract ₹{minority:,} crore attributable to non-controlling interests. "
        f"Reported shareholder profit was ₹{reported:,} crore. {cite}\n"
        f"- Excluding exceptional items increases shareholder profit by ₹{adjusted-reported:,} crore "
        f"after tax (calculated). {cite}\n\n"
        f"Calculated difference between the two figures: ₹{adjusted-reported:,} crore "
        f"− ₹{minority:,} crore = ₹{adjusted-group:,} crore. {cite}"
    )
    return dict(success=True, question=question, answer=answer, sources=[{"page_number": page}],
                answer_method="verified_profit_table", retrieved_chunks=0)
