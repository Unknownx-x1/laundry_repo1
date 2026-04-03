import json
import os
from threading import Lock


DATA_FILE = os.path.join(os.path.dirname(__file__), "data.json")
DEFAULT_STATUS = "received"
VALID_STATUSES = ["received", "in_progress", "ready_for_pickup"]
_FILE_LOCK = Lock()


def ensure_data_file():
    if os.path.exists(DATA_FILE):
        return

    sample_records = [
        {
            "token": "LND-1001",
            "name": "Aarav Sharma",
            "block": "A",
            "room_number": "101",
            "date_given": "2026-04-03",
            "status": "received",
        },
        {
            "token": "LND-1002",
            "name": "Diya Mehta",
            "block": "B",
            "room_number": "204",
            "date_given": "2026-04-03",
            "status": "in_progress",
        },
        {
            "token": "LND-1003",
            "name": "Kabir Patel",
            "block": "C",
            "room_number": "309",
            "date_given": "2026-04-02",
            "status": "ready_for_pickup",
        },
    ]

    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(sample_records, file, indent=2)


def _read_records():
    ensure_data_file()
    with _FILE_LOCK:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    return data if isinstance(data, list) else []


def _write_records(records):
    with _FILE_LOCK:
        with open(DATA_FILE, "w", encoding="utf-8") as file:
            json.dump(records, file, indent=2)


def getAllLaundry(block=None, status=None):
    records = _read_records()

    if block:
        block_query = str(block).strip().lower()
        records = [record for record in records if str(record.get("block", "")).strip().lower() == block_query]

    if status:
        status_query = str(status).strip().lower()
        records = [record for record in records if str(record.get("status", "")).strip().lower() == status_query]

    return records


def getLaundryByToken(token):
    token_query = str(token).strip()
    if not token_query:
        return None

    records = _read_records()
    for record in records:
        if record.get("token") == token_query:
            return record
    return None


def updateLaundryStatus(token, status):
    token_query = str(token).strip()
    next_status = str(status).strip().lower()

    if not token_query:
        raise ValueError("Token is required")
    if next_status not in VALID_STATUSES:
        raise ValueError("Invalid status")

    records = _read_records()
    for record in records:
        if record.get("token") == token_query:
            record["status"] = next_status
            _write_records(records)
            return record

    return None
