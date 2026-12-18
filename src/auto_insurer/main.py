import os
import secrets
import socket
import threading
import time
import webbrowser

import uvicorn

from .api import app
from .config import get_settings

RESUME_GAP_SECONDS = 5.0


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


def watch_browser_close(
    server: uvicorn.Server,
    leaving_grace: float = 10.0,
) -> None:
    """Stop the server when the last tab has unloaded and no heartbeat follows.

    A normal internal navigation sends «leaving» from the old page and a heartbeat from the new
    one, so the pending shutdown is cancelled. Closing the tab/browser sends only «leaving».

    Do not stop on an old heartbeat: Chrome throttles timers in hidden tabs and stops them while
    Windows sleeps. Those are not closed browsers. Only the explicit «leaving» signal counts, and
    it is ignored if the watchdog thread itself was paused (the PC woke from sleep).
    """
    last_check = time.monotonic()
    while not server.should_exit:
        now = time.monotonic()
        if now - last_check > RESUME_GAP_SECONDS:
            # The process was suspended (sleep, hibernation, debugger): signals from before the
            # pause are stale. Clear them so waking up never shuts the CRM down.
            last_check = now
            if getattr(app.state, "leaving_at", None) is not None:
                app.state.leaving_at = None
            if getattr(app.state, "last_heartbeat", None) is not None:
                app.state.last_heartbeat = now
            time.sleep(0.5)
            continue
        last_check = now
        leaving_at = getattr(app.state, "leaving_at", None)
        if leaving_at is not None and now - leaving_at >= leaving_grace:
            server.should_exit = True
            return
        time.sleep(0.5)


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
    threading.Thread(target=watch_browser_close, args=(server,), daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
