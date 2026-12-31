"""Diagnostics for the embedded Python runtime."""
import importlib.util
import json
import platform
import sys


def health_check():
    modules = {
        "requests": importlib.util.find_spec("requests") is not None,
        "anixart": importlib.util.find_spec("anixart") is not None,
        "bot": importlib.util.find_spec("bot") is not None,
        "collector": importlib.util.find_spec("collector") is not None,
        "auto_collect": importlib.util.find_spec("auto_collect") is not None,
    }
    missing = [name for name, available in modules.items() if not available]
    return json.dumps({
        "status": "ok" if not missing else "incomplete",
        "python": sys.version.split()[0],
        "platform": platform.machine(),
        "engine": "Anixart Studio",
        "modules": modules,
        "missing": missing,
        "note": "Diagnostics only; no login, collection, or publication is started."
    }, ensure_ascii=False)
