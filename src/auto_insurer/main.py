import threading
import webbrowser

import uvicorn

from .api import app
from .config import get_settings


def main() -> None:
    settings = get_settings()
    url = f"http://{settings.api_host}:{settings.api_port}/"
    threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    uvicorn.run(app, host=settings.api_host, port=settings.api_port, log_level="warning")


if __name__ == "__main__":
    main()
