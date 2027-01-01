import json
import os
import random
import re
import bot
import time
from datetime import date, datetime

HISTORY_FILE = os.path.expanduser("~/processed_releases.json")
DRAFTS_FILE = os.path.expanduser("~/drafts.json")
DAILY_LIMIT = 30
# Ограничения одного запуска на каждый нужный черновик.
MAX_TRIES_PER_DRAFT = 5
TIME_BUDGET_PER_DRAFT = 240  # секунд; после этого новый релиз не начинаем

generate_comment = bot.generate_comment


def _diag_checkpoint(stage, **fields):
    """Emit safe progress markers through Studio's existing diagnostics."""
    event = {"stage": str(stage)}
    event.update(fields)
    try:
        bot.report("collector_checkpoint", **event)
    except Exception:
        pass
    print("COLLECTOR_CHECKPOINT " + json.dumps(event, ensure_ascii=False, default=str), flush=True)


def clean_comment(text):
    text = re.sub(r"[^А-Яа-яЁёA-Za-z0-9 .,()«»\"']", "", text)
    return " ".join(text.split()).strip()


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_json(path, data):
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(temp, path)


def collect_releases(anixart, max_new=None):
    _diag_checkpoint("collect:start", max_new=max_new)
    _diag_checkpoint("files:load_history:start")
    history = load_json(HISTORY_FILE)
    _diag_checkpoint("files:load_history:end", count=len(history))
    _diag_checkpoint("files:load_drafts:start")
    drafts = load_json(DRAFTS_FILE)
    _diag_checkpoint("files:load_drafts:end", count=len(drafts))

    processed_ids = {str(x.get("id")) for x in history if isinstance(x, dict)}
    processed_ids.update(
        str(x.get("id")) for x in drafts if isinstance(x, dict)
    )

    today = date.today().isoformat()
    today_count = sum(
        1 for x in drafts
        if isinstance(x, dict)
        and x.get("date") == today
        and x.get("status") == "личный каталог"
    )
    remaining = max(0, DAILY_LIMIT - today_count)
    if max_new is not None:
        remaining = min(remaining, max(0, int(max_new)))

    if remaining == 0:
        print("На сегодня лимит черновиков уже достигнут.")
        return 0

    candidates = []

    for method_name in ("discover_interesting", "discover_discussing"):
        try:
            _diag_checkpoint("anixart:" + method_name + ":start")
            result = getattr(anixart, method_name)()
            _diag_checkpoint("anixart:" + method_name + ":end", result_count=len(result.get("content", [])))
            for item in result.get("content", []):
                rid = item.get("action") if method_name == "discover_interesting" else item.get("id")
                if rid and str(rid).isdigit():
                    candidates.append(int(rid))
        except Exception as e:
            _diag_checkpoint("anixart:" + method_name + ":error", error_type=type(e).__name__)
            print("Ошибка источника", method_name, repr(e))

    for random_attempt in range(remaining * 3):
        try:
            _diag_checkpoint("anixart:get_random_release:start", attempt=random_attempt + 1)
            result = anixart.get_random_release(extended_mode=False)
            _diag_checkpoint("anixart:get_random_release:end", attempt=random_attempt + 1)
            release = result.get("release") or {}
            rid = release.get("id")
            if rid:
                candidates.append(int(rid))
        except Exception as e:
            _diag_checkpoint("anixart:get_random_release:error", attempt=random_attempt + 1, error_type=type(e).__name__)
            print("Ошибка случайного поиска:", repr(e))
        if len(set(candidates)) >= remaining * 2:
            break

    random.shuffle(candidates)
    added = 0
    tried = 0
    max_tries = remaining * MAX_TRIES_PER_DRAFT
    deadline = time.monotonic() + remaining * TIME_BUDGET_PER_DRAFT

    for rid in dict.fromkeys(candidates):
        if added >= remaining:
            break
        if str(rid) in processed_ids:
            continue
        if tried >= max_tries or time.monotonic() >= deadline:
            print(f"Остановка по лимиту: проверено релизов: {tried}.")
            break
        tried += 1
        bot.PROGRESS_PREFIX = f"Релиз {tried} из {max_tries}. "
        bot.report("progress", text="Получаю данные релиза")

        try:
            _diag_checkpoint("anixart:get_release_info:start", release_id=rid)
            result = anixart.get_release_info(release_id=rid)
            _diag_checkpoint("anixart:get_release_info:end", release_id=rid)
            release = result.get("release") or {}

            if result.get("code") != 0 or not release:
                continue

            actual_id = str(release.get("id") or rid)
            if actual_id in processed_ids:
                continue

            title = release.get("title_ru") or release.get("title_original")
            if not title:
                continue

            draft = {
                "id": int(actual_id),
                "title": title,
                "source": release.get("source") or "не указан",
                "description": (release.get("description") or "")[:1500],
                "comment": "",
                "date": today,
                "created_at": datetime.now().astimezone().isoformat(),
                "status": "личный каталог"
            }

            try:
                _diag_checkpoint("comment_generation:start", release_id=rid)
                alternate_titles = [
                    release.get("title_original"),
                    release.get("title_en"),
                    release.get("title_english"),
                    release.get("title_alt"),
                ]
                draft["comment"] = clean_comment(
                    generate_comment(
                        title, draft["description"],
                        alternate_titles=alternate_titles
                    )
                )
                _diag_checkpoint("comment_generation:end", release_id=rid)

                if not draft["comment"]:
                    raise RuntimeError("Получен пустой комментарий")

                draft["research_sources"] = getattr(
                    bot, "LAST_SOURCES", []
                )
                draft["research_date"] = today

                if not draft["research_sources"]:
                    raise RuntimeError("Нет сохранённых источников")

                print(
                    "Исследование завершено. Источников:",
                    len(draft["research_sources"])
                )

            except bot.ServiceError:
                _diag_checkpoint("comment_generation:service_error", release_id=rid, error_type="ServiceError")
                raise
            except Exception as e:
                _diag_checkpoint("comment_generation:error", release_id=rid, error_type=type(e).__name__)
                print(
                    "Исследование не удалось. Релиз не отмечен обработанным:",
                    repr(e)
                )
                continue

            drafts.append(draft)
            history.append({
                "id": int(actual_id),
                "title": title,
                "date": today
            })
            processed_ids.add(actual_id)
            added += 1

            _diag_checkpoint("files:save_drafts:start", release_id=actual_id)
            save_json(DRAFTS_FILE, drafts)
            _diag_checkpoint("files:save_drafts:end", release_id=actual_id)
            _diag_checkpoint("files:save_history:start", release_id=actual_id)
            save_json(HISTORY_FILE, history)
            _diag_checkpoint("files:save_history:end", release_id=actual_id)

            print(f"{added}. {title} | ID {actual_id} | {draft['source']}")

            _diag_checkpoint("collector:pause:start")
            time.sleep(1)
            _diag_checkpoint("collector:pause:end")

        except bot.ServiceError:
            _diag_checkpoint("release:service_error", release_id=rid, error_type="ServiceError")
            raise
        except Exception as e:
            _diag_checkpoint("release:error", release_id=rid, error_type=type(e).__name__)
            print("Ошибка релиза", rid, repr(e))

    _diag_checkpoint("collect:end", added=added, tried=tried)
    print(f"\nДобавлено новых тайтлов: {added} из {remaining}.")
    print("Сбор завершён. Публикацией управляет планировщик AutoPie согласно настройке AUTO_PUBLISH.")
    return added

def save_personal_note(release_id, title, personal_impression, formatted_note):
    drafts = load_json(DRAFTS_FILE)

    if any(
        isinstance(item, dict) and str(item.get("id")) == str(release_id)
        for item in drafts
    ):
        print("Заметка для этого проекта уже существует.")
        return False

    drafts.append({
        "id": int(release_id),
        "title": title,
        "personal_impression": personal_impression,
        "comment": formatted_note,
        "date": date.today().isoformat(),
        "status": "личная заметка"
    })

    save_json(DRAFTS_FILE, drafts)
    print("Личная заметка сохранена:", title)
    return True



def add_personal_note():
    """Создать личную заметку на основе впечатления пользователя."""
    import bot
    from google import genai

    try:
        release_id = int(input("ID проекта: ").strip())
        title = input("Название проекта: ").strip()
        impression = input("Твоё впечатление: ").strip()

        if not title or not impression:
            print("Название и впечатление не должны быть пустыми.")
            return False

        if bot.gemini is None:
            bot.gemini = genai.Client(api_key=bot.GEMINI_KEY)

        print("\\nОформляю заметку...")
        note = bot.format_personal_note(title, impression)

        print("\\nГотовая заметка:")
        print(note)

        confirm = input("\\nСохранить заметку? (д/н): ").strip().lower()
        if confirm not in ("д", "да", "y", "yes"):
            print("Сохранение отменено.")
            return False

        return save_personal_note(
            release_id, title, impression, note
        )

    except ValueError:
        print("ID должен быть числом.")
        return False
    except Exception as error:
        print("Ошибка:", repr(error))
        return False


def main():
    import bot

    print("\n=== ANIXART: ЛИЧНЫЙ КАТАЛОГ ===")
    print("Подключение к сервисам...")
    bot.init_clients()

    while True:
        print("\n1. Собрать новые релизы")
        print("2. Создать личную заметку")
        print("3. Выход")

        try:
            choice = input("\nВыбери действие: ").strip()
        except EOFError:
            print("\nНет интерактивного ввода. Меню закрыто.")
            break

        if choice == "1":
            collect_releases(bot.anixart)
        elif choice == "2":
            add_personal_note()
        elif choice == "3":
            print("Работа завершена.")
            break
        else:
            print("Неизвестная команда.")


if __name__ == "__main__":
    main()
