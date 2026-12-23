from pathlib import Path
from dotenv import load_dotenv
import os


# ==========================================================
# 1. PROJECT ROOT DIRECTORY
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]


# ==========================================================
# 2. ENVIRONMENT VARIABLES
# ==========================================================

ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_FILE)


# ==========================================================
# 3. GEMINI API CONFIGURATION
# ==========================================================

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")


# ==========================================================
# 4. REPORT STORAGE CONFIGURATION
# ==========================================================

REPORTS_DIR = PROJECT_ROOT / "data" / "reports"

REPORTS_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# ==========================================================
# 5. PDF UPLOAD CONFIGURATION
# ==========================================================

# Maximum PDF upload size: 100 MB
MAX_UPLOAD_SIZE = 100 * 1024 * 1024