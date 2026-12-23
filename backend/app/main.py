
import math
from uuid import uuid4
from pathlib import Path
from typing import Optional, Literal
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import library_routes
from app.auto_history import router as history_router
from app.research import router as research_router
from app.anomalies import router as anomaly_router
from app.config import REPORTS_DIR, MAX_UPLOAD_SIZE
from app.services.pdf_service import extract_pdf_text
from app.services.financial_extraction import extract_financial_metrics
from app.services.financial_analysis import analyze_financial_data


# ==========================================================
# 1. FASTAPI APPLICATION
# ==========================================================

app = FastAPI(
    title="FinScope AI API",
    description="Backend API for financial report analysis",
    version="1.1.0"
)

app.include_router(anomaly_router)
app.include_router(research_router)
app.include_router(history_router)
app.include_router(library_routes.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================================
# 2. COMMON FILE VALIDATION
# ==========================================================

def validate_stored_filename(stored_filename: str):

    if (
        Path(stored_filename).name != stored_filename
        or not stored_filename.lower().endswith(".pdf")
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid report filename."
        )

    pdf_path = REPORTS_DIR / stored_filename

    if not pdf_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Uploaded report not found."
        )

    return pdf_path


# ==========================================================
# 3. HEALTH CHECK
# ==========================================================

@app.get("/")
def home():

    return {
        "message": "FinScope AI backend is running!",
        "status": "healthy"
    }


# ==========================================================
# 4. UPLOAD ANNUAL REPORT
# ==========================================================

@app.post("/api/reports/upload")
async def upload_report(file: UploadFile = File(...), company: str = ""):

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )

    saved_path = REPORTS_DIR / f"{uuid4().hex}.pdf"

    total_size = 0
    first_bytes = b""

    try:

        with saved_path.open("wb") as output:

            while True:

                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                if not first_bytes:
                    first_bytes = chunk[:5]

                total_size += len(chunk)

                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="PDF exceeds the 100 MB upload limit."
                    )

                output.write(chunk)

        if not first_bytes.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid PDF."
            )

        library_routes.register(saved_path, file.filename, company)
        return {
            "success": True,
            "message": "Annual report uploaded successfully!",
            "original_filename": file.filename,
            "stored_filename": saved_path.name,
            "size_bytes": total_size,
            "size_mb": round(total_size / (1024 * 1024), 2)
        }

    except Exception:
        saved_path.unlink(missing_ok=True)
        raise

    finally:
        await file.close()


# ==========================================================
# 5. EXTRACT PDF TEXT
# ==========================================================

@app.post("/api/reports/{stored_filename}/extract")
def extract_report(stored_filename: str):

    pdf_path = validate_stored_filename(stored_filename)

    try:

        result = extract_pdf_text(pdf_path)

        return {
            "success": True,
            "message": "PDF text extracted successfully!",
            "filename": stored_filename,
            "total_pages": result["total_pages"],
            "pages_with_text": result["pages_with_text"],
            "pages": result["pages"]
        }

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"PDF extraction failed: {str(error)}"
        )


# ==========================================================
# 6. EXTRACT FINANCIAL METRICS
# ==========================================================

def get_financial_extraction(pdf_path):

    from app.services.evidence import report
    return report(Path(pdf_path))


@app.post("/api/reports/{stored_filename}/financial-data")
def extract_financial_data(stored_filename: str):

    pdf_path = validate_stored_filename(stored_filename)

    try:

        pdf_result, financial_result = get_financial_extraction(
            pdf_path
        )

        return {
            "success": True,
            "message": "Financial data extraction completed.",
            "filename": stored_filename,
            "total_pages": pdf_result["total_pages"],
            **financial_result
        }

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=f"Financial extraction failed: {str(error)}"
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Financial extraction failed: {str(error)}"
        )


# ==========================================================
# 7. FINANCIAL ANALYSIS REQUEST MODELS
# ==========================================================

class FinancialYearData(BaseModel):

    revenue: Optional[float] = None
    net_profit: Optional[float] = None
    operating_profit: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    total_debt: Optional[float] = None
    shareholders_equity: Optional[float] = None
    operating_cash_flow: Optional[float] = None
    total_assets: Optional[float] = None
    profit_attributable_to_shareholders: Optional[float] = None


class FinancialAnalysisRequest(BaseModel):

    current_year: FinancialYearData
    previous_year: FinancialYearData


# ==========================================================
# 8. MANUAL FINANCIAL ANALYSIS
# ==========================================================

@app.post("/api/financial-analysis/calculate")
def calculate_financial_analysis(request: FinancialAnalysisRequest):

    try:

        current = request.current_year.model_dump()
        previous = request.previous_year.model_dump()

        result = analyze_financial_data(
            current,
            previous
        )

        return {
            "success": True,
            "message": "Financial analysis completed successfully.",
            "current_year": current,
            "previous_year": previous,
            **result
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Financial analysis failed: {str(error)}"
        )


# ==========================================================
# 9. AUTOMATIC REPORT FINANCIAL ANALYSIS
# ==========================================================

FINANCIAL_FIELDS = {
    "revenue",
    "net_profit",
    "operating_profit",
    "current_assets",
    "current_liabilities",
    "total_debt",
    "shareholders_equity",
    "operating_cash_flow"
}


BANKING_FIELDS = {"advances", "deposits", "total_assets"}


def prepare_year_data(extracted_metrics, statement_scope):
    """
    Organize extracted metrics by financial year.

    Only records belonging to the requested statement
    scope are included.
    """

    compatible_groups, source_references = (
        prepare_compatible_year_data(
            extracted_metrics,
            statement_scope
        )
    )

    year_data = {}
    selected_sources = {}

    for financial_year, compatibility_groups in compatible_groups.items():
        first_compatibility_key = next(iter(compatibility_groups))
        year_data[financial_year] = compatibility_groups[
            first_compatibility_key
        ]
        selected_sources[financial_year] = source_references[
            financial_year
        ][first_compatibility_key]

    return year_data, selected_sources


def get_record_compatibility(record):
    """Return normalized currency and reporting-unit metadata."""

    currency = str(record.get("currency") or "unknown").strip().lower()
    reporting_unit = str(
        record.get("reporting_unit") or "unknown"
    ).strip().lower()

    try:
        reporting_multiplier = float(
            record.get("reporting_multiplier")
        )
    except (TypeError, ValueError):
        reporting_multiplier = None

    if (
        reporting_multiplier is not None
        and not math.isfinite(reporting_multiplier)
    ):
        reporting_multiplier = None

    return (
        currency,
        reporting_unit,
        reporting_multiplier
    )


def prepare_compatible_year_data(extracted_metrics, statement_scope):
    """
    Organize metrics by financial year and compatibility key.

    A compatibility key combines currency, reporting unit and reporting
    multiplier. Metrics from different keys are kept separate so they can
    never be used in the same calculation.
    """

    # Add banking fields only when this scope includes banking rows.
    scoped_metrics = {
        record.get("metric") for record in extracted_metrics
        if record.get("statement_scope") == statement_scope
    }
    fields = FINANCIAL_FIELDS.copy()
    fields.update(scoped_metrics & {"profit_attributable_to_shareholders", "total_equity"})
    if scoped_metrics.intersection({"deposits", "advances"}):
        fields.update(BANKING_FIELDS)
    elif "total_assets" in scoped_metrics:
        fields.add("total_assets")

    year_data = {}
    source_references = {}

    for record in extracted_metrics:

        if record.get("statement_scope") != statement_scope:
            continue

        metric = record.get("metric")
        financial_year = record.get("financial_year")

        if metric not in fields:
            continue

        if financial_year is None:
            continue

        try:
            financial_year = int(financial_year)
            value = float(record["value"])
        except (TypeError, ValueError, KeyError):
            continue

        compatibility_key = get_record_compatibility(record)

        if financial_year not in year_data:
            year_data[financial_year] = {}
            source_references[financial_year] = {}

        if compatibility_key not in year_data[financial_year]:
            year_data[financial_year][compatibility_key] = {
                field: None for field in fields
            }

            source_references[financial_year][compatibility_key] = {}

        # Do not silently replace an existing metric.
        if year_data[financial_year][compatibility_key][metric] is not None:
            continue

        year_data[financial_year][compatibility_key][metric] = value

        source_references[financial_year][compatibility_key][metric] = {
            "page_number": record.get("page_number"),
            "table_number": record.get("table_number"),
            "label": record.get("label"),
            "source_pages": record.get("source_pages", [record.get("page_number")]),
            "source": record.get("source"),
            "verified": record.get("verified", False),
            "confidence": record.get("confidence"),
            "confidence_reason": record.get("confidence_reason"),
            "validation_status": record.get("validation_status"),
            "warnings": record.get("warnings", []),
            "currency": record.get("currency"),
            "reporting_unit": record.get("reporting_unit"),
            "reporting_multiplier": record.get(
                "reporting_multiplier"
            )
        }

        for key in ("source_value", "source_reporting_unit", "source_reporting_multiplier"):
            if key in record:
                source_references[financial_year][compatibility_key][metric][key] = record[key]

    return year_data, source_references


def select_comparable_year_pair(year_data):
    """
    Select the latest two years that share a compatibility key.

    The latest pair is preferred. If it cannot be compared, earlier years
    are considered without mixing their currencies or reporting units.
    """

    available_years = sorted(year_data.keys(), reverse=True)

    for current_year_index, current_year in enumerate(available_years):
        current_groups = year_data[current_year]

        for previous_year in available_years[
            current_year_index + 1:
        ]:
            if current_year - previous_year != 1:
                continue
            previous_groups = year_data[previous_year]

            for compatibility_key in current_groups:
                if compatibility_key in previous_groups:
                    return (
                        previous_year,
                        current_year,
                        compatibility_key
                    )

    return None


def get_incompatible_records(
    extracted_metrics,
    statement_scope,
    selected_years,
    selected_compatibility_key
):
    """List records excluded from the selected comparable-year pair."""

    excluded_records = []

    for record in extracted_metrics:
        if record.get("statement_scope") != statement_scope:
            continue

        try:
            financial_year = int(record.get("financial_year"))
        except (TypeError, ValueError):
            continue

        if financial_year not in selected_years:
            continue

        if get_record_compatibility(record) == selected_compatibility_key:
            continue

        excluded_records.append({
            "financial_year": financial_year,
            "metric": record.get("metric"),
            "page_number": record.get("page_number"),
            "currency": record.get("currency"),
            "reporting_unit": record.get("reporting_unit"),
            "reporting_multiplier": record.get(
                "reporting_multiplier"
            )
        })

    return excluded_records


@app.post("/api/reports/{stored_filename}/analysis")
def analyze_uploaded_report(
    stored_filename: str,
    statement_scope: Literal["consolidated", "standalone"] = "consolidated"
):

    pdf_path = validate_stored_filename(stored_filename)

    try:

        # Step 1: Extract financial information from the PDF.
        pdf_info, financial_result = get_financial_extraction(pdf_path)

        extracted_metrics = financial_result.get(
            "extracted_metrics",
            []
        )

        if not extracted_metrics:
            raise HTTPException(
                status_code=422,
                detail="No financial metrics were extracted from this report."
            )

        # Step 2: Organize figures by scope, year and compatibility key.
        year_data, source_references = prepare_compatible_year_data(
            extracted_metrics,
            statement_scope
        )

        # Step 3: Select the latest two years with a shared compatibility key.
        comparable_pair = select_comparable_year_pair(year_data)

        if comparable_pair is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"No two consecutive financial years with matching "
                    f"currency and reporting units were found "
                    f"for {statement_scope} analysis."
                )
            )

        (
            previous_year_number,
            current_year_number,
            compatibility_key
        ) = comparable_pair

        previous = year_data[previous_year_number][compatibility_key]
        current = year_data[current_year_number][compatibility_key]

        # Step 4: Calculate indicators and risk checks.
        analysis_result = analyze_financial_data(
            current,
            previous,
            statement_scope=statement_scope,
        )

        from app.services.layout import disclosures
        disclosed = disclosures(pdf_info["pages"],statement_scope,current_year_number)
        # Reported ratios have their own basis. Keep them distinct from derived indicators.
        # Step 5: Identify unverified extracted values.
        unverified_metrics = []

        for year_number in [
            previous_year_number,
            current_year_number
        ]:

            for metric, reference in source_references[
                year_number
            ][compatibility_key].items():

                if not reference["verified"]:
                    unverified_metrics.append({
                        "financial_year": year_number,
                        "metric": metric,
                        "page_number": reference["page_number"]
                    })

        excluded_records = get_incompatible_records(
            extracted_metrics,
            statement_scope,
            {previous_year_number, current_year_number},
            compatibility_key
        )

        comparison_currency, comparison_unit, comparison_multiplier = (
            compatibility_key
        )

        result = {
            "success": True,
            "message": "Report financial analysis completed.",
            "filename": stored_filename,
            "statement_scope": statement_scope,
            "currency": financial_result.get("currency"),
            "reporting_unit": financial_result.get("reporting_unit"),
            "reporting_multiplier": financial_result.get(
                "reporting_multiplier"
            ),
            "comparison_compatibility": {
                "currency": comparison_currency,
                "reporting_unit": comparison_unit,
                "reporting_multiplier": comparison_multiplier
            },
            "previous_year": {
                "financial_year": previous_year_number,
                "financial_data": previous,
                "sources": source_references[previous_year_number][
                    compatibility_key
                ]
            },
            "current_year": {
                "financial_year": current_year_number,
                "financial_data": current,
                "sources": source_references[current_year_number][
                    compatibility_key
                ]
            },
            "indicators": analysis_result["indicators"],
            "reported_ratios": disclosed,
            "risk_checks": analysis_result["risk_checks"],
            "risk_summary": analysis_result["risk_summary"],
            "data_quality": {
                "unverified_metrics": unverified_metrics,
                "missing_metrics": sorted(
                    key for key in current
                    if current[key] is None and previous.get(key) is None
                ),
                "missing_metrics_by_year": {
                    "previous_year": [
                        metric for metric, value in previous.items()
                        if value is None
                    ],
                    "current_year": [
                        metric for metric, value in current.items()
                        if value is None
                    ]
                },
                "available_metrics": {
                    "previous_year": [
                        metric for metric, value in previous.items()
                        if value is not None
                    ],
                    "current_year": [
                        metric for metric, value in current.items()
                        if value is not None
                    ]
                },
                "metric_coverage": {
                    "previous_year": {
                        "available": sum(
                            value is not None for value in previous.values()
                        ),
                        "total": len(previous)
                    },
                    "current_year": {
                        "available": sum(
                            value is not None for value in current.values()
                        ),
                        "total": len(current)
                    }
                },
                "excluded_incompatible_records": excluded_records,
                "extraction_status": financial_result.get(
                    "extraction_status"
                )
            }
        }

        library_routes.snapshot(pdf_path, result)
        return result

    except HTTPException:
        raise

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=f"Report analysis failed: {str(error)}"
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Report analysis failed: {str(error)}"
        )


# ==========================================================
# 10. RAG SEARCH REQUEST MODEL
# ==========================================================

class SearchRequest(BaseModel):

    query: str = Field(
        min_length=1,
        max_length=2000
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=20
    )


# ==========================================================
# 11. BUILD REPORT SEARCH INDEX
# ==========================================================

@app.post("/api/reports/{stored_filename}/index")
def index_report(stored_filename: str):

    pdf_path = validate_stored_filename(stored_filename)

    try:

        pdf_result = extract_pdf_text(pdf_path)

        from app.services.rag_service import build_report_index

        result = build_report_index(
            stored_filename,
            pdf_result["pages"]
        )

        return {
            "success": True,
            "message": "Report indexed successfully.",
            "filename": stored_filename,
            **result
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Report indexing failed: {str(error)}"
        )


# ==========================================================
# 12. HYBRID SEARCH
# ==========================================================

@app.post("/api/reports/{stored_filename}/search")
def search_report(
    stored_filename: str,
    request: SearchRequest
):

    validate_stored_filename(stored_filename)

    try:

        from app.services.rag_service import hybrid_search

        results = hybrid_search(
            stored_filename,
            request.query,
            request.top_k
        )

        return {
            "success": True,
            "query": request.query,
            "results_count": len(results),
            "results": results
        }

    except FileNotFoundError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Hybrid search failed: {str(error)}"
        )

# ==========================================================
# 13. AI FINANCIAL QUESTION & ANSWER
# ==========================================================

class AskQuestionRequest(BaseModel):

    question: str = Field(
        min_length=1,
        max_length=2000
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=10
    )


@app.post("/api/reports/{stored_filename}/ask")
def ask_report_question(
    stored_filename: str,
    request: AskQuestionRequest
):

    pdf_path = validate_stored_filename(stored_filename)

    from app.services.evidence import answer
    return answer(pdf_path,request.question,request.top_k)
