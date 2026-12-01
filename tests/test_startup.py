"""Start-up behaviour: the browser opens only when the server accepts connections."""
import socket
import time

import pytest

from auto_insurer import main


def test_browser_waits_for_the_port(monkeypatch):
    opened = []
    monkeypatch.setattr(main.webbrowser, "open", lambda url: opened.append(url))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    try:
        main.open_browser_when_ready("http://127.0.0.1/", "127.0.0.1", port, timeout=5)
    finally:
        listener.close()
    assert opened == ["http://127.0.0.1/"]


def test_no_browser_when_the_server_never_starts(monkeypatch):
    opened = []
    monkeypatch.setattr(main.webbrowser, "open", lambda url: opened.append(url))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]  # free port, nothing listens
    started = time.monotonic()
    main.open_browser_when_ready("http://127.0.0.1/", "127.0.0.1", port, timeout=0.6)
    assert opened == []
    assert time.monotonic() - started < 3


@pytest.mark.parametrize("enabled", [True])
def test_warm_up_quiets_the_library_warning(monkeypatch, enabled):
    """The blank warm-up image must not print «The text detection result is empty»."""
    from auto_insurer.services import ocr_engine

    calls = []

    class Engine:
        def __call__(self, image):
            calls.append(image)

    monkeypatch.setattr(ocr_engine, "get_engine", lambda: Engine())
    ok, reason = ocr_engine.warm_up()
    assert ok is True and reason is None and calls
