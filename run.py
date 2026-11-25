"""Start Lyra: python run.py, then open http://127.0.0.1:8765 in Chrome or Edge."""
import threading
import webbrowser

import uvicorn

from lyra import config

if __name__ == "__main__":
    url = f"http://{config.HOST}:{config.PORT}"
    print(f"\n  {config.ASSISTANT_NAME} is waking up at {url}\n")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run("lyra.server:app", host=config.HOST, port=config.PORT, log_level="warning")
