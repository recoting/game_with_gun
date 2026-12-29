# -*- coding: utf-8 -*-
"""枪手博弈 · 网页服务端。

两种玩法：
1. 本机热座：/api/new、/api/choose（你 + 电脑，或同屏轮流暗选）。
2. 联机开房：/api/room/create、/api/join、/api/room/choose 等。
   房主建房，其他玩家用浏览器加入；服务器权威结算，客户端轮询战况。
"""

import json
import os
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from engine import GameState, Move, resolve_turn, classify_move, legal_summary
from bots import bot_choose
from gestures import GESTURES


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")

LOCK = threading.Lock()

# ---------- 本机热座 ----------
GAME = None
SEAT_TYPES = []
PENDING = {}
CHOOSER = None

# ---------- 联机房间 ----------
ROOM = {
    "status": None,   # None / lobby / playing / over
    "seats": [],      # 每个座位：type / name / token / joined
    "game": None,
    "pending": {},
}


def human_seats_local():
    return [i for i, t in enumerate(SEAT_TYPES) if t == "human"]


def first_alive_human_local():
    for i in human_seats_local():
        if GAME is not None and GAME.players[i].alive:
            return i
    return None


def new_local_room(ai_count):
    global GAME, SEAT_TYPES, PENDING, CHOOSER
    ai_count = max(0, min(2, int(ai_count)))
    names = ["你"]
    types = ["human"]
    for i in (1, 2):
        if i <= ai_count:
            names.append("电脑甲" if i == 1 else "电脑乙")
            types.append("ai")
        else:
            names.append("玩家2" if i == 1 else "玩家3")
            types.append("human")
    GAME = GameState(names)
    SEAT_TYPES = types
    PENDING = {}
    CHOOSER = first_alive_human_local()


def local_payload():
    legal = []
    if (GAME is not None and GAME.winner is None
            and CHOOSER is not None and GAME.players[CHOOSER].alive):
        legal = legal_summary(GAME, CHOOSER)
    return {
        "mode": "local",
        "state": GAME.to_dict() if GAME is not None else None,
        "gestures": GESTURES,
        "seat_types": SEAT_TYPES,
        "chooser": CHOOSER,
        "chooser_name": GAME.players[CHOOSER].name if CHOOSER is not None else None,
        "collected": sorted(PENDING.keys()),
        "legal": legal,
    }


def local_auto_finish(start_log, start_reveal):
    all_log = list(start_log)
    last_reveal = start_reveal
    guard = 0
    while (GAME.winner is None
           and not any(GAME.players[i].alive for i in human_seats_local())):
        guard += 1
        if guard > 100:
            break
        moves = {}
        for idx in range(3):
            if SEAT_TYPES[idx] == "ai" and GAME.players[idx].alive:
                bm = bot_choose(GAME, idx)
                if bm is not None:
                    moves[idx] = bm
        if not moves:
            break
        result = resolve_turn(GAME, moves)
        all_log.append(f"—— 第 {GAME.round - 1} 回合（真人已全部出局，电脑自动进行）——")
        all_log.extend(result["log"])
        last_reveal = result["reveal"]
    GAME.last_log = all_log
    GAME.last_reveal = last_reveal


def local_choose(seat, mv):
    global CHOOSER, PENDING
    if GAME is None:
        return {"error": "还没开局。"}
    if GAME.winner is not None:
        return {"error": "本局已结束，点“新对局”重新开始。"}
    if seat != CHOOSER:
        return {"error": "还没轮到你。"}
    status, reason = classify_move(GAME, mv)
    if status != "valid":
        return {"error": f"不能这么出：{reason}。"}
    PENDING[seat] = mv

    next_human = None
    for i in range(seat + 1, 3):
        if SEAT_TYPES[i] == "human" and GAME.players[i].alive:
            next_human = i
            break
    if next_human is None:
        for idx in range(3):
            if SEAT_TYPES[idx] == "ai" and GAME.players[idx].alive:
                bm = bot_choose(GAME, idx)
                if bm is not None:
                    PENDING[idx] = bm
        result = resolve_turn(GAME, PENDING)
        PENDING = {}
        if (GAME.winner is None
                and not any(GAME.players[i].alive for i in human_seats_local())):
            local_auto_finish(result["log"], result["reveal"])
        CHOOSER = first_alive_human_local()
    else:
        CHOOSER = next_human
    return local_payload()


# ---------- 联机房间 ----------

def _seat_dict(typ, name):
    if typ == "host":
        return {"type": "host", "name": name or "房主", "token": secrets.token_hex(8), "joined": True}
    if typ == "ai":
        return {"type": "ai", "name": name or "电脑", "token": None, "joined": True}
    return {"type": "remote", "name": "等待加入", "token": None, "joined": False}


def room_create(host_name, seat1, seat2):
    ROOM["status"] = "lobby"
    ROOM["game"] = None
    ROOM["pending"] = {}
    seats = [_seat_dict("host", host_name)]
    for i, typ in enumerate((seat1, seat2)):
        if typ == "remote":
            seats.append(_seat_dict("remote", None))
        else:
            seats.append(_seat_dict("ai", "电脑甲" if i == 0 else "电脑乙"))
    ROOM["seats"] = seats


def seat_of_token(token):
    if not token:
        return None
    for i, s in enumerate(ROOM["seats"]):
        if s.get("token") == token:
            return i
    return None


def human_seats_online():
    return [i for i, s in enumerate(ROOM["seats"]) if s["type"] in ("host", "remote")]


def room_payload(seat):
    game = ROOM["game"]
    legal = []
    if (ROOM["status"] == "playing" and game is not None
            and game.winner is None and 0 <= seat < 3 and game.players[seat].alive):
        legal = legal_summary(game, seat)
    return {
        "mode": "online",
        "status": ROOM["status"],
        "seat": seat,
        "seat_types": [s["type"] for s in ROOM["seats"]],
        "seat_names": [s["name"] for s in ROOM["seats"]],
        "joined": [s["joined"] for s in ROOM["seats"]],
        "state": game.to_dict() if game is not None else None,
        "gestures": GESTURES,
        "legal": legal,
        "pending": sorted(ROOM["pending"].keys()),
    }


def room_join(name):
    if ROOM["status"] != "lobby":
        return {"error": "房间不在等待加入状态。"}
    for i, s in enumerate(ROOM["seats"]):
        if s["type"] == "remote" and not s["joined"]:
            s["joined"] = True
            s["name"] = name
            s["token"] = secrets.token_hex(8)
            return {"seat": i, "token": s["token"], **room_payload(i)}
    return {"error": "房间已满。"}


def room_start():
    if ROOM["status"] != "lobby":
        return {"error": "现在不能开始。"}
    for i, s in enumerate(ROOM["seats"]):
        if s["type"] == "remote" and not s["joined"]:
            s["type"] = "ai"
            s["name"] = "电脑甲" if i == 1 else "电脑乙"
            s["joined"] = True
    names = [s["name"] for s in ROOM["seats"]]
    ROOM["game"] = GameState(names)
    ROOM["status"] = "playing"
    ROOM["pending"] = {}
    return room_payload(0)


def room_rematch():
    if ROOM["status"] != "over":
        return {"error": "现在不能再来一局。"}
    names = [s["name"] for s in ROOM["seats"]]
    ROOM["game"] = GameState(names)
    ROOM["status"] = "playing"
    ROOM["pending"] = {}
    return room_payload(0)


def room_auto_finish(start_log, start_reveal):
    game = ROOM["game"]
    all_log = list(start_log)
    last_reveal = start_reveal
    humans = human_seats_online()
    guard = 0
    while game.winner is None and not any(game.players[i].alive for i in humans):
        guard += 1
        if guard > 100:
            break
        moves = {}
        for i, s in enumerate(ROOM["seats"]):
            if s["type"] == "ai" and game.players[i].alive:
                bm = bot_choose(game, i)
                if bm is not None:
                    moves[i] = bm
        if not moves:
            break
        result = resolve_turn(game, moves)
        all_log.append(f"—— 第 {game.round - 1} 回合（真人已全部出局，电脑自动进行）——")
        all_log.extend(result["log"])
        last_reveal = result["reveal"]
    game.last_log = all_log
    game.last_reveal = last_reveal


def room_choose(seat, mv):
    game = ROOM["game"]
    if ROOM["status"] != "playing" or game is None:
        return {"error": "对局还没开始。"}
    if game.winner is not None:
        return {"error": "对局已结束。"}
    if not game.players[seat].alive:
        return {"error": "你已出局，正在观战。"}
    status, reason = classify_move(game, mv)
    if status != "valid":
        return {"error": f"不能这么出：{reason}。"}
    ROOM["pending"][seat] = mv

    humans = human_seats_online()
    alive_humans = [i for i in humans if game.players[i].alive]
    if all(i in ROOM["pending"] for i in alive_humans):
        for i, s in enumerate(ROOM["seats"]):
            if s["type"] == "ai" and game.players[i].alive:
                bm = bot_choose(game, i)
                if bm is not None:
                    ROOM["pending"][i] = bm
        result = resolve_turn(game, ROOM["pending"])
        ROOM["pending"] = {}
        if game.winner is None and not any(game.players[i].alive for i in humans):
            room_auto_finish(result["log"], result["reveal"])
        if game.winner is not None:
            ROOM["status"] = "over"
    return room_payload(seat)


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, relpath, ctype):
        full = os.path.join(WEB, relpath)
        if not os.path.isfile(full):
            self._send_json({"error": "not found"}, 404)
            return
        with open(full, "r", encoding="utf-8") as f:
            data = f.read().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def _query_token(self):
        qs = parse_qs(urlparse(self.path).query)
        return qs.get("token", [None])[0]

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send_file("index.html", "text/html; charset=utf-8")
        elif path == "/style.css":
            self._send_file("style.css", "text/css; charset=utf-8")
        elif path == "/app.js":
            self._send_file("app.js", "application/javascript; charset=utf-8")
        elif path == "/api/state":
            with LOCK:
                self._send_json(local_payload())
        elif path == "/api/room/state":
            with LOCK:
                seat = seat_of_token(self._query_token())
                if seat is None:
                    self._send_json({"error": "会话无效，请重新加入。",
                                     "mode": "online", "status": ROOM["status"], "seat": None})
                else:
                    self._send_json(room_payload(seat))
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        with LOCK:
            if path == "/api/new":
                body = self._read_body()
                new_local_room(body.get("ai_count", 2))
                self._send_json(local_payload())
            elif path == "/api/choose":
                self._local_choose_http()
            elif path == "/api/room/create":
                self._room_create_http()
            elif path == "/api/join":
                self._room_join_http()
            elif path == "/api/room/start":
                self._room_start_http()
            elif path == "/api/room/rematch":
                self._room_rematch_http()
            elif path == "/api/room/choose":
                self._room_choose_http()
            else:
                self._send_json({"error": "not found"}, 404)

    def _to_int(self, v):
        return None if v is None else int(v)

    def _local_choose_http(self):
        if CHOOSER is None:
            self._send_json({"error": "现在没人需要出牌。"})
            return
        body = self._read_body()
        try:
            gesture = int(body.get("gesture"))
        except (TypeError, ValueError):
            self._send_json({"error": "请先选择一张手势。"})
            return
        mv = Move(CHOOSER, gesture,
                  target=self._to_int(body.get("target")),
                  bullets=self._to_int(body.get("bullets")),
                  redirect=self._to_int(body.get("redirect")))
        self._send_json(local_choose(CHOOSER, mv))

    def _room_create_http(self):
        body = self._read_body()
        seat1 = "remote" if body.get("seat1") == "remote" else "ai"
        seat2 = "remote" if body.get("seat2") == "remote" else "ai"
        host_name = (body.get("host_name") or "房主").strip()[:16] or "房主"
        room_create(host_name, seat1, seat2)
        self._send_json({"seat": 0, "token": ROOM["seats"][0]["token"], **room_payload(0)})

    def _room_join_http(self):
        body = self._read_body()
        name = (body.get("name") or "").strip()[:16]
        if not name:
            name = "玩家"
        self._send_json(room_join(name))

    def _room_start_http(self):
        body = self._read_body()
        if seat_of_token(body.get("token")) != 0:
            self._send_json({"error": "只有房主能开始对局。"})
            return
        self._send_json(room_start())

    def _room_rematch_http(self):
        body = self._read_body()
        if seat_of_token(body.get("token")) != 0:
            self._send_json({"error": "只有房主能再来一局。"})
            return
        self._send_json(room_rematch())

    def _room_choose_http(self):
        body = self._read_body()
        seat = seat_of_token(body.get("token"))
        if seat is None:
            self._send_json({"error": "会话无效，请重新加入。"})
            return
        try:
            gesture = int(body.get("gesture"))
        except (TypeError, ValueError):
            self._send_json({"error": "请先选择一张手势。"})
            return
        mv = Move(seat, gesture,
                  target=self._to_int(body.get("target")),
                  bullets=self._to_int(body.get("bullets")),
                  redirect=self._to_int(body.get("redirect")))
        self._send_json(room_choose(seat, mv))


def _force_utf8():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main(port=8765, local=False):
    _force_utf8()
    host = "127.0.0.1" if local else "0.0.0.0"
    while True:
        try:
            server = ThreadingHTTPServer((host, port), Handler)
            break
        except OSError:
            port += 1
    print(f"枪手博弈网页版已启动：http://127.0.0.1:{port}/")
    if not local:
        print("联机时把本机 IP 发给其他玩家，端口是 %d。" % port)
    print("按 Ctrl+C 退出。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已退出。")


if __name__ == "__main__":
    _force_utf8()
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__.strip())
        print("\n用法：python src/webui.py [端口] [--local]")
        print("默认端口 8765，被占用会自动往后找；--local 只监听本机。")
        sys.exit(0)
    p = 8765
    local = False
    for a in args:
        if a.isdigit():
            p = int(a)
        elif a == "--local":
            local = True
    main(p, local)
