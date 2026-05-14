import subprocess
import threading


def run_streamlit():
    subprocess.run([
        "streamlit",
        "run",
        "app.py",
        "--server.port",
        "8501",
        "--server.address",
        "0.0.0.0"
    ])


def run_fastapi():
    subprocess.run([
        "uvicorn",
        "webhook_server:app",
        "--host",
        "0.0.0.0",
        "--port",
        "10000"
    ])


threading.Thread(target=run_streamlit).start()

run_fastapi()