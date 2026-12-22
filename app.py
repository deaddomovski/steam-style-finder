"""Поиск лотов Dota 2 с открытыми стилями на торговой площадке Steam.

Запуск: python app.py  (сторонние библиотеки не нужны)
Программа только читает публичные данные: вход в Steam не нужен, покупок она не делает.
"""
import json
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APPID = 570
PORT = 8570
MIN_GAP = 1.0  # минимум секунд между запросами к Steam
MARKET_URL = "https://steamcommunity.com/market/"
LOCKED = "(Locked)"
INDEX = Path(__file__).with_name("index.html")

_gate = threading.Lock()
_last_request = 0.0


class SteamError(Exception):
    def __init__(self, message, limited=False):
        super().__init__(message)
        self.limited = limited


def steam_query(method, *params, path="actions"):
    """Вызывает тот же метод, которым пользуется страница маркета."""
    global _last_request
    url = MARKET_URL + path + "?" + urllib.parse.urlencode({"q": method, "qp": json.dumps(params)})
    request = urllib.request.Request(url, headers={
        "x-valve-request-type": "queryAction",
        "User-Agent": "Mozilla/5.0",
        "Accept-Language": "en",  # пометка (Locked) есть именно в английском описании
    })
    with _gate:
        time.sleep(max(0.0, _last_request + MIN_GAP - time.monotonic()))
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)["data"]
        except urllib.error.HTTPError as e:
            raise SteamError(f"Steam ответил HTTP {e.code}", limited=e.code == 429) from e
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise SteamError(f"Не удалось получить данные Steam: {e}") from e
        finally:
            _last_request = time.monotonic()
    code = data.get("eResult", data.get("success")) if isinstance(data, dict) else None
    if code != 1:  # у списка цен вместо кода приходит success: true, а True == 1
        raise SteamError(f"Steam ответил кодом {code}", limited=code == 84)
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


def search_items(text):
    data = steam_query("Search", {
        "appid": APPID, "strQuery": text, "start": 0, "count": 20, "filters": {}})
    return [{
        "name": r["strHash"],
        "count": r["cSellOrders"],
        "price": r["strMinSellSubtotal"],
        "type": r["asset_description"].get("type", ""),
        "icon": r["asset_description"].get("icon_url", ""),
    } for r in data.get("results", [])]


def load_book(item):
    """Список [цена в центах, число лотов] от дешёвых к дорогим."""
    flat = steam_query("Load", APPID, item, path="orderbook")["data"]["rgCompactSellOrders"]
    return sorted(zip(flat[::2], flat[1::2]))


def load_page(item, start, find=""):
    """20 лотов с позиции start; find оставляет лоты, в описании которых есть эти слова."""
    query = {"appid": APPID, "strItemName": item, "start": start,
             "filters": {}, "accessoryFilters": {}, "propertyFilters": {}}
    if find:
        query["strQuery"] = find
    data = steam_query("QueryListingsForItem", query)
    base = f"https://steamcommunity.com/market/listings/{APPID}/{urllib.parse.quote(item, safe='')}"
    lots = [{
        "id": l["listingid"],
        "cents": l["unPrice"] + l["unFee"],
        "price": l["strSubtotal"],
        "icon": l["description"].get("icon_url", ""),
        "styles": parse_styles(l["description"].get("descriptions")),
        "url": f"{base}?detail={l['listingid']}",
    } for l in data.get("listings", [])]
    return {"total": data.get("total_count", 0), "lots": lots}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        args = dict(urllib.parse.parse_qsl(url.query))
        try:
            if url.path == "/":
                return self.reply(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/search":
                return self.reply_json(200, search_items(args["q"]))
            if url.path == "/api/page":
                return self.reply_json(200, load_page(args["item"], int(args.get("start", 0)), args.get("find", "")))
            if url.path == "/api/book":
                return self.reply_json(200, load_book(args["item"]))
            self.reply_json(404, {"error": "Нет такой страницы"})
        except SteamError as e:
            self.reply_json(429 if e.limited else 502, {"error": str(e)})
        except (KeyError, ValueError) as e:
            self.reply_json(400, {"error": f"Неверный запрос: {e}"})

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
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Порт {PORT} занят: скорее всего, программа уже запущена. Адрес: {address}")
        if show:
            webbrowser.open(address)
        return
    print(f"Программа работает: {address}\nЧтобы закрыть её, закройте это окно.")
    if show:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
