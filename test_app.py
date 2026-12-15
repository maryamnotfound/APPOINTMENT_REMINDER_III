"""Tests for add, remove, the reminder rule, retry logic and the report.

Every test uses temporary files (pytest's tmp_path), so the real
appointments.json and reminders.log are never touched.
"""
import logging
from datetime import datetime, timedelta

import pytest

import app
import reminders
import report

NOW = datetime(2026, 12, 15, 12, 0)


def make_appointment(when, appointment_id=1, **extra):
    return {"id": appointment_id, "name": "Test", "date": f"{when:%Y-%m-%d}",
            "time": f"{when:%H:%M}", "email": "t@example.com", **extra}


# ---------- add ----------

def test_add_saves_and_reloads(tmp_path):
    path = str(tmp_path / "data.json")
    data = app.load_data(path)
    appointment = app.add_appointment(data, " Ali Raza ", "2026-12-20", "14:30", "ali@example.com")
    app.save_data(data, path)

    reloaded = app.load_data(path)
    assert appointment["id"] == 1
    assert reloaded["appointments"][0]["name"] == "Ali Raza"  # whitespace trimmed
    assert reloaded["next_id"] == 2


@pytest.mark.parametrize("date, time, email", [
    ("2026-02-30", "10:00", "a@b.com"),  # impossible date
    ("2026-12-20", "25:00", "a@b.com"),  # impossible time
    ("2026-12-20", "10:00", "abc"),      # bad email
])
def test_add_rejects_invalid_input(date, time, email):
    data = {"next_id": 1, "appointments": []}
    with pytest.raises(ValueError):
        app.add_appointment(data, "Ali", date, time, email)
    assert data["appointments"] == []


# ---------- remove ----------

def test_remove_existing_and_missing(tmp_path):
    path = str(tmp_path / "data.json")
    data = app.load_data(path)
    app.add_appointment(data, "Ali", "2026-12-20", "10:00", "a@b.com")
    app.save_data(data, path)

    data = app.load_data(path)
    removed = app.remove_appointment(data, 1)
    assert removed["name"] == "Ali"
    assert data["appointments"] == []
    assert app.remove_appointment(data, 999) is None


def test_removed_id_is_never_reused():
    data = {"next_id": 1, "appointments": []}
    app.add_appointment(data, "A", "2026-12-20", "10:00", "a@b.com")
    app.remove_appointment(data, 1)
    second = app.add_appointment(data, "B", "2026-12-21", "10:00", "b@b.com")
    assert second["id"] == 2


# ---------- reminder rule ----------

def test_reminder_due_inside_window():
    appointment = make_appointment(NOW + timedelta(hours=5))
    assert reminders.needs_reminder(appointment, NOW, 24) is True


def test_reminder_not_due_outside_window():
    appointment = make_appointment(NOW + timedelta(hours=48))
    assert reminders.needs_reminder(appointment, NOW, 24) is False


def test_reminder_not_due_for_past_appointment():
    appointment = make_appointment(NOW - timedelta(hours=1))
    assert reminders.needs_reminder(appointment, NOW, 24) is False


def test_reminder_not_resent_once_sent():
    appointment = make_appointment(NOW + timedelta(hours=5), reminder_sent=True)
    assert reminders.needs_reminder(appointment, NOW, 24) is False


def test_changing_hours_before_changes_result():
    appointment = make_appointment(NOW + timedelta(hours=30))
    assert reminders.needs_reminder(appointment, NOW, 24) is False
    assert reminders.needs_reminder(appointment, NOW, 48) is True


def test_load_hours_before_from_config(tmp_path):
    config = tmp_path / "config.json"
    config.write_text('{"hours_before": 12}')
    assert reminders.load_hours_before(str(config)) == 12
    assert reminders.load_hours_before(str(tmp_path / "missing.json")) == 24
    config.write_text('{"hours_before": -1}')
    with pytest.raises(ValueError):
        reminders.load_hours_before(str(config))


# ---------- retry ----------

def test_retry_succeeds_on_second_attempt(monkeypatch, caplog):
    results = iter([ConnectionError("simulated send failure"), None])

    def fake_send(appointment):
        outcome = next(results)
        if outcome:
            raise outcome

    monkeypatch.setattr(reminders, "send_reminder", fake_send)
    with caplog.at_level(logging.INFO):
        assert reminders.send_with_retry({"id": 7}) is True
    assert len(caplog.records) == 2  # one FAILED, one SENT
    assert "attempt 1/3 | FAILED" in caplog.records[0].getMessage()
    assert "attempt 2/3 | SENT" in caplog.records[1].getMessage()


def test_retry_gives_up_after_three_attempts(monkeypatch, caplog):
    calls = []

    def always_fail(appointment):
        calls.append(1)
        raise ConnectionError("simulated send failure")

    monkeypatch.setattr(reminders, "send_reminder", always_fail)
    with caplog.at_level(logging.INFO):
        assert reminders.send_with_retry({"id": 7}) is False
    assert len(calls) == reminders.MAX_ATTEMPTS == 3
    assert len(caplog.records) == 3


def test_run_reminders_marks_sent_and_does_not_resend(monkeypatch, tmp_path):
    """Full flow through a temporary JSON file: due -> sent -> not sent again."""
    path = str(tmp_path / "data.json")
    monkeypatch.setattr(reminders, "LOG_FILE", str(tmp_path / "reminders.log"))
    monkeypatch.setattr(reminders, "setup_logging", lambda: None)
    monkeypatch.setattr(reminders, "load_hours_before", lambda: 24)
    sent = []
    monkeypatch.setattr(reminders, "send_reminder", lambda a: sent.append(a["id"]))

    data = app.load_data(path)
    soon = datetime.now() + timedelta(hours=2)
    app.add_appointment(data, "Soon", f"{soon:%Y-%m-%d}", f"{soon:%H:%M}", "s@example.com")
    app.save_data(data, path)

    for _ in range(2):  # the second run must not resend
        data = app.load_data(path)
        reminders.run_reminders(data)
        app.save_data(data, path)

    assert app.load_data(path)["appointments"][0]["reminder_sent"] is True
    assert sent == [1]


def test_failed_reminder_is_retried_on_next_run(monkeypatch, tmp_path):
    """If all 3 attempts fail, the appointment is not marked sent and is tried again."""
    path = str(tmp_path / "data.json")
    monkeypatch.setattr(reminders, "setup_logging", lambda: None)
    monkeypatch.setattr(reminders, "load_hours_before", lambda: 24)
    outcomes = iter([True] * 3 + [False])  # three failures, then success

    def flaky(appointment):
        if next(outcomes):
            raise ConnectionError("simulated send failure")

    monkeypatch.setattr(reminders, "send_reminder", flaky)
    data = app.load_data(path)
    soon = datetime.now() + timedelta(hours=2)
    app.add_appointment(data, "Soon", f"{soon:%Y-%m-%d}", f"{soon:%H:%M}", "s@example.com")
    app.save_data(data, path)

    data = app.load_data(path)
    reminders.run_reminders(data)
    app.save_data(data, path)
    assert "reminder_sent" not in app.load_data(path)["appointments"][0]

    data = app.load_data(path)
    reminders.run_reminders(data)
    app.save_data(data, path)
    assert app.load_data(path)["appointments"][0]["reminder_sent"] is True


# ---------- report ----------

def test_report_reads_last_status_from_log(tmp_path):
    log = tmp_path / "reminders.log"
    log.write_text(
        "2026-12-13 21:53:59 | ID 12 | attempt 1/3 | FAILED | simulated send failure\n"
        "2026-12-13 22:03:47 | ID 12 | attempt 2/3 | SENT\n"
        "not a log line\n"
        "2026-12-13 22:04:00 | ID 5 | attempt 3/3 | FAILED | simulated send failure\n")
    statuses = report.read_last_status(str(log))
    assert statuses[12].startswith("SENT")
    assert statuses[5].startswith("FAILED")
    assert report.read_last_status(str(tmp_path / "missing.log")) == {}


def test_report_table(tmp_path, capsys):
    log = tmp_path / "reminders.log"
    log.write_text("2026-12-15 09:00:00 | ID 2 | attempt 1/3 | SENT\n")
    data = {"next_id": 5, "appointments": [
        make_appointment(NOW + timedelta(hours=2), 1, name="Due Soon"),
        make_appointment(NOW + timedelta(hours=3), 2, name="Already Sent", reminder_sent=True),
        make_appointment(NOW + timedelta(days=10), 3, name="Far Away"),
        make_appointment(NOW - timedelta(days=1), 4, name="In The Past"),
    ]}
    report.print_report(data, now=NOW, log_path=str(log), hours_before=24)
    out = capsys.readouterr().out

    assert "Reminder Due" in out and "Last Status" in out
    assert "In The Past" not in out  # only upcoming appointments are listed
    lines = {name: line for name in ("Due Soon", "Already Sent", "Far Away")
             for line in out.splitlines() if name in line}
    assert "Yes" in lines["Due Soon"] and "No attempts yet" in lines["Due Soon"]
    assert "Sent" in lines["Already Sent"] and "SENT" in lines["Already Sent"]
    assert "No" in lines["Far Away"]


def test_report_with_no_upcoming(capsys, tmp_path):
    report.print_report({"next_id": 1, "appointments": []}, now=NOW,
                        log_path=str(tmp_path / "x.log"), hours_before=24)
    assert "No upcoming appointments." in capsys.readouterr().out
