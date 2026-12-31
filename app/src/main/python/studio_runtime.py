"""Local, non-secret application state for Anixart Studio.

Credentials and API keys are deliberately not stored in this JSON file.
"""
import json
import os
import tempfile
from datetime import datetime

APP_DIR = os.path.join(os.path.expanduser("~"), ".anixart_studio")
CONFIG_FILE = os.path.join(APP_DIR, "config.json")
DRAFTS_FILE = os.path.join(os.path.expanduser("~"), "drafts.json")
HISTORY_FILE = os.path.join(os.path.expanduser("~"), "processed_releases.json")

DEFAULT_CONFIG = {
    "auto_collect_enabled": False,
    "auto_publish_enabled": False,
    "daily_target": 25,
    "daily_limit": 30,
    "minimum_interval_minutes": 5,
    "schedule_start": "07:00",
    "schedule_end": "23:00",
    "notifications_enabled": True,
    "last_updated": None,
}


def _read(path, fallback):
    try:
        with open(path, "r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return fallback


def _write(path, value):
    os.makedirs(APP_DIR, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".state-", dir=APP_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def get_config():
    stored = _read(CONFIG_FILE, {})
    config = dict(DEFAULT_CONFIG)
    if isinstance(stored, dict):
        config.update(stored)
    return config


def update_config(changes):
    if not isinstance(changes, dict):
        raise TypeError("changes must be an object")
    allowed = set(DEFAULT_CONFIG) - {"last_updated"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValueError("Unknown settings: " + ", ".join(sorted(unknown)))
    config = get_config()
    config.update(changes)
    target = int(config["daily_target"])
    limit = int(config["daily_limit"])
    interval = int(config["minimum_interval_minutes"])
    if not 1 <= target <= 30 or not 1 <= limit <= 30 or target > limit:
        raise ValueError("Daily target and limit must be between 1 and 30; target cannot exceed limit")
    if not 1 <= interval <= 1440:
        raise ValueError("Minimum interval must be between 1 and 1440 minutes")
    for key in ("schedule_start", "schedule_end"):
        datetime.strptime(config[key], "%H:%M")
    # Publishing cannot be enabled unless collection is also enabled.
    if config["auto_publish_enabled"] and not config["auto_collect_enabled"]:
        raise ValueError("Enable automatic collection before automatic publishing")
    config["last_updated"] = datetime.now().astimezone().isoformat()
    _write(CONFIG_FILE, config)
    return config


def dashboard():
    drafts = _read(DRAFTS_FILE, [])
    history = _read(HISTORY_FILE, [])
    return {
        "config": get_config(),
        "draft_count": len(drafts) if isinstance(drafts, list) else 0,
        "history_count": len(history) if isinstance(history, list) else 0,
        "drafts": drafts[-100:] if isinstance(drafts, list) else [],
        "history": history[-100:] if isinstance(history, list) else [],
        "storage_dir": APP_DIR,
    }


def get_drafts_json():
    value = _read(DRAFTS_FILE, [])
    return json.dumps(value if isinstance(value, list) else [], ensure_ascii=False)


def get_history_json():
    value = _read(HISTORY_FILE, [])
    return json.dumps(value if isinstance(value, list) else [], ensure_ascii=False)


def get_config_json():
    return json.dumps(get_config(), ensure_ascii=False)


def dashboard_json():
    return json.dumps(dashboard(), ensure_ascii=False)
