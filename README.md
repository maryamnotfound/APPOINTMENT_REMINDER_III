# Appointment Reminder Service

A Python command-line tool that stores appointments in a JSON file. It also sends (simulated) reminders for upcoming appointments.

## Setup

Requires Python 3.8 or newer. The app itself needs no extra packages. Running the tests needs `pytest`:

```bash
pip install pytest
```

```bash
git clone https://github.com/maryamnotfound/appointment-reminder-service.git
cd appointment-reminder-service
```

## Usage

```bash
python app.py list
python app.py add --name "Ali Raza" --date 2026-12-20 --time 14:30 --email ali@example.com
python app.py remove 3
python app.py remind
python app.py report
python app.py --help
```

Dates use `YYYY-MM-DD` and times use 24-hour `HH:MM`.

## Admin report

`python app.py report` shows every upcoming appointment (earliest first) with its reminder status and the last send result from `reminders.log`:

```text
Report at 2026-12-15 18:31 (reminder window: 24 hours)
ID  Name          Date              Reminder Due  Last Status
--  ------------  ----------------  ------------  ---------------
1   Daniyal Shah  2027-01-04 09:00  No            No attempts yet
```

- **Reminder Due**: `Yes` = inside the reminder window and not yet sent, `Sent` = already reminded, `No` = not due yet.
- **Last Status**: the latest attempt for that ID in `reminders.log` (`SENT` or `FAILED`, with time and attempt number), or `No attempts yet`.
- Past appointments are not listed. The report only reads data and never changes it.

## Reminder rules

`python app.py remind` sends a reminder when all of these are true:

- The appointment is in the future.
- It starts within `hours_before` hours from now.
- A reminder has not already been sent for it.

Change the window in `config.json` (default 24):

```json
{"hours_before": 24}
```

## Retry behaviour

No real email is sent. Each simulated send fails 30% of the time. There are up to 3 attempts in total, and each one is written to `reminders.log`. After a success the appointment is marked `reminder_sent`. If all 3 attempts fail, it is tried again the next time you run `remind`.

## Sample log

```text
2026-12-12 18:09:55 | ID 12 | attempt 1/3 | FAILED | simulated send failure
2026-12-12 18:09:55 | ID 12 | attempt 2/3 | SENT
2026-12-12 18:09:55 | ID 13 | attempt 1/3 | FAILED | simulated send failure
2026-12-12 18:09:55 | ID 13 | attempt 2/3 | FAILED | simulated send failure
2026-12-12 18:09:55 | ID 13 | attempt 3/3 | FAILED | simulated send failure
```

## Sample data

`appointments.json` contains 8 sample appointments. To generate a fresh set (this overwrites the current data):

```bash
python generate_samples.py --force
```

## Files

| File | Purpose |
|---|---|
| `app.py` | The command-line tool |
| `reminders.py` | Reminder rules, simulated sending, retries and logging |
| `report.py` | The admin report (`python app.py report`) |
| `tests/test_app.py` | Automated pytest tests |
| `config.json` | Reminder settings |
| `generate_samples.py` | Creates sample appointments |
| `appointments.json` | Stored appointments |

## Running the tests

```bash
pip install pytest
python -m pytest
```

The tests cover adding, removing, the reminder rule, retry logic and the report. They use temporary files and a stubbed sender, so they never touch your real `appointments.json` or `reminders.log` and do not depend on the random 30% failure.

## Test checklist

- [ ] `list` shows a table of appointments, earliest first
- [ ] `add` with valid details prints a confirmation and the entry appears in `list`
- [ ] `remove <id>` prints a confirmation and the entry disappears from `list`
- [ ] `remove 999` shows an error
- [ ] `add` with the date `2026-02-30` is rejected
- [ ] `add` with the time `25:00` is rejected
- [ ] `add` with the email `abc` is rejected
- [ ] A new appointment never reuses a removed ID

### Reminders and retries

- [ ] An appointment within 24 hours gets a reminder
- [ ] An appointment more than 24 hours away does not
- [ ] A past appointment does not
- [ ] Running `remind` again does not resend a sent reminder
- [ ] A failed attempt is retried, with no more than 3 attempts
- [ ] Every attempt appears in `reminders.log`
- [ ] Changing `hours_before` changes which appointments are due

### Report

- [ ] `report` prints the columns ID, Name, Date, Reminder Due, Last Status
- [ ] Past appointments are not listed
- [ ] A due appointment shows `Yes`; after `remind` it shows `Sent` and its log status

## Demo

Demo video: https://drive.google.com/file/d/1LHDqxm5WsJF2n-6oXcXSreo68J5hXHRg/view?usp=sharing

## Design notes

- IDs come from a stored `next_id` counter, so a removed ID is never given to another appointment.
- Data is written to a temporary file and then swapped in, to avoid a half-written JSON file.
- Input is validated before saving, so later reminder code can rely on the date and time format.
