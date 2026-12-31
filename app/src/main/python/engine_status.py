"""Offline diagnostics. Never logs in, collects, or publishes."""
import importlib
import json
import platform
import sys


def health_check():
    checks = {}
    errors = {}

    for name in ("requests", "google.genai", "anixart", "bot", "collector", "auto_collect", "studio_runtime"):
        try:
            importlib.import_module(name)
            checks[name] = True
        except Exception as exc:
            checks[name] = False
            errors[name] = type(exc).__name__ + ": " + str(exc)[:240]

    api_methods = {}
    if checks.get("google.genai"):
        try:
            gemini = importlib.import_module("google.genai")
            client = getattr(gemini, "Client", None)
            api_methods["gemini_client"] = bool(client and callable(client))
        except Exception as exc:
            errors["gemini_api"] = type(exc).__name__ + ": " + str(exc)[:240]

    if checks.get("anixart"):
        try:
            module = importlib.import_module("anixart")
            cls = getattr(module, "Anixart", None)
            required = (
                "login", "discover_interesting", "discover_discussing",
                "get_release_info", "send_comment"
            )
            api_methods.update({
                "anixart." + method: bool(cls and callable(getattr(cls, method, None)))
                for method in required
            })
        except Exception as exc:
            errors["anixart_api"] = type(exc).__name__ + ": " + str(exc)[:240]

    missing = [name for name, available in checks.items() if not available]
    missing_methods = [name for name, available in api_methods.items() if not available]
    ready = not missing and not missing_methods

    return json.dumps({
        "status": "ok" if ready else "incomplete",
        "python": sys.version.split()[0],
        "platform": platform.machine(),
        "engine": "Anixart Studio",
        "modules": checks,
        "anixart_methods": api_methods,
        "missing": missing,
        "missing_methods": missing_methods,
        "errors": errors,
        "note": "Offline diagnostics only; no login, collection, network request, or publication is started."
    }, ensure_ascii=False)
