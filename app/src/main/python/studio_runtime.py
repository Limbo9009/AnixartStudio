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
    "auto_publish_since": None,
    "daily_target": 1,
    "daily_limit": 96,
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
    was_auto_publish_enabled = bool(config.get("auto_publish_enabled"))
    config.update(changes)
    # The Studio panel may submit its whole form with auto_collect_enabled=False
    # while the user explicitly enables publishing. Publishing requires collection,
    # so make that dependency explicit instead of silently turning publishing off.
    if config.get("auto_publish_enabled"):
        config["auto_collect_enabled"] = True
    if config.get("auto_publish_enabled") and not was_auto_publish_enabled:
        config["auto_publish_since"] = datetime.now().astimezone().isoformat()
    elif not config.get("auto_publish_enabled"):
        config["auto_publish_since"] = None
    target = int(config["daily_target"])
    limit = int(config["daily_limit"])
    interval = int(config["minimum_interval_minutes"])
    if not 1 <= target <= 96 or not 1 <= limit <= 96 or target > limit:
        raise ValueError("Daily minimum and maximum must be between 1 and 96; minimum cannot exceed maximum")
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
    test_drafts = _read(TEST_DRAFTS_FILE, [])
    test_history = _read(TEST_HISTORY_FILE, [])
    drafts = drafts if isinstance(drafts, list) else []
    history = history if isinstance(history, list) else []
    test_drafts = test_drafts if isinstance(test_drafts, list) else []
    test_history = test_history if isinstance(test_history, list) else []
    all_drafts = drafts + test_drafts
    all_history = history + test_history
    return {
        "config": get_config(),
        "draft_count": len(all_drafts),
        "history_count": len(all_history),
        "published_count": sum(1 for item in all_drafts if isinstance(item, dict) and item.get("published_at")),
        "drafts": all_drafts[-100:],
        "history": all_history[-100:],
        "normal_draft_count": len(drafts),
        "test_draft_count": len(test_drafts),
        "normal_history_count": len(history),
        "test_history_count": len(test_history),
        "storage_dir": APP_DIR,
    }


def get_drafts_json():
    """Return normal and test drafts together, without changing either stored file."""
    normal = _read(DRAFTS_FILE, [])
    tests = _read(TEST_DRAFTS_FILE, [])
    normal = normal if isinstance(normal, list) else []
    tests = tests if isinstance(tests, list) else []
    combined = []
    for normal_index, item in enumerate(normal):
        if isinstance(item, dict):
            entry = dict(item)
            entry.setdefault("storage_scope", "normal")
            entry["normal_index"] = normal_index
            combined.append(entry)
        else:
            combined.append(item)
    for item in tests:
        if isinstance(item, dict):
            entry = dict(item)
            entry["storage_scope"] = "test"
            combined.append(entry)
    return json.dumps(combined, ensure_ascii=False)


def get_history_json():
    """Return normal and test history together, retaining their separate storage."""
    normal = _read(HISTORY_FILE, [])
    tests = _read(TEST_HISTORY_FILE, [])
    normal = normal if isinstance(normal, list) else []
    tests = tests if isinstance(tests, list) else []
    combined = []
    for item in normal:
        if isinstance(item, dict):
            entry = dict(item)
            entry.setdefault("storage_scope", "normal")
            combined.append(entry)
        else:
            combined.append(item)
    for item in tests:
        if isinstance(item, dict):
            entry = dict(item)
            entry["storage_scope"] = "test"
            combined.append(entry)
    return json.dumps(combined, ensure_ascii=False)


def get_config_json():
    return json.dumps(get_config(), ensure_ascii=False)


def dashboard_json():
    return json.dumps(dashboard(), ensure_ascii=False)


def _is_dns_resolution_error(error):
    import socket
    if isinstance(error, socket.gaierror):
        return True
    message = str(error).lower()
    return any(marker in message for marker in (
        "nameresolutionerror", "failed to resolve", "getaddrinfo failed",
        "temporary failure in name resolution", "nodename nor servname",
    ))



_DOH_DNS_CACHE = {}
_DOH_DNS_LOCK = None


def _resolve_anixart_with_doh(host, port, family, socktype, proto, flags, original_getaddrinfo):
    """Resolve Anixart API hosts through HTTPS DNS if Android's resolver fails."""
    import socket
    import time
    import threading
    global _DOH_DNS_LOCK
    if _DOH_DNS_LOCK is None:
        _DOH_DNS_LOCK = threading.RLock()
    now = time.monotonic()
    with _DOH_DNS_LOCK:
        cached = _DOH_DNS_CACHE.get(host)
        if cached and cached[0] > now:
            addresses = cached[1]
        else:
            addresses = []
            # Bootstrap DoH over pinned resolver IPs. This deliberately avoids
            # requests.get()/system DNS: those may be the source of the outage.
            import http.client
            import json
            import ssl
            from urllib.parse import urlencode
            providers = (
                ("1.1.1.1", "cloudflare-dns.com", "/dns-query", "application/dns-json"),
                ("8.8.8.8", "dns.google", "/resolve", "application/json"),
            )
            provider_errors = []
            for resolver_ip, resolver_host, path, accept in providers:
                raw_socket = None
                tls_socket = None
                try:
                    query = urlencode({"name": host, "type": "A"})
                    raw_socket = socket.create_connection((resolver_ip, 443), timeout=5)
                    context = ssl.create_default_context()
                    tls_socket = context.wrap_socket(raw_socket, server_hostname=resolver_host)
                    raw_socket = None
                    request = (
                        "GET " + path + "?" + query + " HTTP/1.1\r\n"
                        "Host: " + resolver_host + "\r\n"
                        "Accept: " + accept + "\r\n"
                        "Connection: close\r\n\r\n"
                    ).encode("ascii")
                    tls_socket.sendall(request)
                    response = http.client.HTTPResponse(tls_socket)
                    response.begin()
                    if response.status != 200:
                        raise RuntimeError("DoH HTTP status " + str(response.status))
                    payload = json.loads(response.read().decode("utf-8"))
                    addresses = [
                        item.get("data") for item in payload.get("Answer", [])
                        if item.get("type") == 1 and item.get("data")
                    ]
                    if addresses:
                        ttl = min(
                            [int(item.get("TTL", 60)) for item in payload.get("Answer", [])
                             if item.get("type") == 1] or [60]
                        )
                        _DOH_DNS_CACHE[host] = (now + max(15, min(ttl, 300)), addresses)
                        break
                except Exception as provider_exc:
                    provider_errors.append(
                        resolver_host + " (" + resolver_ip + "): "
                        + type(provider_exc).__name__ + ": " + str(provider_exc)[:240]
                    )
                    continue
                finally:
                    try:
                        if tls_socket is not None:
                            tls_socket.close()
                        elif raw_socket is not None:
                            raw_socket.close()
                    except Exception:
                        pass
            if not addresses:
                details = "; ".join(provider_errors) or "оба DoH-провайдера не вернули A-записи"
                raise socket.gaierror(
                    "HTTPS DNS lookup failed for " + host + "; " + details
                )
    results = []
    for address in addresses:
        try:
            results.extend(original_getaddrinfo(
                address, port, family, socktype, proto, flags
            ))
        except OSError:
            continue
    if not results:
        raise socket.gaierror("HTTPS DNS returned no usable addresses for " + host)
    return results


def _install_anixart_doh_resolver():
    """Add HTTPS DNS fallback for Anixart hosts without changing other lookups."""
    import socket
    if getattr(socket, "_studio_anixart_doh_installed", False):
        return
    original_getaddrinfo = socket.getaddrinfo

    def resilient_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        try:
            return original_getaddrinfo(host, port, family, type, proto, flags)
        except socket.gaierror as system_dns_error:
            normalized = str(host).strip("[]").lower()
            if normalized not in ("api.anixart.tv", "api.anixsekai.com"):
                raise
            try:
                return _resolve_anixart_with_doh(
                    normalized, port, family, type, proto, flags, original_getaddrinfo
                )
            except Exception as doh_error:
                raise socket.gaierror(
                    "Anixart DNS failed for " + normalized
                    + "; Android DNS: " + str(system_dns_error)[:220]
                    + "; HTTPS DNS: " + doh_error.__class__.__name__ + ": "
                    + str(doh_error)[:420]
                ) from doh_error

    socket.getaddrinfo = resilient_getaddrinfo
    socket._studio_anixart_doh_installed = True

def _request_with_anixart_dns_failover(request_callable, method, url, *args, **kwargs):
    """Retry the same API request against the alternate Anixart host on DNS failure."""
    from urllib.parse import urlsplit, urlunsplit
    try:
        return request_callable(method, url, *args, **kwargs)
    except Exception as exc:
        if not _is_dns_resolution_error(exc):
            raise
        parts = urlsplit(str(url))
        host = (parts.hostname or "").lower()
        hosts = {"api.anixart.tv", "api.anixsekai.com"}
        if host not in hosts:
            raise
        fallback_host = "api.anixsekai.com" if host == "api.anixart.tv" else "api.anixart.tv"
        netloc = fallback_host + ((":" + str(parts.port)) if parts.port else "")
        fallback_url = urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
        fallback_kwargs = dict(kwargs)
        headers = dict(fallback_kwargs.get("headers") or {})
        headers["Host"] = fallback_host
        fallback_kwargs["headers"] = headers
        try:
            return request_callable(method, fallback_url, *args, **fallback_kwargs)
        except Exception as fallback_exc:
            if _is_dns_resolution_error(fallback_exc):
                raise RuntimeError(
                    "DNS недоступен для обоих API Anixart. "
                    + "Первый адрес " + host + ": "
                    + type(exc).__name__ + ": " + str(exc)[:260]
                    + "; резервный адрес " + fallback_host + ": "
                    + type(fallback_exc).__name__ + ": " + str(fallback_exc)[:420]
                ) from fallback_exc
            raise



API_DIAGNOSTICS_FILE = os.path.join(APP_DIR, "api_diagnostics.jsonl")
_API_DIAGNOSTICS_LOCK = None

def _api_diagnostic(event, **fields):
    """Append redacted, durable API diagnostics; never store query strings or credentials."""
    import threading
    global _API_DIAGNOSTICS_LOCK
    if _API_DIAGNOSTICS_LOCK is None:
        _API_DIAGNOSTICS_LOCK = threading.RLock()
    record = {"time": datetime.now().astimezone().isoformat(), "event": str(event)}
    record.update(fields)
    os.makedirs(APP_DIR, exist_ok=True)
    with _API_DIAGNOSTICS_LOCK:
        with open(API_DIAGNOSTICS_FILE, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

def get_api_diagnostics_json():
    try:
        with open(API_DIAGNOSTICS_FILE, "r", encoding="utf-8") as stream:
            lines = stream.readlines()[-250:]
        records = []
        for line in lines:
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
        return json.dumps({"file": API_DIAGNOSTICS_FILE, "events": records}, ensure_ascii=False)
    except OSError:
        return json.dumps({"file": API_DIAGNOSTICS_FILE, "events": []}, ensure_ascii=False)

def clear_api_diagnostics():
    os.makedirs(APP_DIR, exist_ok=True)
    with open(API_DIAGNOSTICS_FILE, "w", encoding="utf-8") as stream:
        stream.write("")
    return get_api_diagnostics_json()


def _last_collector_checkpoint_text():
    """Return the latest collector checkpoint without exposing request secrets."""
    try:
        events = json.loads(get_api_diagnostics_json()).get("events", [])
        checkpoint = next(
            (item for item in reversed(events)
             if item.get("event") == "collector_checkpoint"),
            None,
        )
        if checkpoint is None:
            return ""
        safe = {
            key: checkpoint.get(key)
            for key in ("stage", "release_id", "attempt", "result_count",
                        "error_type", "added", "tried")
            if checkpoint.get(key) is not None
        }
        return "\\nПоследняя контрольная точка сборщика: " + json.dumps(
            safe, ensure_ascii=False
        )
    except Exception:
        return ""


def _install_anixart_dns_failover():
    """Install failover at requests.Session.request so every library endpoint uses it."""
    import requests
    import time
    session_class = requests.sessions.Session
    if getattr(session_class, "_studio_dns_failover_installed", False):
        return
    original_request = session_class.request

    def resilient_request(session, method, url, *args, **kwargs):
        # The bundled Anixart client often omits requests' timeout argument.
        # Without a finite timeout Android may wait forever on a stalled socket,
        # leaving the test-generation UI permanently in the "searching" stage.
        try:
            from urllib.parse import urlsplit
            request_host = (urlsplit(str(url)).hostname or "").lower()
        except Exception:
            request_host = ""
        if request_host in ("api.anixart.tv", "api.anixsekai.com"):
            kwargs.setdefault("timeout", (8, 20))
            from urllib.parse import urlsplit
            safe_path = urlsplit(str(url)).path[:180]
            started = time.monotonic()
            _api_diagnostic("request_start", method=str(method).upper(), host=request_host,
                            path=safe_path, timeout=str(kwargs.get("timeout")))
            try:
                response = _request_with_anixart_dns_failover(
                    lambda req_method, req_url, *a, **kw: original_request(
                        session, req_method, req_url, *a, **kw
                    ),
                    method, url, *args, **kwargs
                )
                _api_diagnostic("request_end", method=str(method).upper(), host=request_host,
                                path=safe_path, status=getattr(response, "status_code", None),
                                elapsed_seconds=round(time.monotonic() - started, 2))
                return response
            except Exception as exc:
                _api_diagnostic("request_error", method=str(method).upper(), host=request_host,
                                path=safe_path, error_type=type(exc).__name__,
                                error=str(exc).split("?")[0][:240],
                                elapsed_seconds=round(time.monotonic() - started, 2))
                raise
        return original_request(session, method, url, *args, **kwargs)

    session_class.request = resilient_request
    session_class._studio_dns_failover_installed = True


def _set_anixart_api_base(bot, base_url):
    """Set the bundled client's actual instance URL and Host header."""
    from urllib.parse import urlparse
    api_class = getattr(bot, "Anixart", None)
    if api_class is None:
        raise RuntimeError("Не удалось определить API-клиент Anixart")
    parsed = urlparse(base_url)
    host = parsed.hostname
    if not host:
        raise RuntimeError("Некорректный адрес API Anixart: " + str(base_url))
    _install_anixart_doh_resolver()
    _install_anixart_dns_failover()
    setattr(api_class, "API_URL", base_url)
    original_init = getattr(api_class, "_studio_original_init", None)
    if original_init is None:
        original_init = api_class.__init__
        setattr(api_class, "_studio_original_init", original_init)

    def configured_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.api = base_url.rstrip("/")
        session = getattr(self, "session", None)
        if session is not None:
            session.headers["Host"] = host

    api_class.__init__ = configured_init


def configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key):
    """Initialize clients; prefer the current Anixart API host and fall back on DNS failure."""
    import os
    import socket
    from urllib.parse import urlparse
    if not all((gemini_key, anixart_login, anixart_password, langsearch_key)):
        raise ValueError("Заполните ключи Gemini и LangSearch, логин и пароль Anixart")
    import bot
    bot.GEMINI_KEY = str(gemini_key)
    bot.ANIXART_LOGIN = str(anixart_login)
    bot.ANIXART_PASSWORD = str(anixart_password)
    os.environ["LANGSEARCH_API_KEY"] = str(langsearch_key)

    # Install the HTTPS resolver BEFORE the first DNS probe. Otherwise a
    # failing Android resolver prevents _set_anixart_api_base() from ever
    # running, so the DoH fallback is never reached.
    _install_anixart_doh_resolver()
    _install_anixart_dns_failover()

    # Both domains have been observed serving the same Anixart API.
    candidates = ["https://api.anixsekai.com", "https://api.anixart.tv"]
    failures = []
    for base_url in candidates:
        host = urlparse(base_url).hostname
        try:
            socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            failures.append(host + ": " + str(exc))
            continue
        _set_anixart_api_base(bot, base_url)
        try:
            # Recreate the client for each hostname. If TLS negotiation or the
            # remote edge closes the socket, try the other official API host.
            bot.init_clients()
            if not getattr(getattr(bot, "anixart", None), "token", None):
                raise RuntimeError("Anixart не вернул токен авторизации; проверьте логин и пароль")
            _api_diagnostic("anixart_connected", host=host)
            return
        except Exception as exc:
            message = (type(exc).__name__ + ": " + str(exc)).lower()
            is_tls_transport_error = any(marker in message for marker in (
                "sslerror", "ssl eof", "ssleoferror", "unexpected_eof_while_reading",
                "tlsv1_alert", "handshake failure", "remote end closed connection",
                "connection reset", "connection aborted", "connectionerror",
                "protocolerror", "newconnectionerror",
            ))
            if _is_dns_resolution_error(exc) or is_tls_transport_error:
                failures.append(host + ": " + type(exc).__name__ + ": " + str(exc)[:220])
                _api_diagnostic(
                    "anixart_host_failover",
                    failed_host=host,
                    error_type=type(exc).__name__,
                    error=str(exc).split("?")[0][:220],
                    next_host=(candidates[candidates.index(base_url) + 1]
                               if candidates.index(base_url) + 1 < len(candidates) else None),
                )
                continue
            raise
    raise RuntimeError(
        "Не удалось подключиться к API Anixart по обоим адресам. "
        + "; ".join(failures)
        + ". Проверьте доступность API и сеть телефона."
    )
    return json.dumps({"status": "connected", "gemini": True, "langsearch": True, "anixart": True}, ensure_ascii=False)



PROFILE_COMMENT_CACHE_FILE = os.path.join(APP_DIR, "profile_comment_cache.json")


def _profile_comment_release_id(comment):
    """Extract the release ID from one entry returned by Anixart profile comments."""
    if not isinstance(comment, dict):
        return None
    for key in ("releaseId", "release_id", "releaseID", "animeId", "anime_id"):
        value = comment.get(key)
        if value is not None and str(value).isdigit():
            return str(int(value))
    for key in ("release", "releaseInfo", "release_info", "anime"):
        nested = comment.get(key)
        if isinstance(nested, dict):
            value = nested.get("id") or nested.get("releaseId") or nested.get("release_id")
            if value is not None and str(value).isdigit():
                return str(int(value))
        elif nested is not None and str(nested).isdigit():
            return str(int(nested))
    return None


def _get_profile_commented_release_ids(anixart, force_refresh=False):
    """Read the authenticated user's Anixart comment history, not just local files."""
    user_id = getattr(anixart, "user_id", None)
    if not user_id:
        raise RuntimeError("Anixart не сообщил ID авторизованного профиля; проверка повторов невозможна")
    cached = _read(PROFILE_COMMENT_CACHE_FILE, {})
    if not force_refresh and isinstance(cached, dict) and str(cached.get("user_id")) == str(user_id):
        try:
            age = datetime.now().astimezone() - datetime.fromisoformat(cached.get("checked_at", ""))
            if age.total_seconds() < 600:
                return {str(value) for value in cached.get("release_ids", [])}
        except (TypeError, ValueError):
            pass

    if not callable(getattr(anixart, "get_user_comments", None)):
        raise RuntimeError("В библиотеке Anixart отсутствует get_user_comments; безопасная проверка повторов невозможна")

    release_ids = set()
    seen_pages = set()
    for page in range(1000):
        response = anixart.get_user_comments(user_id=int(user_id), page=page)
        if not isinstance(response, dict) or response.get("code", 0) not in (0, None):
            raise RuntimeError("Не удалось прочитать комментарии профиля Anixart: " + str(response)[:250])
        content = response.get("content")
        if content is None:
            content = response.get("comments")
        if not isinstance(content, list):
            raise RuntimeError("Anixart вернул неизвестный формат истории комментариев профиля")
        if not content:
            break
        signature = tuple(str(item.get("id", "")) for item in content if isinstance(item, dict))
        if signature and signature in seen_pages:
            break
        if signature:
            seen_pages.add(signature)
        page_ids = {rid for rid in (_profile_comment_release_id(item) for item in content) if rid}
        if not page_ids and content:
            raise RuntimeError("Не удалось определить ID релизов в комментариях профиля; публикация остановлена для защиты от дублей")
        release_ids.update(page_ids)
    else:
        raise RuntimeError("Слишком много страниц комментариев профиля; проверка не завершена")

    _write(PROFILE_COMMENT_CACHE_FILE, {
        "user_id": str(user_id),
        "checked_at": datetime.now().astimezone().isoformat(),
        "release_ids": sorted(release_ids, key=lambda value: int(value)),
    })
    return release_ids


def _sync_profile_comments_to_history(anixart, history_path, force_refresh=False):
    """Merge server-side commented releases into collector history as a durable guard."""
    import collector
    profile_ids = _get_profile_commented_release_ids(anixart, force_refresh=force_refresh)
    history = collector.load_json(history_path)
    known = {str(item.get("id")) for item in history if isinstance(item, dict)}
    changed = False
    for release_id in sorted(profile_ids - known, key=lambda value: int(value)):
        history.append({
            "id": int(release_id),
            "source": "anixart_profile_comments",
            "profile_checked_at": datetime.now().astimezone().isoformat(),
        })
        changed = True
    if changed:
        collector.save_json(history_path, history)
    return profile_ids


def _assert_not_commented_in_profile(anixart, release_id):
    profile_ids = _get_profile_commented_release_ids(anixart, force_refresh=True)
    if str(int(release_id)) in profile_ids:
        raise ValueError("В профиле Anixart уже есть комментарий под этим тайтлом; повторная публикация отменена")

def collect_once(gemini_key, anixart_login, anixart_password, langsearch_key, max_new=1):
    configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key)
    import bot
    import collector
    _sync_profile_comments_to_history(bot.anixart, collector.HISTORY_FILE)
    count = collector.collect_releases(bot.anixart, max_new=max(1, min(int(max_new), 30)))
    return json.dumps({"status": "ok", "added": int(count or 0), "dashboard": dashboard()}, ensure_ascii=False)


def publish_draft(gemini_key, anixart_login, anixart_password, langsearch_key, index):
    """Publish one explicitly selected catalogue draft; never runs automatically."""
    configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key)
    import bot
    import collector
    drafts = collector.load_json(DRAFTS_FILE)
    position = int(index)
    if not isinstance(drafts, list) or position < 0 or position >= len(drafts):
        raise IndexError("Черновик не найден")
    draft = drafts[position]
    if draft.get("status") != "личный каталог":
        raise ValueError("Публиковать можно только готовые комментарии каталога")
    if draft.get("published_at"):
        raise ValueError("Этот комментарий уже опубликован")
    message = str(draft.get("comment") or "").strip()
    release_id = int(draft.get("id") or 0)
    if not message or not release_id:
        raise ValueError("В черновике отсутствует текст или ID релиза")
    _assert_not_commented_in_profile(bot.anixart, release_id)
    _assert_publish_allowed(drafts)
    response = bot.anixart.send_comment(message=message, release_id=release_id)
    if not isinstance(response, dict) or response.get("code") != 0:
        raise RuntimeError("Anixart не подтвердил публикацию: " + str(response)[:300])
    from datetime import datetime
    draft["published_at"] = datetime.now().astimezone().isoformat()
    _record_publish(draft["published_at"])
    draft["status"] = "личный каталог"
    collector.save_json(DRAFTS_FILE, drafts)
    return json.dumps({"status": "published", "release_id": release_id, "dashboard": dashboard()}, ensure_ascii=False)


def update_config_json(raw):
    changes = json.loads(raw)
    return json.dumps(update_config(changes), ensure_ascii=False)


SCHEDULE_STATE_FILE = os.path.join(APP_DIR, "schedule_state.json")

def _schedule_identity(config, now):
    from datetime import timedelta
    start_dt = datetime.strptime(config["schedule_start"], "%H:%M")
    end_dt = datetime.strptime(config["schedule_end"], "%H:%M")
    start_minute = start_dt.hour * 60 + start_dt.minute
    end_minute = end_dt.hour * 60 + end_dt.minute
    schedule_date = now.date()
    if start_minute > end_minute and now.hour * 60 + now.minute <= end_minute:
        schedule_date -= timedelta(days=1)
    return {
        "date": schedule_date.isoformat(),
        "start": config["schedule_start"],
        "end": config["schedule_end"],
        "minimum_target": int(config["daily_target"]),
        "maximum_target": int(config["daily_limit"]),
        "gap_min": 15,
        "gap_max": 15,
    }


def _build_schedule_state(config, now):
    """Choose daily slots separated by at least the configured 15-minute interval."""
    import random
    identity = _schedule_identity(config, now)
    start_dt = datetime.strptime(config["schedule_start"], "%H:%M")
    end_dt = datetime.strptime(config["schedule_end"], "%H:%M")
    start = start_dt.hour * 60 + start_dt.minute
    end = end_dt.hour * 60 + end_dt.minute
    duration = end - start if start <= end else 1440 - start + end
    target = random.randint(identity["minimum_target"], identity["maximum_target"])
    count = min(target, duration // 3 + 1)
    if count <= 0:
        slots = []
    else:
        gaps = [random.randint(identity["gap_min"], identity["gap_max"]) for _ in range(count - 1)]
        occupied = sum(gaps)
        slack = max(0, duration - occupied)
        first = random.randint(0, slack)
        slots = [first]
        for gap in gaps:
            slots.append(slots[-1] + gap)
    state = dict(identity)
    state.update({
        "target": target,
        "slots": slots,
        "attempted": [],
        "slot_results": {},
        "grace_minutes": 15,
        "last_attempt": None,
    })
    return state


def _get_schedule_state(config, now):
    identity = _schedule_identity(config, now)
    state = _read(SCHEDULE_STATE_FILE, {})
    if not isinstance(state, dict) or any(state.get(key) != value for key, value in identity.items()):
        state = _build_schedule_state(config, now)
        _write(SCHEDULE_STATE_FILE, state)
    # Legacy attempted entries only prove that an attempt was recorded, not
    # that the operation succeeded. Never display them as completed.
    results = state.setdefault("slot_results", {})
    legacy_attempted = set(state.get("attempted", []))
    for offset in legacy_attempted:
        key = str(int(offset))
        if key not in results:
            results[key] = {
                "status": "missed",
                "reason": "Старый журнал не содержит подтверждения успешного выполнения",
                "updated_at": now.isoformat(),
            }
    state.setdefault("grace_minutes", 15)
    if legacy_attempted:
        _write(SCHEDULE_STATE_FILE, state)
    return state


def _normalize_legacy_schedule_results(state, config, now):
    """Correct old false-success records created before publication was verified."""
    results = state.setdefault("slot_results", {})
    if not config.get("auto_publish_enabled"):
        return
    changed = False
    for record in results.values():
        if not isinstance(record, dict) or record.get("status") != "completed":
            continue
        if record.get("published") is True:
            continue
        try:
            added = int(record.get("added", 0))
        except (TypeError, ValueError):
            added = 0
        if added > 0:
            record.update({
                "status": "error",
                "attempts": max(1, int(record.get("attempts", 1) or 1)),
                "retry_at": now.isoformat(),
                "reason": "Черновик создан, но публикация не подтверждена; будет повторная попытка",
            })
        else:
            record.update({
                "status": "no_new",
                "reason": "Новых подходящих релизов не найдено (старый запуск)",
            })
        changed = True
    if changed:
        state["slot_results"] = results
        _write(SCHEDULE_STATE_FILE, state)


def get_schedule_plan_json():
    """Return today's plan with truthful persisted execution states."""
    from datetime import date, datetime, timedelta
    config = get_config()
    now = datetime.now().astimezone()
    state = _get_schedule_state(config, now)
    _normalize_legacy_schedule_results(state, config, now)
    results = state.setdefault("slot_results", {})
    start_dt = datetime.strptime(config["schedule_start"], "%H:%M")
    start_minute = start_dt.hour * 60 + start_dt.minute
    grace_minutes = int(state.get("grace_minutes", 15))
    items = []
    for offset in state.get("slots", []):
        offset = int(offset)
        minute = (start_minute + offset) % 1440
        slot_dt = _slot_datetime(config, now, offset)
        record = results.get(str(offset), {})
        status = record.get("status") if isinstance(record, dict) else None
        if status not in ("completed", "no_new", "running", "error", "missed"):
            if now > slot_dt:
                status = "queued"
            else:
                status = "planned" if now < slot_dt else "due"
        items.append({
            "time": "{:02d}:{:02d}".format(minute // 60, minute % 60),
            "offset": offset,
            "status": status,
            "reason": record.get("reason", "") if isinstance(record, dict) else "",
        })
    if results != state.get("slot_results", {}):
        state["slot_results"] = results
        _write(SCHEDULE_STATE_FILE, state)
    drafts = _read(DRAFTS_FILE, [])
    today = now.date().isoformat()
    published_today = sum(
        1 for item in drafts if isinstance(item, dict)
        and str(item.get("published_at", "")).startswith(today)
    )
    counts = {key: sum(1 for item in items if item["status"] == key)
              for key in ("completed", "no_new", "running", "error", "missed", "queued", "planned", "due")}
    return json.dumps({
        "date": today,
        "start": config["schedule_start"],
        "end": config["schedule_end"],
        "minimum_target": int(config["daily_target"]),
        "maximum_target": int(config["daily_limit"]),
        "target": int(state.get("target", len(items))),
        "daily_limit": int(config["daily_limit"]),
        "slots": items,
        "planned_count": len(items),
        "attempted_count": counts["completed"],
        "completed_count": counts["completed"],
        "running_count": counts["running"],
        "error_count": counts["error"],
        "missed_count": counts["missed"],
        "queued_count": counts["queued"],
        "published_today": published_today,
        "auto_collect_enabled": bool(config.get("auto_collect_enabled")),
        "auto_publish_enabled": bool(config.get("auto_publish_enabled")),
    }, ensure_ascii=False)

_SCHEDULE_EXECUTION_LOCK = None


def _schedule_execution_lock():
    import threading
    global _SCHEDULE_EXECUTION_LOCK
    if _SCHEDULE_EXECUTION_LOCK is None:
        _SCHEDULE_EXECUTION_LOCK = threading.RLock()
    return _SCHEDULE_EXECUTION_LOCK


def _slot_datetime(config, now, offset):
    from datetime import timedelta
    start_dt = datetime.strptime(config["schedule_start"], "%H:%M")
    anchor = now.replace(hour=start_dt.hour, minute=start_dt.minute,
                         second=0, microsecond=0)
    # For overnight windows, after midnight the active window began yesterday.
    end_dt = datetime.strptime(config["schedule_end"], "%H:%M")
    if start_dt.hour * 60 + start_dt.minute > end_dt.hour * 60 + end_dt.minute:
        if now.hour * 60 + now.minute <= end_dt.hour * 60 + end_dt.minute:
            anchor -= timedelta(days=1)
    return anchor + timedelta(minutes=int(offset))


def _scheduled_slot(config, now):
    """Run the oldest overdue slot first; never discard backlog just because the app slept."""
    state = _get_schedule_state(config, now)
    _normalize_legacy_schedule_results(state, config, now)
    results = state.setdefault("slot_results", {})
    for offset in state.get("slots", []):
        key = str(int(offset))
        record = results.get(key, {})
        status = record.get("status") if isinstance(record, dict) else None

        # Older versions marked every slot outside a 15-minute grace period as
        # missed. These scheduler-generated misses are not user-confirmed skips.
        if status == "missed" and isinstance(record, dict):
            reason = str(record.get("reason", ""))
            if reason.startswith("Время слота прошло") or reason.startswith("Пропущено: запуск не начался"):
                results.pop(key, None)
                record = {}
                status = None

        if status == "running":
            try:
                started_at = datetime.fromisoformat(record.get("started_at", ""))
                if now - started_at > __import__("datetime").timedelta(minutes=20):
                    attempts = int(record.get("attempts", 1))
                    results[key] = {
                        "status": "error", "attempts": attempts,
                        "retry_at": now.isoformat(),
                        "reason": "Предыдущий процесс завершился до записи результата",
                        "updated_at": now.isoformat(),
                    }
                    _write(SCHEDULE_STATE_FILE, state)
                    record = results[key]
                    status = "error"
                else:
                    continue
            except (TypeError, ValueError):
                continue

        if status in ("completed", "no_new", "missed"):
            continue
        if status == "error":
            attempts = int(record.get("attempts", 1)) if isinstance(record, dict) else 1
            if attempts >= 3:
                continue
            retry_at = record.get("retry_at") if isinstance(record, dict) else None
            try:
                if retry_at and now < datetime.fromisoformat(retry_at):
                    continue
            except (TypeError, ValueError):
                pass

        scheduled_at = _slot_datetime(config, now, offset)
        if now < scheduled_at:
            continue
        # Slots are sorted chronologically: drain the backlog oldest-first.
        _write(SCHEDULE_STATE_FILE, state)
        return int(offset), state, "due"

    _write(SCHEDULE_STATE_FILE, state)
    return None, state, "not_due"


def _publish_one_pending_draft(anixart, collector, drafts):
    """Publish a prepared draft independently of whether collection found a release."""
    publish_since = get_config().get("auto_publish_since")
    for item in drafts:
        if (not isinstance(item, dict) or item.get("status") != "личный каталог"
                or item.get("published_at") or not item.get("created_at")):
            continue
        try:
            if not publish_since or datetime.fromisoformat(item["created_at"]) < datetime.fromisoformat(publish_since):
                continue
        except (TypeError, ValueError):
            continue
        release_id = int(item.get("id") or 0)
        message = str(item.get("comment") or "").strip()
        if not release_id or not message:
            continue
        _assert_not_commented_in_profile(anixart, release_id)
        _assert_publish_allowed(drafts)
        response = anixart.send_comment(message=message, release_id=release_id)
        if not isinstance(response, dict) or response.get("code") != 0:
            raise RuntimeError("Anixart не подтвердил публикацию: " + str(response)[:240])
        published_at = datetime.now().astimezone().isoformat()
        item["published_at"] = published_at
        _record_publish(published_at)
        collector.save_json(DRAFTS_FILE, drafts)
        return True
    return False


def scheduled_cycle(gemini_key, anixart_login, anixart_password, langsearch_key):
    """Execute one due slot; collection and publishing are independent operations."""
    config = get_config()
    if not config.get("auto_collect_enabled"):
        return json.dumps({"status": "disabled"})
    import collector
    now = datetime.now().astimezone()
    with _schedule_execution_lock():
        slot, state, slot_status = _scheduled_slot(config, now)
        if slot_status != "due":
            return json.dumps({"status": slot_status})
        if slot is not None:
            previous = state.setdefault("slot_results", {}).get(str(slot), {})
            attempts = int(previous.get("attempts", 0)) + 1 if isinstance(previous, dict) else 1
            state.setdefault("slot_results", {})[str(slot)] = {
                "status": "running", "started_at": now.isoformat(),
                "executor": "scheduled", "attempts": attempts,
            }
            state["last_attempt"] = now.isoformat()
            _write(SCHEDULE_STATE_FILE, state)

    try:
        configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key)
        import bot
        added = 0
        collect_error = None
        if slot is not None:
            try:
                _sync_profile_comments_to_history(bot.anixart, collector.HISTORY_FILE)
                drafts_now = collector.load_json(DRAFTS_FILE)
                today = datetime.now().astimezone().date().isoformat()
                count_today = sum(
                    1 for item in drafts_now if isinstance(item, dict)
                    and item.get("date") == today and item.get("status") == "личный каталог"
                )
                target = int(state.get("target", config["daily_target"]))
                if count_today < target:
                    added = int(collector.collect_releases(bot.anixart, max_new=1) or 0)
            except Exception as exc:
                collect_error = type(exc).__name__ + ": " + str(exc)[:300]

        published = False
        publish_error = None
        if config.get("auto_publish_enabled"):
            try:
                pending = collector.load_json(DRAFTS_FILE)
                published = _publish_one_pending_draft(bot.anixart, collector, pending)
            except Exception as exc:
                publish_error = type(exc).__name__ + ": " + str(exc)[:300]

        if slot is not None:
            finished = datetime.now().astimezone()
            attempts = int(state.get("slot_results", {}).get(str(slot), {}).get("attempts", 1))
            if config.get("auto_publish_enabled"):
                if published:
                    record = {"status": "completed", "started_at": now.isoformat(),
                              "finished_at": finished.isoformat(), "added": added,
                              "published": True}
                elif collect_error or publish_error:
                    retry_at = (finished + __import__("datetime").timedelta(minutes=3 * attempts)).isoformat()
                    record = {"status": "error", "started_at": now.isoformat(),
                              "finished_at": finished.isoformat(), "attempts": attempts,
                              "retry_at": retry_at, "reason": collect_error or publish_error}
                else:
                    reason = ("Достигнута дневная цель сбора" if count_today >= target
                              else "Новых подходящих релизов не найдено")
                    record = {"status": "no_new", "started_at": now.isoformat(),
                              "finished_at": finished.isoformat(), "added": added,
                              "published": False, "reason": reason}
            elif collect_error:
                retry_at = (finished + __import__("datetime").timedelta(minutes=3 * attempts)).isoformat()
                record = {"status": "error", "started_at": now.isoformat(),
                          "finished_at": finished.isoformat(), "attempts": attempts,
                          "retry_at": retry_at, "reason": collect_error}
            elif added > 0:
                record = {"status": "completed", "started_at": now.isoformat(),
                          "finished_at": finished.isoformat(), "added": added,
                          "published": False}
            else:
                reason = ("Достигнута дневная цель сбора" if count_today >= target
                          else "Новых подходящих релизов не найдено")
                record = {"status": "no_new", "started_at": now.isoformat(),
                          "finished_at": finished.isoformat(), "added": 0,
                          "published": False, "reason": reason}
            state.setdefault("slot_results", {})[str(slot)] = record
            state.setdefault("attempted", [])
            if slot not in state["attempted"]:
                state["attempted"].append(slot)
            _write(SCHEDULE_STATE_FILE, state)

        status = "ok" if (published or (not config.get("auto_publish_enabled") and collect_error is None and added > 0)) else ("no_new" if collect_error is None and publish_error is None else "error")
        return json.dumps({
            "status": status, "added": added, "published": published,
            "collection_error": collect_error, "publication_error": publish_error,
            "dashboard": dashboard(),
        }, ensure_ascii=False)
    except Exception as exc:
        if slot is not None:
            state.setdefault("slot_results", {})[str(slot)] = {
                "status": "error", "started_at": now.isoformat(),
                "finished_at": datetime.now().astimezone().isoformat(),
                "reason": type(exc).__name__ + ": " + str(exc)[:300],
            }
            _write(SCHEDULE_STATE_FILE, state)
        return json.dumps({"status": "error", "message": type(exc).__name__ + ": " + str(exc)[:300]}, ensure_ascii=False)


def export_backup_json():
    """Export drafts, processing history and preferences; never export API secrets."""
    return json.dumps({
        "format": "anixart-studio-backup-v1",
        "created_at": datetime.now().astimezone().isoformat(),
        "config": get_config(),
        "drafts": _read(DRAFTS_FILE, []),
        "history": _read(HISTORY_FILE, []),
        "test_drafts": _read(TEST_DRAFTS_FILE, []),
        "test_history": _read(TEST_HISTORY_FILE, []),
    }, ensure_ascii=False, indent=2)

PUBLISH_STATE_FILE = os.path.join(APP_DIR, "publish_state.json")

def _assert_publish_allowed(drafts):
    from datetime import date, datetime, timedelta
    today = date.today().isoformat()
    published_today = sum(1 for item in drafts if isinstance(item, dict) and str(item.get("published_at", "")).startswith(today))
    if published_today >= int(get_config()["daily_limit"]):
        raise ValueError("Достигнут дневной лимит публикаций")
    state = _read(PUBLISH_STATE_FILE, {})
    last = state.get("last_published_at") if isinstance(state, dict) else None
    if last:
        try:
            elapsed = datetime.now().astimezone() - datetime.fromisoformat(last)
        except (TypeError, ValueError):
            elapsed = timedelta(days=1)
        required = timedelta(minutes=15)
        if elapsed < required:
            remaining = int((required - elapsed).total_seconds() // 60) + 1
            raise ValueError("Следующая публикация разрешена примерно через " + str(remaining) + " мин.")

def _record_publish(timestamp):
    _write(PUBLISH_STATE_FILE, {"last_published_at": timestamp})


def test_connections(gemini_key, anixart_login, anixart_password, langsearch_key):
    """Explicit user-triggered, minimal live check of all three providers."""
    configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key)
    import bot
    import requests
    results = {"anixart": "ok"}
    try:
        answer = bot.gemini.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents="Ответь одним словом: OK",
            config={"maxOutputTokens": 8},
        )
        results["gemini"] = "ok" if str(getattr(answer, "text", "")).strip() else "empty_response"
    except Exception as exc:
        results["gemini"] = type(exc).__name__ + ": " + str(exc)[:180]
    try:
        response = requests.post(
            "https://api.langsearch.com/v1/web-search",
            headers={"Authorization": "Bearer " + str(langsearch_key), "Content-Type": "application/json"},
            json={"query": "anime official news", "count": 1, "contents": {"text": False}, "freshness": "noLimit"},
            timeout=12,
        )
        if response.status_code >= 400:
            raise RuntimeError("HTTP " + str(response.status_code) + ": " + response.text[:160])
        results["langsearch"] = "ok"
    except Exception as exc:
        results["langsearch"] = type(exc).__name__ + ": " + str(exc)[:180]
    results["status"] = "ok" if all(results.get(key) == "ok" for key in ("anixart", "gemini", "langsearch")) else "incomplete"
    return json.dumps(results, ensure_ascii=False)


# Test comments use isolated files and never enter the normal drafts/history or daily counters.
TEST_DRAFTS_FILE = os.path.join(APP_DIR, "test_drafts.json")
TEST_HISTORY_FILE = os.path.join(APP_DIR, "test_history.json")


TEST_LAST_ATTEMPT_FILE = os.path.join(APP_DIR, "test_last_attempt.json")


def get_test_attempt_json():
    """Return persisted progress for the Android test-generation screen."""
    try:
        with open(TEST_LAST_ATTEMPT_FILE, "r", encoding="utf-8") as handle:
            value = json.load(handle)
        return json.dumps(value if isinstance(value, dict) else {}, ensure_ascii=False)
    except FileNotFoundError:
        return json.dumps({"status": "idle", "stage": "Ожидание запуска"}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"status": "error", "stage": "Не удалось прочитать состояние", "error": str(exc)[:300]}, ensure_ascii=False)


def generate_test_comment(gemini_key, anixart_login, anixart_password, langsearch_key):
    """Generate an isolated test draft and return actionable diagnostics."""
    import bot
    import collector
    import contextlib
    import io
    import time

    started = time.monotonic()
    stage = "подключение к сервисам"
    log = io.StringIO()
    old_drafts, old_history = collector.DRAFTS_FILE, collector.HISTORY_FILE
    attempt = {"started_at": datetime.now().astimezone().isoformat(),
               "status": "running", "stage": stage}
    _write(TEST_LAST_ATTEMPT_FILE, attempt)
    clear_api_diagnostics()  # в отчёте только события этого запуска
    _api_diagnostic("test_start")

    def on_bot_event(event, **fields):
        # Прогресс виден в окне генерации, остальные события сохраняются в диагностике.
        if event == "progress":
            attempt["stage"] = fields.get("text", "Выполняется обработка")
            _write(TEST_LAST_ATTEMPT_FILE, attempt)
        else:
            _api_diagnostic(event, **fields)

    bot.ON_EVENT = on_bot_event
    try:
        configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key)
        _api_diagnostic("stage", name="подключение к сервисам")
        stage = "синхронизация истории комментариев профиля"
        _api_diagnostic("stage", name=stage)
        attempt["stage"] = stage
        _write(TEST_LAST_ATTEMPT_FILE, attempt)
        collector.DRAFTS_FILE = TEST_DRAFTS_FILE
        collector.HISTORY_FILE = TEST_HISTORY_FILE
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            _sync_profile_comments_to_history(bot.anixart, TEST_HISTORY_FILE)
            before = collector.load_json(TEST_DRAFTS_FILE)
            before_ids = {str(item.get("id")) for item in before if isinstance(item, dict)}
            stage = "поиск релизов и подготовка комментария"
            _api_diagnostic("stage", name=stage)
            attempt["stage"] = stage
            _write(TEST_LAST_ATTEMPT_FILE, attempt)
            added = collector.collect_releases(bot.anixart, max_new=1)
        drafts = collector.load_json(TEST_DRAFTS_FILE)
        created = next((item for item in reversed(drafts)
                        if isinstance(item, dict) and str(item.get("id")) not in before_ids
                        and str(item.get("comment") or "").strip()), None)
        diagnostic = log.getvalue()[-5000:]
        if not created:
            lines = [line.strip() for line in diagnostic.splitlines() if line.strip()]
            if any("Исследование не удалось" in line for line in lines):
                reason = "Релизы найдены, но исследование или генерация комментария не прошли."
            elif any("Ошибка источника" in line or "Ошибка случайного поиска" in line for line in lines):
                reason = "Ошибка при получении кандидатов из Anixart. Подробности ниже."
            elif any("кандидатов=" in line for line in lines):
                reason = "Кандидаты получены, но не прошли проверки истории, данных релиза или источников."
            else:
                reason = "Сборщик не нашёл кандидатов. Проверьте разделы «Интересное» и «Обсуждаемое»."
            api_events = json.loads(get_api_diagnostics_json()).get("events", [])
            api_summary = json.dumps(api_events[-80:], ensure_ascii=False, indent=2)
            result = {"status": "error",
                      "message": reason + ("\n\nДиагностика:\n" + "\n".join(lines[-12:]) if lines else "")
                                 + _last_collector_checkpoint_text()
                                 + "\n\nAPI-запросы (без токенов и параметров URL):\n" + api_summary,
                      "stage": stage,
                      "elapsed_seconds": round(time.monotonic() - started, 1)}
            attempt.update({"status": "no_draft", "stage": stage,
                            "finished_at": datetime.now().astimezone().isoformat(),
                            "elapsed_seconds": result["elapsed_seconds"], "diagnostic": diagnostic})
            _write(TEST_LAST_ATTEMPT_FILE, attempt)
            return json.dumps(result, ensure_ascii=False)
        import uuid
        test_id = uuid.uuid4().hex
        created["test_id"] = test_id
        created["test_status"] = "generated"
        collector.save_json(TEST_DRAFTS_FILE, drafts)
        result = {"status": "ok", "test_id": test_id, "title": created.get("title", "Без названия"),
                  "comment": created.get("comment", ""), "release_id": created.get("id"),
                  "added": int(added or 0), "elapsed_seconds": round(time.monotonic() - started, 1)}
        _api_diagnostic("test_complete", status="ok",
                        elapsed_seconds=round(time.monotonic() - started, 1))
        attempt.update({"status": "ok", "stage": "готово",
                        "finished_at": datetime.now().astimezone().isoformat(),
                        "elapsed_seconds": result["elapsed_seconds"], "release_id": created.get("id")})
        _write(TEST_LAST_ATTEMPT_FILE, attempt)
        return json.dumps(result, ensure_ascii=False)
    except Exception as exc:
        diagnostic = log.getvalue()[-5000:]
        _api_diagnostic("test_complete", status="error", stage=stage,
                        error_type=type(exc).__name__, error=str(exc)[:240],
                        elapsed_seconds=round(time.monotonic() - started, 1))
        attempt.update({"status": "error", "stage": stage,
                        "finished_at": datetime.now().astimezone().isoformat(),
                        "error": type(exc).__name__ + ": " + str(exc)[:500],
                        "diagnostic": diagnostic})
        _write(TEST_LAST_ATTEMPT_FILE, attempt)
        api_events = json.loads(get_api_diagnostics_json()).get("events", [])
        api_summary = json.dumps(api_events[-80:], ensure_ascii=False, indent=2)
        return json.dumps({"status": "error",
                           "message": "Ошибка на этапе «" + stage + "»: " + type(exc).__name__ + ": " + str(exc)[:500]
                                       + _last_collector_checkpoint_text()
                                      + "\\n\\nAPI-запросы (без токенов и параметров URL):\\n" + api_summary,
                           "elapsed_seconds": round(time.monotonic() - started, 1)}, ensure_ascii=False)
    finally:
        bot.ON_EVENT = None
        bot.PROGRESS_PREFIX = ""
        collector.DRAFTS_FILE, collector.HISTORY_FILE = old_drafts, old_history

def publish_test_comment(gemini_key, anixart_login, anixart_password, langsearch_key, test_id):
    configure_bot(gemini_key, anixart_login, anixart_password, langsearch_key)
    import bot
    import collector
    drafts = collector.load_json(TEST_DRAFTS_FILE)
    item = next((entry for entry in drafts if isinstance(entry, dict) and entry.get("test_id") == str(test_id)), None)
    if not item:
        raise ValueError("Тестовый комментарий не найден")
    if item.get("test_status") == "published":
        raise ValueError("Тестовый комментарий уже опубликован")
    if not getattr(bot, "anixart", None):
        raise RuntimeError("Сессия Anixart не инициализирована; откройте тестовый раздел и подключите аккаунт заново")
    _assert_not_commented_in_profile(bot.anixart, int(item.get("id") or 0))
    response = bot.anixart.send_comment(message=str(item.get("comment") or ""), release_id=int(item.get("id") or 0))
    if not isinstance(response, dict) or response.get("code") != 0:
        raise RuntimeError("Anixart не подтвердил публикацию: " + str(response)[:300])
    item["test_status"] = "published"
    item["published_at"] = datetime.now().astimezone().isoformat()
    collector.save_json(TEST_DRAFTS_FILE, drafts)
    return json.dumps({"status": "published", "test_id": str(test_id), "title": item.get("title", "")}, ensure_ascii=False)
