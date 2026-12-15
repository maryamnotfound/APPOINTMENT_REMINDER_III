"""Reminder rules and simulated sending with retries."""
import json
import logging
import os
import random
from datetime import datetime, timedelta

# Keep these files next to this script, whatever folder you run it from.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
LOG_FILE = os.path.join(BASE_DIR, "reminders.log")

DEFAULT_HOURS_BEFORE = 24
MAX_ATTEMPTS = 3
FAILURE_RATE = 0.3


def setup_logging():
    logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                        format="%(asctime)s | %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")


def load_hours_before(path=CONFIG_FILE):
    """Read the reminder rule from config.json. Use 24 if the file is missing."""
    if not os.path.exists(path):
        return DEFAULT_HOURS_BEFORE
    try:
        with open(path, "r", encoding="utf-8") as file:
            hours = json.load(file)["hours_before"]
    except (json.JSONDecodeError, KeyError, TypeError):
        raise ValueError(f'{path} must look like {{"hours_before": 24}}.')
    if not isinstance(hours, (int, float)) or hours <= 0:
        raise ValueError("hours_before must be a positive number.")
    return hours


def needs_reminder(appointment, now, hours_before):
    """True if the appointment is coming soon and has not been reminded yet."""
    if appointment.get("reminder_sent"):
        return False
    when = datetime.strptime(f"{appointment['date']} {appointment['time']}",
                             "%Y-%m-%d %H:%M")
    return now < when <= now + timedelta(hours=hours_before)


def send_reminder(appointment):
    """Pretend to send an email. Raise an error about 30% of the time."""
    if random.random() < FAILURE_RATE:
        raise ConnectionError("simulated send failure")


def send_with_retry(appointment):
    """Try up to MAX_ATTEMPTS times and log every attempt."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        prefix = f"ID {appointment['id']} | attempt {attempt}/{MAX_ATTEMPTS}"
        try:
            send_reminder(appointment)
        except ConnectionError as error:
            logging.warning(f"{prefix} | FAILED | {error}")
        else:
            logging.info(f"{prefix} | SENT")
            return True
    return False


def run_reminders(data):
    """Send all due reminders and mark the successful ones in data."""
    setup_logging()
    hours_before = load_hours_before()
    now = datetime.now()
    due = 0

    for appointment in data["appointments"]:
        if not needs_reminder(appointment, now, hours_before):
            continue
        due += 1
        label = f"appointment {appointment['id']} ({appointment['name']})"
        if send_with_retry(appointment):
            appointment["reminder_sent"] = True
            print(f"Sent: {label}")
        else:
            print(f"Failed: {label} after {MAX_ATTEMPTS} attempts")

    if due == 0:
        print(f"No reminders due in the next {hours_before} hours.")
