#!/usr/bin/env python3
"""AutoPie entry point for Anixart Studio.

Credentials are read from AutoPie's environment extras and are never written
to project files. Persistent drafts, history and scheduler state live in
Termux's private HOME directory through studio_runtime.py.
"""
import json
import os
import sys
from pathlib import Path

APP_HOME = Path.home() / "anixart_studio"
sys.path.insert(0, str(APP_HOME))


def env(name, default=""):
    return os.environ.get(name, default).strip()


def required_credentials():
    values = {
        "gemini": env("GEMINI_KEY"),
        "login": env("ANIXART_LOGIN"),
        "password": env("ANIXART_PASSWORD"),
        "langsearch": env("LANGSEARCH_KEY"),
    }
    missing = [key for key, value in values.items() if not value]
    if missing:
        raise RuntimeError(
            "Заполни секретные поля Gemini, Anixart и LangSearch в настройках команды AutoPie."
        )
    return values


def main():
    import studio_runtime as runtime

    action = env("ACTION", "dashboard").lower()
    if action == "dashboard":
        result = json.loads(runtime.dashboard_json())
    elif action == "test":
        c = required_credentials()
        result = json.loads(runtime.test_connections(
            c["gemini"], c["login"], c["password"], c["langsearch"]
        ))
        if result.get("status") != "ok":
            raise RuntimeError("Проверка сервисов не пройдена: " + json.dumps(result, ensure_ascii=False))
    elif action == "collect":
        c = required_credentials()
        result = json.loads(runtime.collect_once(
            c["gemini"], c["login"], c["password"], c["langsearch"],
            max_new=max(1, min(int(env("MAX_NEW", "1")), 30)),
        ))
        if result.get("status") != "ok":
            raise RuntimeError("Сбор не завершён: " + json.dumps(result, ensure_ascii=False))
    elif action == "publish":
        c = required_credentials()
        result = json.loads(runtime.publish_draft(
            c["gemini"], c["login"], c["password"], c["langsearch"],
            int(env("DRAFT_INDEX", "0")),
        ))
    elif action == "schedule":
        c = required_credentials()
        runtime.update_config({
            "auto_collect_enabled": True,
            "auto_publish_enabled": env("AUTO_PUBLISH", "false").lower() == "true",
            "daily_target": max(1, min(int(env("DAILY_TARGET", "1")), 96)),
            "daily_limit": max(1, min(int(env("DAILY_LIMIT", "96")), 96)),
            "minimum_interval_minutes": max(15, min(int(env("INTERVAL_MINUTES", "15")), 1440)),
            "schedule_start": env("SCHEDULE_START", "00:00"),
            "schedule_end": env("SCHEDULE_END", "23:59"),
        })
        result = json.loads(runtime.scheduled_cycle(
            c["gemini"], c["login"], c["password"], c["langsearch"]
        ))
        if result.get("status") == "error":
            raise RuntimeError("Ошибка планировщика: " + json.dumps(result, ensure_ascii=False))
    else:
        raise RuntimeError("Неизвестное действие: " + action)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if action in ("collect", "schedule", "publish"):
        summary = (
            f"Черновиков добавлено: {result.get('added', 0)}"
            if action != "publish"
            else f"Комментарий опубликован: релиз {result.get('release_id')}"
        )
        print("#@AUTOPIE " + json.dumps({
            "type": "notification",
            "title": "Anixart Studio",
            "body": summary,
        }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("ОШИБКА: " + type(exc).__name__ + ": " + str(exc))
        sys.exit(1)
