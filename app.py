import argparse
import json
import os
import re
import sys
from datetime import datetime

from reminders import run_reminders
from report import print_report

# Keep the data file next to this script, whatever folder you run it from.
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "appointments.json")


def load_data(path=DATA_FILE):
    """Return the stored data, or an empty store if the file does not exist yet."""
    if not os.path.exists(path):
        return {"next_id": 1, "appointments": []}
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
    except json.JSONDecodeError:
        sys.exit(f"Error: {path} is not valid JSON. Fix or delete the file and try again.")
    if not isinstance(data, dict) or "next_id" not in data or "appointments" not in data:
        sys.exit(f"Error: {path} does not have the expected structure.")
    return data


def save_data(data, path=DATA_FILE):
    """Write to a temporary file first, so a crash cannot leave a half-written file."""
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
    os.replace(temp_path, path)


def validate(name, date, time, email):
    """Check the input and return it in a clean, consistent format."""
    name = name.strip()
    email = email.strip()
    if not name:
        raise ValueError("Name cannot be empty.")
    try:
        date = datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must be a real date in YYYY-MM-DD format.")
    try:
        time = datetime.strptime(time, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Time must be in 24-hour HH:MM format.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email address does not look valid.")
    return name, date, time, email


def add_appointment(data, name, date, time, email):
    """Add an appointment to the data and return it."""
    name, date, time, email = validate(name, date, time, email)
    appointment = {
        "id": data["next_id"],
        "name": name,
        "date": date,
        "time": time,
        "email": email,
    }
    data["appointments"].append(appointment)
    data["next_id"] += 1
    return appointment


def remove_appointment(data, appointment_id):
    """Remove an appointment by ID. Return it, or None if the ID is not found."""
    for index, appointment in enumerate(data["appointments"]):
        if appointment["id"] == appointment_id:
            return data["appointments"].pop(index)
    return None


def list_appointments(data):
    """Print all appointments as a table, earliest first."""
    appointments = sorted(data["appointments"], key=lambda a: (a["date"], a["time"]))
    if not appointments:
        print("No appointments found.")
        return

    columns = ["id", "name", "date", "time", "email"]
    headers = ["ID", "Name", "Date", "Time", "Email"]
    widths = [
        max(len(header), *(len(str(a[column])) for a in appointments))
        for column, header in zip(columns, headers)
    ]

    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for a in appointments:
        print("  ".join(str(a[c]).ljust(w) for c, w in zip(columns, widths)))


def build_parser():
    parser = argparse.ArgumentParser(description="Store and manage appointments.")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="add a new appointment")
    add.add_argument("--name", required=True, help="person's name")
    add.add_argument("--date", required=True, help="YYYY-MM-DD")
    add.add_argument("--time", required=True, help="HH:MM (24-hour)")
    add.add_argument("--email", required=True, help="email address")

    commands.add_parser("list", help="show all appointments")

    remove = commands.add_parser("remove", help="remove an appointment")
    remove.add_argument("id", type=int, help="ID of the appointment")

    commands.add_parser("remind", help="send due reminders")
    commands.add_parser("report", help="admin report: upcoming appointments and reminder status")
    return parser


def main():
    args = build_parser().parse_args()
    data = load_data()

    if args.command == "add":
        try:
            appointment = add_appointment(data, args.name, args.date, args.time, args.email)
        except ValueError as error:
            sys.exit(f"Error: {error}")
        save_data(data)
        print(f"Added appointment {appointment['id']} for {appointment['name']} "
              f"on {appointment['date']} at {appointment['time']}.")
    elif args.command == "list":
        list_appointments(data)
    elif args.command == "remove":
        removed = remove_appointment(data, args.id)
        if removed is None:
            sys.exit(f"Error: no appointment with ID {args.id}.")
        save_data(data)
        print(f"Removed appointment {removed['id']} for {removed['name']}.")
    elif args.command == "remind":
        try:
            run_reminders(data)
            save_data(data)
        except ValueError as error:
            sys.exit(f"Error: {error}")
    elif args.command == "report":
        try:
            print_report(data)
        except ValueError as error:
            sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
