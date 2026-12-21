"""
BI Migration Intelligence Accelerator - Application Launcher
"""
import sys
import uvicorn
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR))

from backend.config import APP_NAME, APP_TAGLINE, APP_VERSION
from backend.database import init_db

def print_banner(host: str, port: int):
    print("=" * 72)
    print(f" {APP_NAME} v{APP_VERSION}")
    print(f" Tagline: {APP_TAGLINE}")
    print("=" * 72)
    print(f" • Server running at: http://{host}:{port}")
    print(f" • Interactive API Docs: http://{host}:{port}/docs")
    print(f" • Single Page Application: http://{host}:{port}/")
    print("=" * 72)

if __name__ == "__main__":
    init_db()
    host = "127.0.0.1"
    port = 8000

    print_banner(host, port)
    uvicorn.run("backend.main:app", host=host, port=port, reload=False, log_level="info")
