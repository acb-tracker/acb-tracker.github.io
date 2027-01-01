"""The dashboard: tax season, rules used, and the broker's share count. Made-up holdings."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from acb.fx import FixedFx
from acb.web import quickstart, services
from acb.web.app import create_app
from acb.web.store import Store

FX = FixedFx("1.35")


@pytest.fixture
def app(tmp_path):
    st = Store(tmp_path / "d")
    row = lambda day, kind, qty, price: st.add({"date": day, "kind": kind, "symbol": "ACME", "qty": str(qty),
                                                "price": str(price), "currency": "CAD"})
    row("2024-03-01", "BUY", 100, 10)
    row("2025-03-03", "SELL", 10, 30)
    c = TestClient(create_app(str(tmp_path / "d"), fx=FX), headers={"x-acb": "1"}, base_url="http://127.0.0.1")
    return c, st, row


def on(monkeypatch, day):
    """The dashboard as it is on that day."""
    class Day(date):
        @classmethod
        def today(cls):
            return cls(*day)
    monkeypatch.setattr("acb.web.app.date", Day)


def test_main_year_is_last_year_until_filed_or_the_end_of_april(app):
    c, st, _ = app
    year = lambda *d: services.main_year(st, services.snapshot(st, FX), date(*d))
    assert year(2026, 1, 1) == year(2026, 4, 30) == 2025
    assert year(2026, 5, 1) == 2026
    assert year(2027, 2, 1) == 2027                                    # nothing at all in 2026
    c.post("/api/years/2025", json={"status": "Filed"})
    assert year(2026, 2, 1) == 2026


def test_tiles_follow_the_main_year_and_mention_this_years_sales(app, monkeypatch):
    c, _, row = app
    on(monkeypatch, (2026, 2, 10))
    html = " ".join(c.get("/").text.split())
    assert "Realized gain · 2025" in html and "Estimated tax · 2025" in html and ">Tax year 2025</a>" in html
    assert "in 2026 so far" not in html
    row("2026-02-02", "SELL", 5, 30)
    assert "1 sale · 1 sale in 2026 so far" in " ".join(c.get("/").text.split())
    on(monkeypatch, (2026, 5, 1))
    html = c.get("/").text
    assert "Realized gain · 2026" in html and "so far" not in html


def test_rules_are_listed_and_only_changed_ones_show_up_front(app):
    c, st, _ = app
    html = c.get("/").text
    assert 'id="ex-rules"' in html and "Superficial-loss rule" in html and 'id="rules-changed"' not in html
    st.save_settings({"superficial_loss": False, "fx_settlement": True})
    line = " ".join(c.get("/").text.split('id="rules-changed"')[1].split("</span>")[0].split())
    assert "Superficial-loss rule: <b>Off</b>" in line and "Settlement date" in line and "Vest-date" not in line


def test_broker_count_in_the_table(app):
    c, st, _ = app
    ask = lambda broker, sym="ACME": c.post(f"/api/holdings/{sym}/check", json={"broker": broker})
    assert ask("60").json() == {"match": False, "diff": "-30"} and not quickstart.load(st).get("checks")
    assert ask("1,090.5").json() == {"match": False, "diff": "+1,000.5"}
    assert ask("90").json()["match"] is True
    assert quickstart.load(st)["checks"]["ACME"]["shares"] == "90"     # ticks the quick start step, as the full page does
    assert ask("").status_code == 400 and ask("abc").status_code == 400 and ask("5", "NOPE").status_code == 404


def test_recent_imports_are_the_files_that_changed_something():
    rec = lambda name, status="accepted", added=(), **k: {"filename": name, "status": status, "added": list(added), **k}
    said = lambda message, *lines: {"kind": "completed", "message": message, "lines": list(lines)}
    imports = [rec("first.csv", added=["a"]), rec("fees.pdf", changed=1), rec("proof.pdf", changed=0, outcome=said("Sale: already complete.")),
               rec("old-fees.pdf", outcome=said("Sale of 3 ACME on Mar 3, 2025: fees US$0.10 filled in.")),
               rec("old-date.pdf", outcome=said("Already there.", "Date corrected to Mar 15, 2025 (the year-end report said Mar 14, 2025).")),
               rec("old-proof.pdf", outcome=said("Sale of 3 ACME on Mar 3, 2025: already complete.")),
               rec("waiting.csv", "staged"), rec("scan.pdf", "stored"), rec("dropped.csv", "discarded"), rec("same-again.csv", changed=0)]
    names = lambda *a: [i["filename"] for i in services.recent_imports(*a)]
    assert names(imports) == ["old-date.pdf", "old-fees.pdf", "fees.pdf", "first.csv"]
    assert names([rec(f"{n}.csv", added=["a"]) for n in range(9)] + [rec("scan.pdf", "stored")] * 9) == [f"{n}.csv" for n in range(8, 0, -1)]


def test_every_year_is_in_the_table(app):
    c, _, row = app
    for y in range(2015, 2024):
        row(f"{y}-03-01", "BUY", 1, 10)
    html = c.get("/").text.split('class="years"')[1].split("</table>")[0]
    assert all(f">{y}</a>" in html for y in range(2015, 2026))
