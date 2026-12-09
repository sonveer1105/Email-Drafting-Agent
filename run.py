"""One command to start the server and open the page: python run.py"""
import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn
from dotenv import load_dotenv

HOST = "127.0.0.1"


def open_when_ready(url: str, port: int) -> None:
    for _ in range(100):
        with socket.socket() as s:
            if s.connect_ex((HOST, port)) == 0:
                webbrowser.open(url)
                return
        time.sleep(0.1)


def main() -> None:
    load_dotenv()
    try:
        port = int(os.getenv("PORT", "8000"))
    except ValueError:
        sys.exit("PORT in .env must be a number.")
    with socket.socket() as s:
        if s.connect_ex((HOST, port)) == 0:
            sys.exit(f"Port {port} is already in use. Set a different PORT in .env.")

    url = f"http://{HOST}:{port}"
    if not os.getenv("GROQ_API_KEY", "").strip():
        print("Warning: GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")
    print(f"Open {url} (Ctrl+C to stop)")
    threading.Thread(target=open_when_ready, args=(url, port), daemon=True).start()
    uvicorn.run("app.main:app", host=HOST, port=port)


if __name__ == "__main__":
    main()
