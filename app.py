"""Поиск на торговой площадке Steam: открытые стили в Dota 2 и номера паттернов в CS2.

Запуск: python app.py  (сторонние библиотеки не нужны)
Программа только читает публичные данные: вход в Steam не нужен, покупок она не делает.
"""
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DOTA, CS = 570, 730
PATTERN, FLOAT = 1, 2  # номера свойств предмета CS2
PORT = 8570
MIN_GAP = 1.0  # минимум секунд между запросами к Steam
MARKET_URL = "https://steamcommunity.com/market/"
LOCKED = "(Locked)"
INDEX = Path(__file__).with_name("index.html")

_gate = threading.Lock()
_last_request = 0.0


class SteamError(Exception):
    """code: limited (ограничил запросы), busy (занят) или network (нет связи). Текст пишет страница."""
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


def steam_query(method, *params, path="actions", language="english"):
    """Вызывает тот же метод, которым пользуется страница маркета."""
    global _last_request
    url = MARKET_URL + path + "?" + urllib.parse.urlencode({"q": method, "qp": json.dumps(params)})
    request = urllib.request.Request(url, headers={
        "x-valve-request-type": "queryAction",
        "User-Agent": "Mozilla/5.0",
        "Accept-Language": {"ukrainian": "uk", "russian": "ru"}.get(language, "en"),  # без него Steam отвечает 429
        "Cookie": f"Steam_Language={language}",  # пометка (Locked) есть только в английском описании
    })
    with _gate:
        time.sleep(max(0.0, _last_request + MIN_GAP - time.monotonic()))
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)["data"]
        except urllib.error.HTTPError as e:
            raise SteamError("limited" if e.code == 429 else "busy", f"HTTP {e.code}") from e
        except OSError as e:
            raise SteamError("network", str(e)) from e
        except (ValueError, KeyError, TypeError) as e:
            raise SteamError("busy", str(e)) from e
        finally:
            _last_request = time.monotonic()
    code = data.get("eResult", data.get("success")) if isinstance(data, dict) else None
    if code != 1:  # у списка цен вместо кода приходит success: true, а True == 1
        raise SteamError("limited" if code == 84 else "busy", f"Steam: {code}")
    return data


def parse_styles(descriptions):
    """Возвращает [{'name', 'open'}] из блока 'Styles:' в описании предмета."""
    styles, inside = [], False
    for line in descriptions or []:
        text = line.get("value", "")
        if not inside:
            inside = text.strip() == "Styles:"
            continue
        # Строки стилей начинаются с пробела; первая строка без него закрывает блок.
        if not text.startswith(" ") or not text.strip():
            break
        name = text.strip()
        is_open = not name.endswith(LOCKED)
        styles.append({"name": name.removesuffix(LOCKED).strip(), "open": is_open})
    return styles


LOOKALIKE = str.maketrans("АВЕКМНОРСТУХІ", "ABEKMHOPCTYXI")  # кириллица, похожая на латиницу


def search_queries(text):
    """Пары (язык, запрос): местные названия Steam находит только на своём языке и без оружия с чертой."""
    text = re.sub(r"\s*\([^)]*\)\s*$", "", text).strip()
    _, bar, skin = (x.strip() for x in text.partition("|"))
    plain = " ".join(text.replace("|", " ").split())
    if not re.search("[а-яёіїєґ]", text, re.I):
        return [("english", plain)]
    latin = plain.upper().translate(LOOKALIKE)
    if not re.search("[А-ЯЁЇЄҐ]", latin):  # «АК-47», набранное кириллицей
        return [("english", latin)]
    if re.search("[іїєґ]", text, re.I):
        languages = ["ukrainian"]
    elif re.search("[ыэъё]", text, re.I):
        languages = ["russian"]
    else:
        languages = ["ukrainian", "russian"]
    texts = [skin] if bar and skin else [plain]
    first, _, rest = plain.partition(" ")
    if not bar and rest and re.search(r"\d", first):
        texts.append(rest)  # «М4А4 Фалак» → «Фалак»
    return [(language, t) for t in texts for language in languages]


def english_name(r):
    """Название без износа и StatTrak: strHash у Steam всегда английский."""
    if not r["asset_description"].get("market_bucket_group_id"):
        return r["strHash"]
    return re.sub(r"StatTrak™ |Souvenir |\s*\([^)]*\)$", "", r["strHash"])


def search_items(app, text):
    def ask(language, query):
        return steam_query("Search", {
            "appid": app, "strQuery": query, "start": 0, "count": 20, "filters": {}}, language=language)

    latin = " ".join(text.upper().translate(LOOKALIKE).split())
    weapon = latin.partition("|")[0].strip() if "|" in latin else latin.partition(" ")[0]
    for language, query in search_queries(text):
        data = ask(language, query)
        if data.get("results"):
            break
    names = [english_name(r) for r in data.get("results", [])]
    # Одна раскраска бывает на десятках скинов: если нужного оружия нет в первых 20, ищем его по-английски.
    if language != "english" and names and "|" in names[0] and re.search(r"\d", weapon) \
            and not any(weapon in n.upper() for n in names):
        exact = ask("english", f"{weapon} {names[0].partition('|')[2].strip()}")
        if exact.get("results"):
            data, language = exact, "english"
    items = []
    for r in data.get("results", []):
        d = r["asset_description"]
        group = d.get("market_bucket_group_id")  # в CS2 все степени износа лежат в одной группе
        english = english_name(r)
        local = (d.get("market_bucket_group_name") if group else d.get("market_name")) or english
        items.append({
            "id": group or r["strHash"],
            "name": english,
            "local": local if language != "english" and local != english else "",
            "count": r["cSellOrders"],
            "price": r["strMinSellSubtotal"],
            "type": d.get("type", ""),
            "icon": d.get("icon_url", ""),
        })
    if "|" in text:  # скины названного оружия показываем первыми
        items.sort(key=lambda i: weapon not in f"{i['name']} {i['local']}".upper().translate(LOOKALIKE))
    return items


def load_book(app, item):
    """Список [цена в центах, число лотов] от дешёвых к дорогим."""
    flat = steam_query("Load", app, item, path="orderbook")["data"]["rgCompactSellOrders"]
    return sorted(zip(flat[::2], flat[1::2]))


def load_page(app, item, start, find="", patterns=None, floats=None):
    """20 лотов с позиции start.

    find оставляет лоты, в описании которых есть эти слова; patterns и floats = (от, до) оставляют
    номера паттернов и износ CS2.
    """
    query = {"appid": app, "strItemName": item, "start": start,
             "filters": {}, "accessoryFilters": {}, "propertyFilters": {}}
    if find:
        query["strQuery"] = find
    if patterns:
        query["propertyFilters"][PATTERN] = {
            "property_id": PATTERN, "int_min": str(patterns[0]), "int_max": str(patterns[1])}
    if floats:
        query["propertyFilters"][FLOAT] = {
            "property_id": FLOAT, "float_min": floats[0], "float_max": floats[1]}
    data = steam_query("QueryListingsForItem", query)
    base = f"https://steamcommunity.com/market/listings/{app}/{urllib.parse.quote(item, safe='')}"
    lots = []
    for l in data.get("listings", []):
        d = l["description"]
        lot = {
            "id": l["listingid"],
            "cents": l["unPrice"] + l["unFee"],
            "price": l["strSubtotal"],
            "icon": d.get("icon_url", ""),
            "url": f"{base}?detail={l['listingid']}",
        }
        if app == CS:
            props = {p["propertyid"]: p for p in l["asset"].get("asset_properties", [])}
            pattern = props.get(PATTERN, {}).get("int_value")
            lot["name"] = d.get("market_hash_name", "")
            lot["pattern"] = None if pattern is None else int(pattern)
            lot["float"] = props.get(FLOAT, {}).get("float_value")
        else:
            lot["styles"] = parse_styles(d.get("descriptions"))
        lots.append(lot)
    return {"total": data.get("total_count", 0), "lots": lots}


def game(args):
    app = int(args["app"])
    if app not in (DOTA, CS):
        raise ValueError(f"app={app}")
    return app


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        args = dict(urllib.parse.parse_qsl(url.query))
        try:
            if url.path == "/":
                return self.reply(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/search":
                return self.reply_json(200, search_items(game(args), args["q"]))
            if url.path == "/api/book":
                return self.reply_json(200, load_book(game(args), args["item"]))
            if url.path == "/api/page":
                patterns = (int(args["from"]), int(args["to"])) if "from" in args else None
                floats = (float(args["ffrom"]), float(args["fto"])) if "ffrom" in args else None
                return self.reply_json(200, load_page(
                    game(args), args["item"], int(args.get("start", 0)), args.get("find", ""), patterns, floats))
            self.reply_json(404, {"error": "bad", "detail": url.path})
        except SteamError as e:
            self.reply_json(429 if e.code == "limited" else 502, {"error": e.code, "detail": str(e)})
        except (KeyError, ValueError) as e:
            self.reply_json(400, {"error": "bad", "detail": str(e)})

    def reply_json(self, status, data):
        self.reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def reply(self, status, body, content_type):
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass  # вкладку закрыли или поиск остановили

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # иначе в Windows две копии займут один порт


def main():
    address = f"http://127.0.0.1:{PORT}"
    show = "--no-browser" not in sys.argv
    sys.stdout.reconfigure(errors="replace")  # не падать, если вывод не умеет кириллицу
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Порт {PORT} занят: скорее всего, программа уже запущена. Адрес: {address}\n"
              f"Port {PORT} is busy, the program is probably already running.")
        if show:
            webbrowser.open(address)
        return
    print(f"Программа работает: {address}\nЧтобы закрыть её, закройте это окно.\n\n"
          f"Running at {address}\nClose this window to quit.", flush=True)
    if show:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
