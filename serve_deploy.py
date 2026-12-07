import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
api_process = None
streamlit_process = None

def stop_process(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()

def shutdown(signum, frame):
    print("Shutting down FinSight AI services...")
    stop_process(streamlit_process)
    stop_process(api_process)
    raise SystemExit(0)

def main():
    global api_process, streamlit_process

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    api_process = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "api:app",
            "--host", "127.0.0.1", "--port", "8000"
        ],
        cwd=ROOT
    )

    for _ in range(40):
        if api_process.poll() is not None:
            raise RuntimeError("FastAPI process stopped during startup.")
        try:
            with urlopen("http://127.0.0.1:8000/health", timeout=2) as response:
                if response.status == 200:
                    break
        except Exception:
            time.sleep(1)
    else:
        raise RuntimeError("FastAPI did not become healthy.")

    port = os.environ.get("PORT", "10000")

    command = [
        sys.executable, "-m", "streamlit", "run",
        str(ROOT / "database_files" / "app.py"),
        "--server.address", "0.0.0.0",
        "--server.port", port,
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false"
    ]

    streamlit_process = subprocess.Popen(command, cwd=ROOT)

    try:
        return streamlit_process.wait()
    finally:
        stop_process(streamlit_process)
        stop_process(api_process)

if __name__ == "__main__":
    raise SystemExit(main())