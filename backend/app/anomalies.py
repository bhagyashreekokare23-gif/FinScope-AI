"""Retrospective TCS comparison, independent of uploaded reports."""
import csv
from functools import lru_cache
from io import StringIO
import logging

from fastapi import APIRouter, HTTPException
from app.config import PROJECT_ROOT

router = APIRouter()
HISTORY = PROJECT_ROOT / "data" / "historical" / "tcs_history.csv"
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def compare_history(source: str):
    # Import on demand so the PDF routes can start without the ML dependencies.
    from prepare_features import prepare
    from run_isolation_forest import score_years
    from explain_anomalies import explain

    rows = list(csv.DictReader(StringIO(source)))
    features = prepare(rows)
    report = explain(score_years(features))
    report["review_count"] = sum(row["status"] == "review" for row in report["results"])
    return report


@router.get("/api/anomalies/tcs", tags=["Risk Intelligence"])
def tcs_anomalies():
    """Compare consolidated TCS years using three year-over-year features."""
    try:
        # Cache by file contents so a changed CSV automatically refreshes the model.
        return compare_history(HISTORY.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise HTTPException(503, "Cannot read data/historical/tcs_history.csv.") from exc
    except ImportError as exc:
        logger.exception("TCS model dependency unavailable")
        raise HTTPException(503, "Check scikit-learn and the three backend ML scripts.") from exc
    except (KeyError, TypeError, ValueError, ArithmeticError, csv.Error) as exc:
        logger.exception("TCS history validation failed")
        raise HTTPException(422, "Check the TCS CSV columns, consecutive years and financial values.") from exc
