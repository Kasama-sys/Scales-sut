"""Start the web server:  python run.py"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import uvicorn  # noqa: E402

from app import config  # noqa: E402

if __name__ == "__main__":
    print(f"\n  On this PC : http://localhost:{config.APP_PORT}")
    print(f"  On phones  : {config.PUBLIC_BASE_URL}  (same Wi-Fi)\n")
    uvicorn.run("app.main:app", host="0.0.0.0", port=config.APP_PORT, app_dir=str(HERE))
