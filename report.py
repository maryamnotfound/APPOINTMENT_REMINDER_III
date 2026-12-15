"""Admin report: upcoming appointments, reminder status and last send result."""
import os
from datetime import datetime

from reminders import LOG_FILE, load_hours_before, needs_reminder


def read_last_status(log_path=LOG_FILE):
    """Return {appointment_id: 'SENT (date time)' or 'FAILED (date time)'} from the log.

    Later log lines overwrite earlier ones, so each ID ends up with its latest attempt.
    """
    statuses = {}
    if not os.path.exists(log_path):
        return statuses
    with open(log_path, "r", encoding="utf-8") as file:
        for line in file:
            parts = [part.strip() for part in line.split("|")]
            # Expected: timestamp | ID n | attempt x/y | SENT or FAILED | optional reason
            if len(parts) < 4 or not parts[1].startswith("ID "):
                continue
            try:
                appointment_id = int(parts[1][3:])
            except ValueError:
                continue
            statuses[appointment_id] = f"{parts[3]} ({parts[0][:16]}, {parts[2]})"
    return statuses


def reminder_label(appointment, now, hours_before):
    """'Sent', 'Yes' (due now) or 'No' (not due yet)."""
    if appointment.get("reminder_sent"):
        return "Sent"
    return "Yes" if needs_reminder(appointment, now, hours_before) else "No"


def build_rows(data, now, hours_before, statuses):
    """Return table rows for upcoming appointments only, earliest first."""
    rows = []
    upcoming = []
    for appointment in data["appointments"]:
        when = datetime.strptime(f"{appointment['date']} {appointment['time']}",
                                 "%Y-%m-%d %H:%M")
        if when > now:
            upcoming.append((when, appointment))
    for when, appointment in sorted(upcoming, key=lambda item: item[0]):
        rows.append([
            str(appointment["id"]),
            appointment["name"],
            f"{appointment['date']} {appointment['time']}",
            reminder_label(appointment, now, hours_before),
            statuses.get(appointment["id"], "No attempts yet"),
        ])
    return rows


def print_report(data, now=None, log_path=LOG_FILE, hours_before=None):
    """Print the admin report table."""
    now = now or datetime.now()
    if hours_before is None:
        hours_before = load_hours_before()
    rows = build_rows(data, now, hours_before, read_last_status(log_path))
    if not rows:
        print("No upcoming appointments.")
        return

    headers = ["ID", "Name", "Date", "Reminder Due", "Last Status"]
    widths = [max(len(h), *(len(row[i]) for row in rows)) for i, h in enumerate(headers)]
    print(f"Report at {now:%Y-%m-%d %H:%M} (reminder window: {hours_before} hours)")
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(cell.ljust(w) for cell, w in zip(row, widths)))
