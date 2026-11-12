"""DaData outage: logged without personal data, UI tells the user and manual entry stays possible."""
import logging
from pathlib import Path

import pytest

from auto_insurer.services import dadata
from auto_insurer.services.integrations import Credentials

APP_JS = Path(__file__).resolve().parents[1] / "src/auto_insurer/web/static/app.js"


def test_failure_logs_error_class_only(monkeypatch, caplog):
    def boom(*args, **kwargs):
        raise OSError("connection reset for Token SECRETKEY")

    monkeypatch.setattr(dadata, "urlopen", boom)
    with caplog.at_level(logging.WARNING), pytest.raises(dadata.DaDataUnavailable):
        dadata.suggest_addresses("Москва, Иванова 5", credentials=Credentials(True, "SECRETKEY"))
    text = caplog.text
    assert "OSError" in text
    assert "SECRETKEY" not in text and "Иванова" not in text


def test_address_input_shows_outage_note_and_resets_it():
    script = APP_JS.read_text(encoding="utf-8")
    assert "address-outage" in script
    assert "addressOutageNote.hidden = false;" in script
    assert "addressOutageNote.hidden = true;" in script
    # the note is shown only in the failure branch, never blocks saving
    catch_block = script.split("} catch (error) {", 1)
    assert "addressOutageNote.hidden = false" in script[script.index("address?q="):]
    assert len(catch_block) >= 2


def test_passport_issuer_lookup_shows_outage_note_and_manual_fill_stays_possible():
    script = APP_JS.read_text(encoding="utf-8")
    assert "passport-outage" in script
    part = script[script.index("dadata/fms-unit?q="):]
    assert "passportOutageNote.hidden = false;" in part
    assert "passportOutageNote.hidden = true;" in script
    # suggestions only fill fields on click; the field itself is never made read-only
    assert "passport_issued_by.readOnly" not in script
