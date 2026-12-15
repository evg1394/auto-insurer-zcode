"""Policy drawer and the 60/30/14 renewal page."""
import os
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web
from auto_insurer.schemas import InsuranceRequestCreate
from auto_insurer.services import renewals

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _row(days_left, bucket, premium="42000.00"):
    return renewals.RenewalRow(
        policy_id=uuid4(),
        client_id=uuid4(),
        client_name="Иванов Иван Петрович",
        insurer_name="Росгосстрах",
        product_name="ОСАГО",
        policy_number="XXX-111",
        vehicle_name="Toyota Camry А123ВС777",
        end_date=date(2026, 11, 29),
        days_left=days_left,
        premium_text=premium.replace(".", ","),
        commission_text="8 400,00",
        premium_amount=Decimal(premium),
        commission_amount=Decimal("8400.00"),
        request_id=uuid4(),
        bucket=bucket,
    )


def test_renewal_dates_start_the_day_after_the_policy_ends():
    policy = SimpleNamespace(start_date=date(2025, 11, 30), end_date=date(2026, 11, 29))
    start, end = renewals._renewal_dates(policy)
    assert start == date(2026, 11, 30)
    assert end == date(2027, 11, 29)


def test_renewal_keeps_the_original_policy_length():
    # A three-month seasonal policy renews for three months, not a full year.
    policy = SimpleNamespace(start_date=date(2026, 1, 10), end_date=date(2026, 4, 9))
    start, end = renewals._renewal_dates(policy)
    assert start == date(2026, 4, 10)
    assert end == date(2026, 7, 8)


def test_overview_groups_policies_into_14_30_60_and_sums_premium(monkeypatch):
    rows = [_row(10, 14), _row(46, 60, premium="60000.00")]
    monkeypatch.setattr(renewals, "list_renewal_candidates", lambda session, today=None: rows)
    overview = renewals.renewals_overview(SimpleNamespace(), today=date(2026, 11, 19))
    assert overview.counts == {14: 1, 30: 0, 60: 1}
    assert overview.total_premium_text == "102 000,00"
    assert overview.rows == rows


def test_renewals_page_renders_buckets_and_row_actions(monkeypatch):
    rows = [_row(10, 14), _row(46, 60, premium="60000.00")]
    overview = SimpleNamespace(
        rows=rows, counts={14: 1, 30: 0, 60: 1},
        total_premium_text="102 000,00", today=date(2026, 11, 19),
    )
    monkeypatch.setattr(web, "renewals_overview", lambda session: overview)
    response = TestClient(api.app).get("/renewals")
    assert response.status_code == 200
    body = response.text
    assert "Продления" in body and "Красная зона" in body and "До 60 дней" in body
    assert "осталось 10 дн." in body
    assert f'data-policy-open="{rows[0].policy_id}"' in body
    assert f'data-renew-policy="{rows[0].policy_id}"' in body
    assert "policy-drawer.js" in body
    assert "Продлить" in body


def test_policy_detail_api_returns_the_card(monkeypatch):
    policy_id = uuid4()
    monkeypatch.setattr(
        api, "get_policy_detail",
        lambda session, identifier: {
            "id": identifier, "client_name": "Иванов", "insurer_name": "Росгосстрах",
            "status_label": "Действует", "premium_text": "42 000,00",
        },
    )
    response = TestClient(api.app).get(f"/api/policies/{policy_id}")
    assert response.status_code == 200
    assert response.json()["insurer_name"] == "Росгосстрах"


def test_policy_detail_api_is_404_for_unknown_policy(monkeypatch):
    monkeypatch.setattr(api, "get_policy_detail", lambda session, identifier: None)
    assert TestClient(api.app).get(f"/api/policies/{uuid4()}").status_code == 404


def test_renew_api_returns_the_new_request(monkeypatch):
    policy_id, request_id = uuid4(), uuid4()
    monkeypatch.setattr(api, "renew_policy", lambda session, identifier: request_id)
    response = TestClient(api.app).post(f"/api/policies/{policy_id}/renew")
    assert response.status_code == 200
    assert response.json() == {"request_id": str(request_id)}


def test_policy_drawer_is_wired_on_policies_renewals_and_the_client_card():
    for name in ("policies.html", "renewals.html", "client_360.html"):
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "policy-drawer.js" in page, name
        assert "data-policy-drawer" in page, name
    assert 'data-policy-open="{{ row.id }}"' in (TEMPLATES / "policies.html").read_text(encoding="utf-8")
    assert "data-policy-open" in (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    script = (STATIC / "policy-drawer.js").read_text(encoding="utf-8")
    assert "/api/policies/" in script and "/renew" in script
    assert "Задача по полису" in script
    assert "history" not in script  # the drawer never navigates on close


def test_renewals_link_is_in_the_navigation():
    for name in ("index.html", "clients.html", "policies.html", "tasks.html", "client_360.html"):
        assert 'href="/renewals"' in (TEMPLATES / name).read_text(encoding="utf-8"), name


def test_renewal_request_links_the_parent_policy():
    policy_id = uuid4()
    data = InsuranceRequestCreate(
        insurance_type="osago", source="renewal", parent_policy_id=policy_id,
    )
    assert data.parent_policy_id == policy_id


def test_renewal_dedup_is_by_parent_policy_not_title():
    service = (ROOT / "src/auto_insurer/services/renewals.py").read_text(encoding="utf-8")
    assert "InsuranceRequest.parent_policy_id == policy.id" in service
    assert "parent_policy_id=policy.id" in service


def test_parent_policy_migration_is_chained_and_renders_sql():
    migration = (ROOT / "alembic/versions/0048_renewal_parent_policy.py").read_text(encoding="utf-8")
    assert 'revision = "0048_renewal_parent_policy"' in migration
    assert 'down_revision = "0047_client_objects"' in migration
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0047_client_objects:head", "--sql"],
        capture_output=True, text=True, timeout=120, check=False,
        encoding="utf-8", errors="replace",
        env={"AUTO_INSURER_DATABASE_URL": "postgresql+psycopg://u:p@localhost/db", "PATH": os.environ.get("PATH", ""),
             "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert "parent_policy_id" in result.stdout
