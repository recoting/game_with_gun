# -*- coding: utf-8 -*-
"""枪手博弈 · 网页服务端。

两种玩法：
1. 本机热座：/api/new、/api/choose（你 + 电脑，或同屏轮流暗选）。
2. 联机开房：/api/room/create、/api/join、/api/room/choose 等。
   房主建房，其他玩家用浏览器加入；服务器权威结算，客户端轮询战况。
"""

import json
import os
import random
import secrets
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote, unquote

from engine import (GameState, Move, Card, resolve_turn, classify_move, legal_summary,
                    MIN_PLAYERS, MAX_PLAYERS, JOB_NONE, JOB_NAMES, PROPHET)
from bots import bot_choose
from gestures import GESTURES
from codex import codex_payload, save_story


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
JOB_CHOICES = [j for j in JOB_NAMES if j != JOB_NONE]
BGM_DIR = os.path.join(WEB, "bgm")
BG_DIR = os.path.join(WEB, "bg")
BGM_CONFIG_PATH = os.path.join(BGM_DIR, "config.json")
AUDIO_EXTS = {".mp3", ".ogg", ".wav", ".m4a", ".aac", ".flac", ".webm"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
CTYPE_BY_EXT = {
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
}

LOCK = threading.Lock()

# ---------- 本机热座 ----------
GAME = None
SEAT_TYPES = []
PENDING = {}
CHOOSER = None
DEFERRED_PROPHETS = set()
SERVER_PORT = 8765
LOCAL_MODE = "basic"
LOCAL_JOBS = []
LOCAL_JOBS2 = []

# ---------- 联机房间 ----------
ROOM = {
    "status": None,   # None / lobby / playing / over
    "seats": [],      # 每个座位：type / name / token / joined
    "game": None,
    "pending": {},
    "mode": "basic",
    "jobs": [],
    "jobs2": [],
    "start_lives": 1,
    "start_bullets": 0,
    "prophet_seat": None,
}


def lan_ips():
    """探测本机的局域网 IPv4 地址（排除回环与 IPv6）。"""
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("223.5.5.5", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                ips.append(ip)
        finally:
            s.close()
    except Exception:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in ips and not ip.startswith("127.") and ":" not in ip:
                ips.append(ip)
    except Exception:
        pass
    # 优先排私有网段（192.168 / 10 / 172.16-31），再排 100.64/10（Tailscale 类），最后其它
    def priority(ip):
        if (ip.startswith("192.168.") or ip.startswith("10.")
                or (ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31)):
            return 0
        if ip.startswith("100."):
            return 1
        return 2
    ips.sort(key=priority)
    return ips


def human_seats_local():
    return [i for i, t in enumerate(SEAT_TYPES) if t == "human"]


def first_alive_human_local():
    for i in human_seats_local():
        if GAME is not None and GAME.players[i].alive:
            return i
    return None


def new_local_room(ai_count, total, mode="basic", jobs=None, jobs2=None,
                   random_jobs=False, dual=False, start_lives=1, start_bullets=0):
    global GAME, SEAT_TYPES, PENDING, CHOOSER, DEFERRED_PROPHETS, LOCAL_MODE, LOCAL_JOBS, LOCAL_JOBS2
    total = max(MIN_PLAYERS, min(MAX_PLAYERS, int(total)))
    ai_count = max(0, min(total - 1, int(ai_count)))
    if random_jobs:
        if dual:
            jobs, jobs2 = [], []
            for _ in range(total):
                j1, j2 = random.sample(JOB_CHOICES, 2)
                jobs.append(j1)
                jobs2.append(j2)
        else:
            jobs = [random.choice(JOB_CHOICES) for _ in range(total)]
            jobs2 = [JOB_NONE] * total
    elif jobs is None:
        jobs = [JOB_NONE] * total
    if jobs2 is None:
        jobs2 = [JOB_NONE] * total
    jobs = [int(j) for j in jobs[:total]] + [JOB_NONE] * (total - len(jobs))
    jobs2 = [int(j) for j in jobs2[:total]] + [JOB_NONE] * (total - len(jobs2))
    names = ["你"]
    types = ["human"]
    for i in range(1, total):
        if i <= ai_count:
            names.append(f"电脑{i}")
            types.append("ai")
        else:
            names.append(f"玩家{i}")
            types.append("human")
    GAME = GameState(names, jobs=jobs, jobs2=jobs2, mode=mode,
                     start_lives=start_lives, start_bullets=start_bullets)
    SEAT_TYPES = types
    LOCAL_MODE = mode
    LOCAL_JOBS = jobs
    LOCAL_JOBS2 = jobs2
    PENDING = {}
    DEFERRED_PROPHETS = set()
    CHOOSER = first_alive_human_local()


def _legal_for(state, seat):
    if state is None or state.winner is not None or not state.players[seat].alive:
        return [], {"job": JOB_NONE, "job_name": "无", "dual_gun": False, "single_hand": []}
    ls = legal_summary(state, seat)
    return ls["legal"], {"job": ls["job"], "job_name": ls["job_name"],
                         "dual_gun": ls["dual_gun"], "single_hand": ls["single_hand"]}


def _pending_peek(state, pending, viewer, limit=2):
    """给先知的“其他人已亮牌”情报：从已收牌里取最多 limit 张。"""
    out = []
    for seat, mv in pending.items():
        if seat == viewer or len(out) >= limit:
            continue
        p = state.players[seat]
        for c in mv.cards:
            out.append({
                "player": seat,
                "name": p.name,
                "gesture": c.gesture,
                "target": c.target,
                "bullets": c.bullets,
                "redirect": c.redirect,
            })
            break
    return out


def _has_active_prophet(state):
    return any(p.alive and p.prophet_active for p in state.players)


def local_payload():
    legal, job_info = [], {"job": JOB_NONE, "job_name": "无", "dual_gun": False, "single_hand": []}
    if GAME is not None and CHOOSER is not None:
        legal, job_info = _legal_for(GAME, CHOOSER)
    prophet_peek = []
    if (GAME is not None and CHOOSER is not None
            and GAME.players[CHOOSER].prophet_active):
        prophet_peek = _pending_peek(GAME, PENDING, CHOOSER)
    return {
        "mode": "local",
        "game_mode": LOCAL_MODE,
        "jobs": LOCAL_JOBS,
        "jobs2": LOCAL_JOBS2,
        "state": GAME.to_dict() if GAME is not None else None,
        "gestures": GESTURES,
        "seat_types": SEAT_TYPES,
        "chooser": CHOOSER,
        "chooser_name": GAME.players[CHOOSER].name if CHOOSER is not None else None,
        "collected": sorted(PENDING.keys()),
        "legal": legal,
        "job": job_info,
        "prophet_peek": prophet_peek,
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
        for idx in range(len(SEAT_TYPES)):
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
    global CHOOSER, PENDING, DEFERRED_PROPHETS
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
    for i in range(seat + 1, len(SEAT_TYPES)):
        if (SEAT_TYPES[i] == "human" and GAME.players[i].alive
                and i not in DEFERRED_PROPHETS and i not in PENDING):
            next_human = i
            break
    if next_human is None:
        for idx in range(len(SEAT_TYPES)):
            if (SEAT_TYPES[idx] == "human" and GAME.players[idx].alive
                    and idx not in DEFERRED_PROPHETS and idx not in PENDING):
                next_human = idx
                break
    if next_human is None and DEFERRED_PROPHETS:
        # 其他真人都已出牌：预收电脑，再把回合交给被延后的先知
        for idx in range(len(SEAT_TYPES)):
            if (SEAT_TYPES[idx] == "ai" and GAME.players[idx].alive
                    and idx not in PENDING):
                bm = bot_choose(GAME, idx)
                if bm is not None:
                    PENDING[idx] = bm
        for i in range(len(SEAT_TYPES)):
            if (SEAT_TYPES[i] == "human" and GAME.players[i].alive
                    and i in DEFERRED_PROPHETS and i not in PENDING):
                next_human = i
                DEFERRED_PROPHETS.discard(i)
                break
    if next_human is not None:
        CHOOSER = next_human
    else:
        for idx in range(len(SEAT_TYPES)):
            if (SEAT_TYPES[idx] == "ai" and GAME.players[idx].alive
                    and idx not in PENDING):
                bm = bot_choose(GAME, idx)
                if bm is not None:
                    PENDING[idx] = bm
        result = resolve_turn(GAME, PENDING)
        PENDING = {}
        DEFERRED_PROPHETS = set()
        if (GAME.winner is None
                and not any(GAME.players[i].alive for i in human_seats_local())):
            local_auto_finish(result["log"], result["reveal"])
        CHOOSER = first_alive_human_local()
    return local_payload()


def local_activate_prophet():
    global CHOOSER, DEFERRED_PROPHETS
    if GAME is None or CHOOSER is None:
        return {"error": "现在不能发动先知。"}
    p = GAME.players[CHOOSER]
    if p.job != PROPHET or not p.prophet_ready:
        return {"error": "现在没有可用的先知状态。"}
    p.prophet_active = True
    p.prophet_ready = False
    DEFERRED_PROPHETS.add(CHOOSER)

    next_human = None
    for i in range(CHOOSER + 1, len(SEAT_TYPES)):
        if (SEAT_TYPES[i] == "human" and GAME.players[i].alive
                and i not in DEFERRED_PROPHETS and i not in PENDING):
            next_human = i
            break
    if next_human is None:
        for i in range(len(SEAT_TYPES)):
            if (SEAT_TYPES[i] == "human" and GAME.players[i].alive
                    and i not in DEFERRED_PROPHETS and i not in PENDING
                    and i != CHOOSER):
                next_human = i
                break
    if next_human is None:
        for idx in range(len(SEAT_TYPES)):
            if (SEAT_TYPES[idx] == "ai" and GAME.players[idx].alive
                    and idx not in PENDING):
                bm = bot_choose(GAME, idx)
                if bm is not None:
                    PENDING[idx] = bm
        DEFERRED_PROPHETS.discard(CHOOSER)
        next_human = CHOOSER
    CHOOSER = next_human
    return local_payload()


# ---------- 联机房间 ----------

def _seat_dict(typ, name):
    if typ == "host":
        return {"type": "host", "name": name or "房主", "token": secrets.token_hex(8), "joined": True}
    if typ == "ai":
        return {"type": "ai", "name": name or "电脑", "token": None, "joined": True}
    return {"type": "remote", "name": "等待加入", "token": None, "joined": False}


def room_create(host_name, total, seat_specs, mode="basic", jobs=None,
                jobs2=None, random_jobs=False, dual=False,
                start_lives=1, start_bullets=0):
    ROOM["status"] = "lobby"
    ROOM["game"] = None
    ROOM["pending"] = {}
    if random_jobs:
        if dual:
            jobs, jobs2 = [], []
            for _ in range(total):
                j1, j2 = random.sample(JOB_CHOICES, 2)
                jobs.append(j1)
                jobs2.append(j2)
        else:
            jobs = [random.choice(JOB_CHOICES) for _ in range(total)]
            jobs2 = [JOB_NONE] * total
    elif jobs is None:
        jobs = [JOB_NONE] * total
    if jobs2 is None:
        jobs2 = [JOB_NONE] * total
    ROOM["mode"] = mode
    ROOM["jobs"] = [int(j) for j in jobs[:total]] + [JOB_NONE] * (total - len(jobs))
    ROOM["jobs2"] = [int(j) for j in jobs2[:total]] + [JOB_NONE] * (total - len(jobs2))
    ROOM["start_lives"] = max(1, int(start_lives))
    ROOM["start_bullets"] = max(0, int(start_bullets))
    seats = [_seat_dict("host", host_name)]
    for i, typ in enumerate(seat_specs):
        seat_index = i + 1
        if typ == "remote":
            seats.append(_seat_dict("remote", None))
        else:
            seats.append(_seat_dict("ai", f"电脑{seat_index}"))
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
    legal, job_info = [], {"job": JOB_NONE, "job_name": "无", "dual_gun": False, "single_hand": []}
    if (ROOM["status"] == "playing" and game is not None and 0 <= seat < len(ROOM["seats"])):
        legal, job_info = _legal_for(game, seat)
    prophet_peek = []
    if (ROOM["status"] == "playing" and game is not None
            and ROOM.get("prophet_seat") == seat
            and 0 <= seat < len(game.players)
            and game.players[seat].prophet_active):
        prophet_peek = _pending_peek(game, ROOM["pending"], seat)
    return {
        "mode": "online",
        "status": ROOM["status"],
        "game_mode": ROOM["mode"],
        "jobs": ROOM["jobs"],
        "jobs2": ROOM.get("jobs2", []),
        "seat": seat,
        "seat_types": [s["type"] for s in ROOM["seats"]],
        "seat_names": [s["name"] for s in ROOM["seats"]],
        "joined": [s["joined"] for s in ROOM["seats"]],
        "state": game.to_dict() if game is not None else None,
        "gestures": GESTURES,
        "legal": legal,
        "job": job_info,
        "pending": sorted(ROOM["pending"].keys()),
        "prophet_peek": prophet_peek,
        "port": SERVER_PORT,
        "lan_ips": lan_ips(),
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
            s["name"] = f"电脑{i}"
            s["joined"] = True
    names = [s["name"] for s in ROOM["seats"]]
    ROOM["game"] = GameState(names, jobs=ROOM["jobs"],
                             jobs2=ROOM.get("jobs2", []), mode=ROOM["mode"],
                             start_lives=ROOM.get("start_lives", 1),
                             start_bullets=ROOM.get("start_bullets", 0))
    ROOM["status"] = "playing"
    ROOM["pending"] = {}
    ROOM["prophet_seat"] = None
    return room_payload(0)


def room_rematch():
    if ROOM["status"] != "over":
        return {"error": "现在不能再来一局。"}
    names = [s["name"] for s in ROOM["seats"]]
    ROOM["game"] = GameState(names, jobs=ROOM["jobs"],
                             jobs2=ROOM.get("jobs2", []), mode=ROOM["mode"],
                             start_lives=ROOM.get("start_lives", 1),
                             start_bullets=ROOM.get("start_bullets", 0))
    ROOM["status"] = "playing"
    ROOM["pending"] = {}
    ROOM["prophet_seat"] = None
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
    prophet_seat = ROOM.get("prophet_seat")
    if (prophet_seat is not None and prophet_seat in alive_humans
            and prophet_seat not in ROOM["pending"]):
        # 等先知之外的所有人都出完牌，先知再选；先把电脑牌收好供其查看
        if all(i in ROOM["pending"] for i in alive_humans if i != prophet_seat):
            for i, s in enumerate(ROOM["seats"]):
                if (s["type"] == "ai" and game.players[i].alive
                        and i not in ROOM["pending"]):
                    bm = bot_choose(game, i)
                    if bm is not None:
                        ROOM["pending"][i] = bm
        return room_payload(seat)
    if all(i in ROOM["pending"] for i in alive_humans):
        for i, s in enumerate(ROOM["seats"]):
            if (s["type"] == "ai" and game.players[i].alive
                    and i not in ROOM["pending"]):
                bm = bot_choose(game, i)
                if bm is not None:
                    ROOM["pending"][i] = bm
        result = resolve_turn(game, ROOM["pending"])
        ROOM["pending"] = {}
        ROOM["prophet_seat"] = None
        if game.winner is None and not any(game.players[i].alive for i in humans):
            room_auto_finish(result["log"], result["reveal"])
        if game.winner is not None:
            ROOM["status"] = "over"
    return room_payload(seat)


def room_activate_prophet(seat):
    game = ROOM["game"]
    if ROOM["status"] != "playing" or game is None:
        return {"error": "对局还没开始。"}
    if not game.players[seat].alive:
        return {"error": "你已出局，正在观战。"}
    p = game.players[seat]
    if p.job != PROPHET or not p.prophet_ready:
        return {"error": "现在没有可用的先知状态。"}
    p.prophet_active = True
    p.prophet_ready = False
    ROOM["prophet_seat"] = seat
    return room_payload(seat)


# ---------- BGM ----------

def _load_bgm_config():
    if os.path.isfile(BGM_CONFIG_PATH):
        try:
            with open(BGM_CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if isinstance(cfg, dict):
                return cfg
        except Exception:
            pass
    return {"file": "", "volume": 0.5}


def _save_bgm_config(cfg):
    os.makedirs(BGM_DIR, exist_ok=True)
    with open(BGM_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def bgm_payload():
    cfg = _load_bgm_config()
    fname = os.path.basename((cfg.get("file") or "").strip())
    file_url = None
    if fname and os.path.isfile(os.path.join(BGM_DIR, fname)):
        file_url = "/bgm/" + quote(fname)
    return {"file": fname, "file_url": file_url, "volume": cfg.get("volume", 0.5)}


def bg_payload():
    out = []
    try:
        names = sorted(os.listdir(BG_DIR))
    except FileNotFoundError:
        names = []
    for name in names:
        if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
            out.append("/bg/" + quote(name))
    return out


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

    def _send_binary(self, data, ctype):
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
        elif path == "/codex.html":
            self._send_file("codex.html", "text/html; charset=utf-8")
        elif path == "/codex.js":
            self._send_file("codex.js", "application/javascript; charset=utf-8")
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
        elif path == "/api/bgm":
            self._send_json(bgm_payload())
        elif path == "/api/bg":
            self._send_json(bg_payload())
        elif path == "/api/codex":
            self._send_json(codex_payload())
        elif path.startswith("/bgm/"):
            self._bgm_file_http(path)
        elif path.startswith("/bg/"):
            self._bg_file_http(path)
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        with LOCK:
            if path == "/api/new":
                body = self._read_body()
                new_local_room(body.get("ai_count", 2), body.get("total", 3),
                               mode=body.get("mode", "basic"),
                               jobs=body.get("jobs"),
                               jobs2=body.get("jobs2"),
                               random_jobs=bool(body.get("random_jobs")),
                               dual=bool(body.get("dual")),
                               start_lives=body.get("start_lives", 1),
                               start_bullets=body.get("start_bullets", 0))
                self._send_json(local_payload())
            elif path == "/api/choose":
                self._local_choose_http()
            elif path == "/api/prophet/activate":
                self._local_prophet_http()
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
            elif path == "/api/room/prophet/activate":
                self._room_prophet_http()
            elif path == "/api/bgm/upload":
                self._bgm_upload_http()
            elif path == "/api/codex/story":
                self._codex_story_http()
            else:
                self._send_json({"error": "not found"}, 404)

    def _codex_story_http(self):
        body = self._read_body()
        try:
            job_id = int(body.get("job_id"))
        except (TypeError, ValueError):
            self._send_json({"error": "缺少 job_id。"})
            return
        story = str(body.get("story") or "")
        save_story(job_id, story)
        self._send_json(codex_payload())

    def _bgm_file_http(self, path):
        name = os.path.basename(unquote(path[len("/bgm/"):]))
        full = os.path.join(BGM_DIR, name)
        if not name or not os.path.isfile(full):
            self._send_json({"error": "not found"}, 404)
            return
        with open(full, "rb") as f:
            data = f.read()
        ext = os.path.splitext(name)[1].lower()
        self._send_binary(data, CTYPE_BY_EXT.get(ext, "application/octet-stream"))

    def _bg_file_http(self, path):
        name = os.path.basename(unquote(path[len("/bg/"):]))
        full = os.path.join(BG_DIR, name)
        if not name or not os.path.isfile(full):
            self._send_json({"error": "not found"}, 404)
            return
        ext = os.path.splitext(name)[1].lower()
        ctype = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }.get(ext, "application/octet-stream")
        with open(full, "rb") as f:
            data = f.read()
        self._send_binary(data, ctype)

    def _bgm_upload_http(self):
        qs = parse_qs(urlparse(self.path).query)
        fname = os.path.basename((qs.get("filename", [""])[0] or "").strip())
        ext = os.path.splitext(fname)[1].lower()
        if not fname or ext not in AUDIO_EXTS:
            self._send_json({"error": "只支持 mp3 / ogg / wav / m4a / aac / flac / webm 音频文件。"})
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            self._send_json({"error": "没有收到文件内容。"})
            return
        data = self.rfile.read(n)
        os.makedirs(BGM_DIR, exist_ok=True)
        with open(os.path.join(BGM_DIR, fname), "wb") as f:
            f.write(data)
        cfg = _load_bgm_config()
        cfg["file"] = fname
        _save_bgm_config(cfg)
        self._send_json(bgm_payload())

    def _to_int(self, v):
        return None if v is None else int(v)

    def _build_move(self, seat, body):
        cards = body.get("cards")
        if cards is not None:
            return Move(seat, cards=cards)
        try:
            gesture = int(body.get("gesture"))
        except (TypeError, ValueError):
            return None
        return Move(seat, gesture,
                    target=self._to_int(body.get("target")),
                    bullets=self._to_int(body.get("bullets")),
                    redirect=self._to_int(body.get("redirect")))

    def _local_choose_http(self):
        if CHOOSER is None:
            self._send_json({"error": "现在没人需要出牌。"})
            return
        body = self._read_body()
        if body.get("activate_prophet"):
            self._send_json(local_activate_prophet())
            return
        mv = self._build_move(CHOOSER, body)
        if mv is None:
            self._send_json({"error": "请先选择一张手势。"})
            return
        self._send_json(local_choose(CHOOSER, mv))

    def _local_prophet_http(self):
        self._send_json(local_activate_prophet())

    def _room_prophet_http(self):
        body = self._read_body()
        seat = seat_of_token(body.get("token"))
        if seat is None:
            self._send_json({"error": "会话无效，请重新加入。"})
            return
        self._send_json(room_activate_prophet(seat))

    def _room_create_http(self):
        body = self._read_body()
        total = max(MIN_PLAYERS, min(MAX_PLAYERS, int(body.get("total", 3))))
        specs = body.get("seats") or []
        seat_specs = []
        for i in range(total - 1):
            raw = specs[i] if i < len(specs) else "ai"
            seat_specs.append("remote" if raw == "remote" else "ai")
        host_name = (body.get("host_name") or "房主").strip()[:16] or "房主"
        mode = "occupation" if body.get("mode") == "occupation" else "basic"
        jobs = body.get("jobs") or [JOB_NONE] * total
        jobs2 = body.get("jobs2") or [JOB_NONE] * total
        room_create(host_name, total, seat_specs, mode=mode, jobs=jobs, jobs2=jobs2,
                    random_jobs=bool(body.get("random_jobs")),
                    dual=bool(body.get("dual")),
                    start_lives=body.get("start_lives", 1),
                    start_bullets=body.get("start_bullets", 0))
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
        mv = self._build_move(seat, body)
        if mv is None:
            self._send_json({"error": "请先选择一张手势。"})
            return
        self._send_json(room_choose(seat, mv))


def _force_utf8():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main(port=8765, local=False):
    global SERVER_PORT
    _force_utf8()
    host = "127.0.0.1" if local else "0.0.0.0"
    while True:
        try:
            server = ThreadingHTTPServer((host, port), Handler)
            break
        except OSError:
            port += 1
    SERVER_PORT = port
    print(f"枪手博弈网页版已启动：http://127.0.0.1:{port}/")
    if not local:
        print("联机时把本机 IP 发给其他玩家，端口是 %d。" % port)
        print("本机局域网地址：" + ("、".join("http://%s:%d/" % (ip, port) for ip in lan_ips()) or "未检测到"))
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
