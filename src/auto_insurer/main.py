import os
import secrets
import socket
import threading
import time
import webbrowser

import uvicorn

from .api import app
from .config import get_settings


def open_browser_when_ready(url: str, host: str, port: int, timeout: float = 60.0) -> None:
    """Open the browser only when the server accepts connections.

    A fixed delay shows «Не удалось получить доступ к сайту» on a slow start (migrations, model loading),
    so the port is polled instead.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.25)
    else:
        return
    webbrowser.open(url)


def main() -> None:
    settings = get_settings()
    url = f"http://{settings.api_host}:{settings.api_port}/"
    config = uvicorn.Config(
        app,
        host=settings.api_host,
        port=settings.api_port,
        log_level="warning",
        timeout_graceful_shutdown=3,
    )
    server = uvicorn.Server(config)
    # The web UI needs a handle to stop this exact server and a secret so that a random web page
    # cannot shut the CRM down from the browser.
    app.state.server = server
    app.state.shutdown_token = secrets.token_urlsafe(24)
    if not os.environ.get("AUTO_INSURER_NO_BROWSER"):
        threading.Thread(
            target=open_browser_when_ready,
            args=(url, settings.api_host, settings.api_port),
            daemon=True,
        ).start()
    server.run()


if __name__ == "__main__":
    main()
