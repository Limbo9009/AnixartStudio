import sys
sys.path.append("/data/data/com.termux/files/home/anixart.py/src")
import time
import random
import json
from anixart import Anixart

# ====== ЗАМЕНИ ЭТИ ТРИ СТРОКИ ======
GEMINI_KEY = ""
ANIXART_LOGIN = ""
ANIXART_PASSWORD = ""

# Реальные ID релизов
RELEASE_IDS = [20576]

# ====== GEMINI REST API (без google-genai/cryptography) ======
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

class GeminiAPIError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

class GeminiResponse:
    def __init__(self, text):
        self.text = text

class GeminiModels:
    def __init__(self, api_key):
        self.api_key = api_key

    def generate_content(self, model, contents, config=None):
        import json
        payload = {"contents": [{"parts": [{"text": contents}]}]}
        if config:
            payload["generationConfig"] = config
        request = Request(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + model + ":generateContent",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key
            },
            method="POST"
        )
        try:
            with urlopen(request, timeout=90) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise GeminiAPIError(error.code, detail[:500]) from error
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini не вернул кандидатов: " + str(data.get("promptFeedback", "")))
        parts = candidates[0].get("content", {}).get("parts", [])
        answer = "".join(str(part.get("text", "")) for part in parts)
        return GeminiResponse(answer)

class GeminiClient:
    def __init__(self, api_key):
        self.models = GeminiModels(api_key)

# ====== ИНИЦИАЛИЗАЦИЯ ======
gemini = None
anixart = None

def init_clients():
    global gemini, anixart
    gemini = GeminiClient(GEMINI_KEY)
    anixart = Anixart()
    anixart.login(login=ANIXART_LOGIN, password=ANIXART_PASSWORD)
    anixart.session.headers["User-Agent"] = (
        "AnixartApp/10.5-26101718 (Android 9; SDK 28; x86_64; ROG ASUS AI2201_B; ru)"
    )
    print("Клиенты инициализированы")



LAST_SOURCES = []

# Ограничения поиска. Бесплатный тариф LangSearch: 1 запрос/с, 60/мин, 1000/сутки.
MAX_SEARCH_QUERIES = 15
LANGSEARCH_MIN_INTERVAL = 1.1
_last_search_at = 0.0

ON_EVENT = None        # обработчик прогресса и диагностики, задаёт приложение
PROGRESS_PREFIX = ""   # "Релиз 2 из 5. ", задаёт collector


class ServiceError(RuntimeError):
    """Сбой ключа, квоты или сервиса: пробовать другие релизы бесполезно."""


def report(event, **fields):
    if ON_EVENT:
        if event == "progress":
            fields["text"] = PROGRESS_PREFIX + fields["text"]
        ON_EVENT(event, **fields)


def langsearch_request(request):
    """Один запрос к LangSearch с паузой под лимит и понятными ошибками."""
    global _last_search_at
    import json
    from urllib.error import HTTPError
    from urllib.request import urlopen

    for attempt in (1, 2):
        wait = _last_search_at + LANGSEARCH_MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_search_at = started = time.monotonic()
        try:
            with urlopen(request, timeout=20) as response:
                result = json.loads(response.read().decode("utf-8"))
            if str(result.get("code")) != "200":
                raise RuntimeError(
                    "LangSearch вернул ошибку: " +
                    str(result.get("message", "неизвестная ошибка"))
                )
        except Exception as e:
            status = e.code if isinstance(e, HTTPError) else None
            report("langsearch_error", status=status, error_type=type(e).__name__,
                   elapsed_seconds=round(time.monotonic() - started, 2))
            if status == 429 and attempt == 1:
                time.sleep(5)
                continue
            if status == 429:
                raise ServiceError("LangSearch HTTP 429: исчерпан лимит запросов") from e
            if status in (401, 403):
                raise ServiceError(f"LangSearch HTTP {status}: проверьте ключ") from e
            raise
        report("langsearch_end", elapsed_seconds=round(time.monotonic() - started, 2))
        return result


def generate_comment(title, description, alternate_titles=None):
    """Ищет релевантные материалы и передаёт их Gemini для анализа."""
    import os
    import json
    import time
    import re
    from pathlib import Path
    from urllib.request import Request

    global LAST_SOURCES
    LAST_SOURCES = []

    def normalize(value):
        value = (value or "").lower()
        value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
        return " ".join(value.split())

    title_key = normalize(title)

    aliases = {
        normalize("Гостиница Окко"): [
            "Гостиница Окко",
            "Waka Okami wa Shougakusei",
            "Okko's Inn",
            "若おかみは小学生"
        ],
        normalize("Красная Шапочка и дорожное убийство"): [
            "Красная Шапочка и дорожное убийство",
            "Akazukin, Tabi no Tochuu de Shitai to Deau"
        ]
    }

    if "магия и мускулы" in title_key:
        aliases[title_key] = [
            "Mashle",
            "Mashle: Magic and Muscles",
            "マッシュル"
        ]

    # GACHIAKUTA_ALIASES_V1
    if "гачиаку" in title_key:
        aliases[title_key] = [
            "Гачиакута",
            "Gachiakuta",
            "ガチアクタ"
        ]

    search_names = list(aliases.get(title_key, [title]))
    for candidate in (alternate_titles or []):
        candidate = str(candidate or "").strip()
        candidate_key = normalize(candidate)
        if candidate and candidate_key and all(normalize(existing) != candidate_key for existing in search_names):
            search_names.append(candidate)

    key = os.environ.get("LANGSEARCH_API_KEY")
    if not key:
        env_file = Path.home() / ".config/langsearch.env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("LANGSEARCH_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break

    if not key:
        raise RuntimeError("Не найден LANGSEARCH_API_KEY")

    if title_key in aliases:
        queries = [
            f'"{name}" anime official website official announcement sequel season'
            for name in search_names
        ]
    else:
        # READER_VALUE_SEARCH_V2: ищем пользу для читателя, а не только новости.
        queries = [
            f'"{title}" с какой главы читать мангу после аниме последний сезон',
            f'"{title}" где заканчивается аниме в манге глава том',
            f'"{title}" manga chapter after anime season finale source material',
            f'"{title}" anime adaptation covers which manga chapters volumes',
            f'"{title}" автор манги интересные факты интервью создание произведения',
            f'"{title}" первоисточник манга манхва ранобэ веб-новелла продолжение',
            f'"{title}" официальный анонс продолжения новый сезон'
        ]

    # Поиск по альтернативному/оригинальному названию из карточки Anixart.
    for alternate in search_names[1:4]:
        queries.append(f'"{alternate}" anime manga source material official')

    # JAPANESE_MEDIA_SEARCH_V1
    # Дополнительный поиск по японским новостным изданиям и издательствам.
    japanese_queries = [
        f'site:natalie.mu/comic "{title}" アニメ化 OR 続編 OR 第2期',
        f'site:oricon.co.jp "{title}" アニメ化 OR 続編 OR 第2期',
        f'site:dengekionline.com "{title}" アニメ化 OR 続編 OR 第2期',
        f'"{title}" アニメ化 公式発表 続編'
    ]

    for japanese_query in japanese_queries:
        if japanese_query not in queries:
            queries.append(japanese_query)

    # Поиск объявлений на сайтах крупных японских издательств.
    publisher_queries = [
        f'site:shueisha.co.jp "{title}" アニメ化 OR 続編',
        f'site:kodansha.co.jp "{title}" アニメ化 OR 続編',
        f'site:shogakukan.co.jp "{title}" アニメ化 OR 続編',
        f'site:group.kadokawa.co.jp "{title}" アニメ化 OR 続編'
    ]

    for publisher_query in publisher_queries:
        if publisher_query not in queries:
            queries.append(publisher_query)

    # Официальный поиск по новостям Гачиакуты.
    if "гачиаку" in title_key:
        gachiakuta_queries = [
            'site:gachiakuta-anime.com/news ガチアクタ 第2期 2027',
            'site:gachiakuta-anime.com ガチアクタ 続編 公式'
        ]
        for query_item in gachiakuta_queries:
            if query_item not in queries:
                queries.append(query_item)

    # MASHLE_OFFICIAL_SEARCH_V1
    # Отдельный поиск по официальным сайтам проекта.
    if "магия и мускулы" in title_key:
        official_queries = [
            'site:mashle.pw/news/ マッシュル 第3期 2027年1月9日',
            'site:aniplex.co.jp/lineup/mashle-3rd/ マッシュル 2027',
            'site:a1p.jp/works/mashle-03/ マッシュル'
        ]
        for official_query in official_queries:
            if official_query not in queries:
                queries.append(official_query)

    # Не больше MAX_SEARCH_QUERIES запросов на релиз: сначала официальные сайты
    # и общий поиск, затем site:-запросы с японским названием.
    official_markers = ("site:mashle.pw", "site:aniplex.co.jp",
                        "site:a1p.jp", "site:gachiakuta-anime.com")

    def query_priority(query):
        if query.startswith(official_markers):
            return 0
        if not query.startswith("site:"):
            return 1
        quoted = query.split('"')
        japanese = len(quoted) > 1 and re.search(r"[\u3040-\u30ff\u3400-\u9fff]", quoted[1])
        return 2 if japanese else 3

    queries = sorted(queries, key=query_priority)[:MAX_SEARCH_QUERIES]
    found = {}
    failed_in_row = 0

    for number, query in enumerate(queries, 1):
        report("progress", text=f"Поиск источников: {number} из {len(queries)}")
        payload = {
            "query": query,
            "count": 5,
            "contents": {"text": True},
            "freshness": "noLimit"
        }

        request = Request(
            "https://api.langsearch.com/v1/web-search",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json"
            },
            method="POST"
        )

        try:
            result = langsearch_request(request)
        except ServiceError:
            raise
        except Exception as e:
            # Один неудачный запрос не отменяет релиз, три подряд отменяют запуск.
            failed_in_row += 1
            if failed_in_row >= 3:
                raise ServiceError(
                    f"LangSearch не отвечает: {type(e).__name__}: {e}"
                ) from e
            continue
        failed_in_row = 0

        pages = (
            result.get("data", {})
            .get("webPages", {})
            .get("value", [])
        )

        for page in pages:
            url = page.get("url")
            page_text = page.get("text") or ""
            page_title = page.get("name") or ""

            if not url or not page_text.strip():
                continue

            # SOURCE_TITLE_MATCH_V3: совпадение только по заголовку/URL,
            # а не по случайному упоминанию названия в тексте страницы.
            def matches_release_name(value):
                normalized = normalize(value)
                surface_words = set(normalized.split())
                for candidate in search_names:
                    candidate_key = normalize(candidate)
                    words = [word for word in candidate_key.split() if len(word) >= 3]
                    if not words:
                        continue
                    if len(words) == 1:
                        if words[0] in surface_words:
                            return True
                    else:
                        matched = sum(1 for word in words if word in surface_words)
                        required = max(2, int(len(words) * 0.60 + 0.999))
                        if matched >= required:
                            return True
                return False

            # Prefer a title/URL match. Body matching is a fallback for articles
            # published under an official English/Japanese title while the catalog
            # uses a Russian title; Gemini still verifies that the page is about
            # this exact work before using any fact.
            relevant = (
                matches_release_name(page_title + " " + url)
                or matches_release_name(page_text[:5000])
            )

            if not relevant:
                continue

            if url not in found:
                found[url] = {
                    "title": page_title,
                    "url": url,
                    "date": page.get("datePublished", ""),
                    "text": page_text[:4500]
                }

    from urllib.parse import urlparse

    official_domains = {
        "mashle.pw",
        "a1p.jp",
        "aniplex.co.jp",
        "gachiakuta-anime.com",
        "shueisha.co.jp",
        "mangaplus.shueisha.co.jp",
        "viz.com",
        "kodansha.co.jp",
        "shogakukan.co.jp",
        "kadokawa.co.jp",
        "group.kadokawa.co.jp"
    }

    trusted_media = {
        "animenewsnetwork.com",
        "crunchyroll.com",
        "oricon-group.com",
        "oricon.co.jp",
        "mantan-web.jp",
        "natalie.mu",
        "dengekionline.com",
        # Дополнительные редакционные СМИ, найденные LangSearch.
        "cybersport.ru",
        "kanobu.ru",
        "sport-express.net",
        "ixbt.games",
        "lenta.ru",
        "kinoafisha.info",
        # Дополнительные редакционные площадки; факты всё равно проверяет Gemini.
        "dtf.ru",
        "metaratings.ru",
        "animeon.life",
        "kinoryad.ru"
    }

    def source_host(source):
        # hostname убирает порт, userinfo и завершающую точку; www/subdomains
        # обрабатываются одинаково для всех доверенных доменов.
        return (urlparse(source["url"]).hostname or "").lower().rstrip(".")

    def domain_matches(host, domains):
        return any(host == domain or host.endswith("." + domain) for domain in domains)

    def source_tier(source):
        host = source_host(source)
        if domain_matches(host, official_domains):
            return 0
        if domain_matches(host, trusted_media):
            return 1
        return None

    # SOURCE_QUALITY_FILTER_V2
    # Исключаем каталоги, справочники, главные страницы и карточки товаров.
    def is_catalog_or_product_page(source):
        url = source["url"].lower()
        title_text = source["title"].lower()
        parsed_url = urlparse(url)
        path_part = parsed_url.path.lower()
        host = parsed_url.netloc.lower()

        # Исключаем страницы-списки новостей, а не отдельные публикации.
        if path_part.rstrip("/") == "/news":
            query = parsed_url.query.lower()
            if "page=" in query or "tag=" in query:
                return True
        if host.startswith("www."):
            host = host[4:]

        blocked_paths = (
            "/titles/",
            "/comic/products/",
            "/products/",
            "/books/",
            "/book/",
            "/catalog/",
            "/items/",
            "/item/",
            # "/anime/" намеренно не блокируем целиком:
            # редакционные статьи (например, DTF) тоже могут иметь такой URL-путь.
            "/featured/",
            "/tag/",
            "/tags/",
            "/category/",
            "/categories/",
            "/gallery/",
            "/galleries/",
            "/images/",
            "/videos/",
            "/video/"
        )

        blocked_title_terms = (
            "製品詳細",
            "商品詳細",
            "既刊・関連作品一覧",
            "関連作品一覧",
            "コミックス一覧",
            "単行本一覧",
            "product details",
            "volume list",
            "manga volumes"
        )

        if not path_part or path_part == "/":
            return True

        if any(part in path_part for part in blocked_paths):
            return True

        if any(term in title_text for term in blocked_title_terms):
            return True

        # Для издательств оставляем только страницы новостей и пресс-релизов.
        publisher_domains = (
            "shueisha.co.jp",
            "mangaplus.shueisha.co.jp",
            "viz.com",
            "kodansha.co.jp",
            "shogakukan.co.jp",
            "kadokawa.co.jp",
            "group.kadokawa.co.jp"
        )

        is_publisher = any(
            host == domain or host.endswith("." + domain)
            for domain in publisher_domains
        )

        if is_publisher:
            allowed_news_paths = (
                "/news/",
                "/news/",
                "/topics/",
                "/release/",
                "/press/",
                "/information/"
            )
            if not any(part in path_part for part in allowed_news_paths):
                return True

        return False

    # Разделяем доверие к домену и пригодность конкретной страницы:
    # редакционная статья не должна ошибочно называться недоверенным доменом.
    trusted_candidates = [
        source for source in found.values()
        if source_tier(source) is not None
    ]
    catalog_rejected = [
        source for source in trusted_candidates
        if is_catalog_or_product_page(source)
    ]
    sources = [
        source for source in trusted_candidates
        if not is_catalog_or_product_page(source)
    ]

    # SOURCE_DEDUP_V2
    # Убираем только технические параметры и якоря.
    # Идентификаторы публикаций, например ?id=123, сохраняем.
    from urllib.parse import parse_qsl, urlencode

    unique_sources = {}
    for source in sources:
        parsed = urlparse(source["url"])
        kept_params = [
            (key, value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.lower().startswith("utm_")
            and key.lower() not in ("ref", "place", "ref_cd")
        ]
        clean_url = parsed._replace(
            query=urlencode(kept_params),
            fragment=""
        ).geturl().rstrip("/")

        if clean_url not in unique_sources:
            unique_sources[clean_url] = source

    sources = list(unique_sources.values())

    # Сначала публикации с явными признаками анонса продолжения.
    continuation_terms = (
        "第2期", "第3期", "続編", "制作決定",
        "放送決定", "2027年放送", "second season",
        "third season", "season 2", "season 3",
        "sequel", "second cour"
    )

    def continuation_priority(source):
        text = (
            source["title"] + " " +
            source["url"] + " " +
            source.get("text", "")
        ).lower()
        return 0 if any(
            term.lower() in text
            for term in continuation_terms
        ) else 1

    sources.sort(key=lambda source: (
        source_tier(source),
        continuation_priority(source)
    ))
    sources = sources[:12]

    LAST_SOURCES = [
        {
            "title": source["title"],
            "url": source["url"],
            "date": source["date"]
        }
        for source in sources
    ]

    # Комментарий без проверенных источников collector всё равно отбрасывает.
    # При пустом результате выводим диагностику: какие релевантные сайты нашёл поиск,
    # чтобы можно было расширить whitelist только после проверки качества доменов.
    if not sources:
        from collections import Counter

        if trusted_candidates:
            blocked_hosts = Counter(source_host(source) or "(без домена)" for source in catalog_rejected)
            examples = " | ".join(
                f'{source["title"][:100]} — {source["url"][:220]}'
                for source in catalog_rejected[:6]
            )
            hosts_text = ", ".join(
                f"{host} ({count})" for host, count in blocked_hosts.most_common(12)
            )
            raise RuntimeError(
                "Найдены доверенные домены, но все их страницы отсеяны фильтром "
                "каталогов/типов страниц. "
                f"Отклонено страниц: {len(catalog_rejected)}; домены: {hosts_text}. "
                f"Примеры: {examples}"
            )

        candidate_hosts = Counter(source_host(source) or "(без домена)" for source in found.values())
        candidate_examples = [
            f'{source["title"][:100]} — {source["url"][:220]}'
            for source in list(found.values())[:6]
        ]
        if candidate_hosts:
            hosts_text = ", ".join(
                f"{host} ({count})" for host, count in candidate_hosts.most_common(12)
            )
            examples_text = " | ".join(candidate_examples)
            raise RuntimeError(
                "Нет доверенных источников по релизу. "
                f"LangSearch нашёл {len(found)} релевантных страниц; "
                f"домены вне белого списка: {hosts_text}. "
                f"Примеры: {examples_text}"
            )

        raise RuntimeError(
            "LangSearch не вернул релевантных страниц с текстом для этого релиза. "
            "Проверь поисковые запросы, название тайтла и ответ LangSearch."
        )

    research = json.dumps(sources, ensure_ascii=False, indent=2)

    prompt = f"""
Ты — исследователь аниме и первоисточников. Подготовь короткий, естественный комментарий на русском языке для зрителя Anixart.

Тайтл: {title}
Альтернативные/оригинальные названия из карточки: {", ".join(search_names[1:]) or "не указаны"}
Описание каталога: {description}
Найденные материалы и источники:
{research}

ГЛАВНАЯ ЦЕЛЬ — ПОЛЕЗНЫЙ КОММЕНТАРИЙ ДЛЯ ЗРИТЕЛЯ ИЛИ ЧИТАТЕЛЯ, А НЕ НОВОСТНАЯ СВОДКА.
Пользователь уже видит в карточке Anixart название, описание, тип релиза и обычные сведения. Не повторяй их в комментарии.
ОБЯЗАТЕЛЬНОЕ ПРАВИЛО НОВИЗНЫ: комментарий должен добавлять конкретную проверяемую информацию, которой нет в описании каталога. Не пересказывай синопсис, завязку, характеры и события, уже описанные в карточке, даже другими словами. Подойдут, например, сведения об авторе и его других работах, названии и исполнителе опенинга/эндинга, истории публикации, особенностях адаптации или подтверждённом продолжении первоисточника. Новая деталь должна быть прямо отражена в final_comment. Если такой детали нет в источниках, откажись от комментария.

СНАЧАЛА ИЩИ ПРАКТИЧЕСКУЮ ИНФОРМАЦИЮ:
1. При наличии аниме-адаптации найди первоисточник и проверь, с какой главы/тома/части можно продолжить после последнего вышедшего сезона. Это приоритет №1.
2. Сверь конец именно последнего вышедшего сезона с первоисточником. Учитывай пропуски, перестановки, объединение и изменение событий, разные издания и нумерацию глав. Не называй точную главу без надёжного подтверждения.
3. Если точное место продолжения подтвердить нельзя, найди другой конкретный интересный факт о произведении, авторе, публикации, первоисточнике или особенностях адаптации. Он должен быть полезен или любопытен аудитории, а не просто новостью о премьере.
4. Статус нового сезона упоминай только дополнительно, если он важен. Сам по себе анонс, дата премьеры, трейлер, название студии или число серий НЕ являются подходящим комментарием.
5. Если у тайтла нет аниме-адаптации, не выдумывай главу «после аниме»: найди интересный подтверждённый факт о произведении либо отклони результат.
6. В комментарии обязательно должна быть хотя бы одна конкретная полезная вещь: подтверждённое место продолжения первоисточника ИЛИ конкретный интересный факт. Если источники этого не подтверждают — откажись от комментария.

ПРОВЕРКА КОНТЕКСТА:
- Каждый источник должен относиться именно к этому произведению, а не к одноимённому или похожему тайтлу.
- Для рекомендации главы нужны источники, позволяющие сопоставить финал последнего сезона и главу/том первоисточника. Статьи о премьере или трейлере недостаточно.
- Не подменяй сведения о манге новостями об аниме и наоборот.
- Не используй заголовки и сниппеты как единственное доказательство: проверяй переданный текст публикации.

ПРИОРИТЕТ ИСТОЧНИКОВ:
- Сначала официальные сайты аниме, издателей, журналов, авторов и правообладателей.
- Затем надёжные профильные издания и базы, если их сведения можно сопоставить.
- Проверяй содержание найденных публикаций, а не только заголовки и сниппеты.
- Различай официальные сведения, редакционные справки и пользовательские обсуждения.
- Не используй слухи, фанатские догадки и пересказы без подтверждения как доказательство.
- Если источники расходятся, отметь неопределённость. Не выбирай удобную версию без оснований.

СТРОГИЙ ЗАПРЕТ НА ВЫДУМЫВАНИЕ:
- Не придумывай число сезонов или серий, даты, анонсы, статус производства, названия первоисточника, главы, тома и факты.
- Не называй точную главу, если найденные материалы не позволяют надёжно сопоставить финал последнего сезона с первоисточником.
- Если глава не подтверждена, честно напиши, что точное место продолжения установить не удалось.
- Отсутствие найденного анонса не означает отмену.
- Не делай вывод, что продолжения не будет, только потому что новостей нет.
- Не переноси статус манги на аниме и наоборот.
- Не представляй будущую дату как уже состоявшуюся премьеру.

ФОРМАТ РЕЗУЛЬТАТА ДЛЯ ПРОГРАММЫ:
Верни один JSON-объект без Markdown и без текста до/после него со следующими полями:
{{
  "released_seasons": "подтверждённое число или неизвестно",
  "released_episodes": "подтверждённое число или неизвестно",
  "next_season_status": "анонсирован / в производстве / дата объявлена / не подтверждён / неизвестно",
  "source_type": "манга / манхва / маньхуа / ранобэ / веб-новелла / другое / неизвестно",
  "continuation": "точная глава/том и короткое обоснование либо неизвестно",
  "interesting_fact": "один проверяемый факт либо пустая строка",
  "new_information": "конкретная новая деталь, которой нет в описании каталога и которая явно отражена в final_comment",
  "confidence": "high / medium / low",
  "all_claims_supported": "yes / no",
  "final_comment": "готовый комментарий"
}}
Все значения должны быть строками. Если источников недостаточно, ставь confidence low и не заполняй пробелы догадками.
В all_claims_supported укажи yes ТОЛЬКО если каждое конкретное фактическое утверждение в final_comment прямо подтверждается текстом хотя бы одного переданного релевантного источника. Если хотя бы одно утверждение не подтверждено, укажи no.
Игнорируй источники, если ни в заголовке, ни в URL, ни в содержании публикации нет названия этого произведения или одного из указанных альтернативных названий. Если название встречается только в тексте, проверь контекст: публикация должна быть именно об этом произведении, а не просто случайно упоминать его.
Если тип релиза по названию и описанию — игра, фильм или другой формат, не приписывай ему статус аниме/сериала и не выдумывай дату премьеры адаптации.

ТРЕБОВАНИЯ К ГОТОВОМУ КОММЕНТАРИЮ:
- Только русский язык, естественная речь обычного зрителя/читателя, обычно 1–3 коротких предложения.
- Начни с практической пользы: с какой главы/тома продолжить первоисточник — только если это надёжно подтверждено.
- Если глава не подтверждена, расскажи один конкретный интересный факт о произведении, авторе, первоисточнике или адаптации.
- Не пиши о датах премьер, трейлерах, студиях, числе серий и обычных анонсах как о главной теме: эта информация уже есть в приложении.
- Не делай комментарий только из статуса нового сезона. Он допустим лишь дополнением к полезному факту/рекомендации.
- Если нет подтверждённой главы и интересного факта, верни confidence low, all_claims_supported no и final_comment пустой.
- Заполни new_information одной конкретной новой деталью, отсутствующей в описании каталога и явно присутствующей в final_comment. Если комментарий лишь перефразирует описание, new_information оставь пустым и отклони результат.
- Не копируй пример, подстраивай формулировку под конкретное произведение.
- Не пиши сухую сводку и не перечисляй все найденные данные подряд.

БЕЗ СПОЙЛЕРОВ:
- Не раскрывай события серий и глав, сюжетные повороты, концовки, тайны и судьбы персонажей.
- Не пересказывай будущие сюжетные арки. Можно назвать номер главы/тома, но нельзя описывать, что в них произойдёт.
- При малейшем сомнении убери деталь, которая может быть спойлером.

ДОПОЛНИТЕЛЬНЫЕ ОГРАНИЧЕНИЯ:
- Не вставляй ссылки, URL, названия поисковых систем или фразы «по данным источника».
- Без мата, оскорблений, травли и искусственных ошибок.
- Не используй шаблонные фразы вроде «поклонники с нетерпением ждут».
- Не добавляй неподтверждённые личные впечатления от просмотра.
- Верни JSON строго по указанной структуре. Экранируй кавычки внутри строк по правилам JSON.
"""

    import time

    retry_delays = (5, 10, 20)
    for attempt in range(4):
        report("progress", text="Gemini пишет комментарий")
        started = time.monotonic()
        try:
            response = gemini.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config={"temperature": 0.2}
            )
            report("gemini_end", elapsed_seconds=round(time.monotonic() - started, 2))
            break
        except (GeminiAPIError, URLError, TimeoutError) as error:
            status = getattr(error, "code", None)
            retryable = isinstance(error, (URLError, TimeoutError)) or status in (
                408, 429, 500, 502, 503, 504
            )
            report("gemini_error", status=status, error_type=type(error).__name__,
                   elapsed_seconds=round(time.monotonic() - started, 2))
            if not retryable or attempt == 3:
                if isinstance(error, GeminiAPIError) and status in (
                    400, 401, 403, 404, 408, 429, 500, 502, 503, 504
                ):
                    raise ServiceError(str(error)[:300]) from error
                raise
            delay = retry_delays[attempt]
            error_label = f"HTTP {status}" if status else type(error).__name__
            print(
                f"Gemini временно недоступен ({error_label}). "
                f"Повтор {attempt + 2}/4 через {delay} сек.",
                flush=True
            )
            time.sleep(delay)

    raw_result = (response.text or "").strip()
    if not raw_result:
        raise RuntimeError("Gemini вернул пустой комментарий")

    # The model returns a structured research record; publish only its final_comment.
    try:
        json_text = raw_result
        if json_text.startswith("```"):
                        json_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", json_text, flags=re.IGNORECASE)
        research_result = json.loads(json_text)
    except (ValueError, TypeError) as error:
        raise RuntimeError("Gemini вернул некорректный структурированный ответ") from error

    if not isinstance(research_result, dict):
        raise RuntimeError("Gemini вернул ответ неожиданного формата")
    comment = str(research_result.get("final_comment") or "").strip()
    if not comment:
        raise RuntimeError("Gemini не сформировал готовый комментарий")

    confidence = str(research_result.get("confidence") or "").strip().lower()
    claims_supported = str(
        research_result.get("all_claims_supported") or ""
    ).strip().lower()
    if confidence not in ("high", "medium"):
        raise RuntimeError(
            "Комментарий отклонён: низкая или неуказанная уверенность исследования"
        )
    if claims_supported != "yes":
        raise RuntimeError(
            "Комментарий отклонён: не все фактические утверждения подтверждены источниками"
        )

    # READER_VALUE_GATE_V2: премьера/трейлер сами по себе не дают пользы читателю.
    continuation_value = str(research_result.get("continuation") or "").strip().lower()
    interesting_fact_value = str(research_result.get("interesting_fact") or "").strip()
    unknown_continuation = continuation_value in (
        "", "неизвестно", "unknown", "не удалось установить",
        "не подтверждено", "нет данных"
    )
    # Музыка, авторы, история публикации и другие новые детали тоже считаются
    # интересным фактом. Не требуем отдельного заполнения interesting_fact,
    # если Gemini уже указал конкретную new_information.
    new_information = str(research_result.get("new_information") or "").strip()
    if unknown_continuation and not interesting_fact_value and not new_information:
        raise RuntimeError(
            "Комментарий отклонён: не найдено подтверждённого продолжения "
            "или конкретной новой детали"
        )

    # READER_VALUE_GATE_V3: требуем конкретную деталь сверх описания карточки.
    new_information = str(research_result.get("new_information") or "").strip()
    if not new_information:
        raise RuntimeError(
            "Комментарий отклонён: не указана новая информация сверх описания тайтла"
        )

    def content_tokens(value):
        return {
            token for token in re.findall(r"[a-zа-яё0-9]{3,}", str(value).lower())
            if token not in {
                "это", "этот", "эта", "эти", "его", "её", "для", "или",
                "что", "как", "при", "над", "под", "после", "перед",
                "the", "and", "for", "with", "from"
            }
        }

    description_tokens = content_tokens(description)
    novelty_tokens = content_tokens(new_information)
    comment_tokens = content_tokens(comment)
    genuinely_new_tokens = novelty_tokens - description_tokens
    if len(genuinely_new_tokens) < 2:
        raise RuntimeError(
            "Комментарий отклонён: новая деталь совпадает с описанием тайтла"
        )
    if len(genuinely_new_tokens & comment_tokens) < 2:
        raise RuntimeError(
            "Комментарий отклонён: заявленная новая деталь не отражена в тексте комментария"
        )

    LAST_RESEARCH = research_result

    # FINAL_COMMENT_SAFETY_V1
    # Не пропускаем ссылки и очевидную ненормативную лексику.
    import re

    if re.search(
        r"(https?://|www\\.|[a-z0-9-]+\\.(com|ru|net|org|io|tv|jp)\\b)",
        comment,
        flags=re.IGNORECASE
    ):
        raise RuntimeError("Комментарий отклонён: обнаружена ссылка или адрес сайта")

    forbidden_words = re.compile(
        r"(?<!\\w)(?:"
        r"бля(?:д|ть|тств)?\\w*|"
        r"еба\\w*|"
        r"ёба\\w*|"
        r"пизд\\w*|"
        r"хуй\\w*|"
        r"хуе\\w*|"
        r"мудак\\w*|"
        r"мудил\\w*|"
        r"урод\\w*|"
        r"дебил\\w*|"
        r"кретин\\w*|"
        r"тупица|"
        r"идиот\\w*|"
        r"сволоч\\w*"
        r")(?!\\w)",
        flags=re.IGNORECASE
    )

    if forbidden_words.search(comment):
        raise RuntimeError("Комментарий отклонён: обнаружена грубая или оскорбительная лексика")

    print(f"LangSearch: найдено релевантных источников — {len(LAST_SOURCES)}")
    print("Gemini: анализ завершён.")
    return comment

def format_personal_note(title, personal_impression):
    if not gemini:
        raise RuntimeError("Сначала вызови init_clients()")

    prompt = f"""Оформи личное впечатление зрителя в короткую заметку.

Название: {title}
Реальное впечатление зрителя: {personal_impression}

Правила:
- Сохрани только мысли и факты, указанные зрителем.
- Не придумывай события, эмоции, оценки и подробности.
- Не добавляй опыт просмотра, которого зритель не описывал.
- Напиши на русском языке, в одном или двух предложениях.
- Если впечатление слишком короткое, не дополняй его выдумками.
- Верни только текст заметки."""

    response = gemini.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )
    return response.text.strip()


if __name__ == "__main__":
    init_clients()
    # ====== ЦИКЛ ======
    for rid in RELEASE_IDS:
        try:
            info = anixart.get_release_info(release_id=rid)
            title = info.get("title_ru") or info.get("title", f"Release {rid}")
            description = info.get("description", "")[:500]

            comment = generate_comment(title, description)
            print(f"[{rid}] {title}")
            print(f"  → {comment}")

            result = anixart.send_comment(message=comment, release_id=rid)
            print(f"  Ответ сервера: {result}")

            delay = random.randint(120, 480)
            print(f"  Ждём {delay} сек...\n")
            time.sleep(delay)

        except Exception as e:
            print(f"[{rid}] Ошибка: {e}")
            time.sleep(60)
