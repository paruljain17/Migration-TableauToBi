"""
BI Migration Intelligence Accelerator - Configuration
"""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SAMPLES_DIR = BASE_DIR / "samples"
FRONTEND_DIR = BASE_DIR / "frontend"
EXPORTS_DIR = DATA_DIR / "exports"
UPLOADS_DIR = DATA_DIR / "uploads"
ENV_FILE = BASE_DIR / ".env"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
SAMPLES_DIR.mkdir(exist_ok=True)
EXPORTS_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)

def load_dotenv(env_path: Path):
    """Parses .env file directly into os.environ without third-party dependencies."""
    if not env_path.exists():
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip("'\"")
                    # Do not overwrite if already set in environment
                    if key not in os.environ:
                        os.environ[key] = val
    except Exception as e:
        print(f"Warning: Failed to load .env file: {e}")

# Load .env into os.environ
load_dotenv(ENV_FILE)

# Database
DB_PATH = DATA_DIR / "bi_migration.db"

# Color Palette (Corporate Specification)
THEME_COLORS = {
    "primary": "#711B70",        # Primary purple
    "secondary": "#A12B91",      # Secondary magenta
    "background": "#F8F3F8",     # Light pink
    "surface": "#FFFFFF",        # White
    "text_primary": "#211B27",   # Main text
    "text_secondary": "#706777", # Secondary text
    "border": "#EDE4ED",         # Border
    "success": "#159B78",        # Success
    "warning": "#E69A32",        # Warning
    "danger": "#D94B5B"          # Danger
}

# Application Metadata
APP_NAME = "BI Migration Intelligence Accelerator"
APP_TAGLINE = "From Legacy BI to Power BI, effortlessly."
APP_VERSION = "2.4.0-enterprise"

# Resolve Azure OpenAI credentials from environment (handling flexible variable naming)
azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
azure_key = os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_KEY", "")
azure_deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME") or os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")
azure_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-08-01-preview")

# Determine active provider and offline mode
has_azure = bool(azure_endpoint and azure_key)
has_openai = bool(os.getenv("OPENAI_API_KEY"))

if has_azure:
    active_provider = "azure_openai"
    offline_mode = False
elif has_openai:
    active_provider = "openai"
    offline_mode = False
else:
    active_provider = "offline"
    offline_mode = True

DEFAULT_AI_CONFIG = {
    "provider": active_provider,
    "azure_endpoint": azure_endpoint,
    "azure_api_key": azure_key,
    "azure_deployment": azure_deployment,
    "azure_api_version": azure_version,
    "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
    "openai_model": "gpt-4o",
    "offline_mode": offline_mode
}
