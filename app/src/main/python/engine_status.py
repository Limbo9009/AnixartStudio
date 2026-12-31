import platform
import sys


def health_check():
    """Small smoke test used by the Android UI to verify embedded Python."""
    return {
        "status": "ok",
        "python": sys.version.split()[0],
        "platform": platform.machine(),
        "engine": "Anixart Studio"
    }.__str__()
