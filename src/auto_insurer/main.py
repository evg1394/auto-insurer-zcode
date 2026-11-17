import os
import secrets
import threading
import webbrowser

import uvicorn

from .api import app
from .config import get_settings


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
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    server.run()


if __name__ == "__main__":
    main()
