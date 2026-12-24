"""
sun_789.py — FULL GAME Sunwin + 789Club (gộp chung 1 file, không MBBank, không Luck8).
- 9 bàn C5 Live (Streamingtp): kết nối ẩn danh KHÔNG CẦN TOKEN, KHÔNG BỊ 403!
  Dùng chung cho cả Sunwin & 789Club:
    sicbo, taixiujp, xocdia, xocdiajp, rongho, baucua, baccarat, baccaratlb, roulette
- 10 bàn WS của Sunwin / 9 bàn WS của 789Club:
  Tài Xỉu, Tài Xỉu Live, Sun Phụng, Sun Lân (Sunwin), Sun Rồng, Sun Rồng Hổ,
  Xóc Đĩa Live, Xóc Đĩa Tứ Linh/Con Mực, Bầu Cua Lộc Thú, Bầu Cua.
  (Tự gửi header trình duyệt, ẩn token trong log lỗi, tự thử wsToken cũ nếu /id trả 403,
   nghỉ 5 phút nếu bị từ chối thay vì spam log.)
"""
import asyncio
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone

import requests
from flask import Blueprint, Flask, jsonify, request
from flask_cors import CORS

try:
    import websockets
except ImportError:
    websockets = None

try:
    import msgpack
except ImportError:
    msgpack = None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sun_789")

bp = Blueprint("sun_789", __name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

MAX_HISTORY = 100
TERMINAL_STATES = {"result", "showresults", "end", "ended", "finished", "settled"}

# ---------------------------------------------------------------------------
# 9 bàn C5 Live ẩn danh (không cần login/token — chạy live 24/7)
# ---------------------------------------------------------------------------
C5_GAMES = [
    {
        "slug": "sicbo",
        "key": "c5-sicbo-live",
        "name": "Sicbo Live (C5)",
        "url": "wss://sicbo-api.streamingtp.com/ws?tableId=77783&gameId=sb_77783",
        "open": [{"code": 216, "type": "day", "date": "TODAY", "gameId": "sb_77783", "tableId": "77783"}],
        "dice": True,
        "is_sicbo": True,
    },
    {
        "slug": "taixiujp",
        "key": "c5-tai-xiu-jackpot",
        "name": "Tài Xỉu Jackpot (C5)",
        "url": "wss://api.streamingtp.com/ws?gameId=sb_77782&tableId=77782",
        "open": [],
        "dice": True,
        "is_sicbo": False,
    },
    {
        "slug": "xocdia",
        "key": "c5-xoc-dia-live",
        "name": "Xóc Đĩa Live (C5)",
        "url": "wss://xocdia-api.streamingtp.com/ws?gameId=xd_77786&tableId=77786",
        "open": [{"code": 211, "gameId": "xd_77786", "tableId": "77786"}],
        "dice": False,
    },
    {
        "slug": "xocdiajp",
        "key": "c5-xoc-dia-jackpot",
        "name": "Xóc Đĩa Jackpot (C5)",
        "url": "wss://xocdia-api.streamingtp.com/ws?tableId=77785&gameId=xd_77785",
        "open": [{"code": 211, "gameId": "xd_77785", "tableId": "77785"}],
        "dice": False,
    },
    {
        "slug": "rongho",
        "key": "c5-rong-ho-live",
        "name": "Rồng Hổ Live (C5)",
        "url": "wss://dragon-api.streamingtp.com/ws?gameId=dt_314&tableId=314",
        "open": [],
        "dice": False,
    },
    {
        "slug": "baucua",
        "key": "c5-bau-cua-live",
        "name": "Bầu Cua Live (C5)",
        "url": "wss://baucua-api.streamingtp.com/ws?tableId=77784&gameId=bc_77784",
        "open": [
            {"code": 211, "gameId": "bc_77784", "tableId": "77784"},
            {"code": 216, "type": "day", "date": "TODAY", "gameId": "bc_77784", "tableId": "77784"},
        ],
        "dice": False,
    },
    {
        "slug": "baccarat",
        "key": "c5-baccarat-live",
        "name": "Baccarat Live (C5)",
        "url": "wss://baccarat-api.streamingtp.com/ws?tableId=77778&gameId=bacca_77778",
        "open": [{"code": 216, "type": "day", "date": "TODAY", "gameId": "bacca_77778", "tableId": "77778"}],
        "dice": False,
    },
    {
        "slug": "baccaratlb",
        "key": "c5-baccarat-long-bao",
        "name": "Baccarat Long Bảo (C5)",
        "url": "wss://api.streamingtp.com/ws?tableId=77779&gameId=bacca_77779",
        "open": [{"code": 216, "type": "day", "date": "TODAY", "gameId": "bacca_77779", "tableId": "77779"}],
        "dice": False,
    },
    {
        "slug": "roulette",
        "key": "c5-roulette-live",
        "name": "Roulette Live (C5)",
        "url": "wss://roulette-bw-api.streamingtp.com/ws?tableId=77886&gameId=lctp_roulette_77886",
        "open": [
            {"code": 211, "gameId": "lctp_roulette_77886", "tableId": "77886"},
            {"code": 216, "type": "day", "date": "TODAY", "gameId": "lctp_roulette_77886", "tableId": "77886"},
        ],
        "dice": False,
    },
]
C5_BY_SLUG = {g["slug"]: g for g in C5_GAMES}

# ---------------------------------------------------------------------------
# Toàn bộ game WS của Sunwin & 789Club (cần session token)
# ---------------------------------------------------------------------------
PROVIDERS = {
    "sunwin": {
        "label": "Sunwin",
        "api_origin": os.getenv("SUNWIN_API_ORIGIN", "https://api.azhkthg1.net").rstrip("/"),
        "origin": os.getenv("SUNWIN_ORIGIN", "https://web.sunwin.republican"),
        "session_env": "SUNWIN_SESSION_FILE",
        "session_file": "sunwin_session.json",
        "ws_games": [
            {"slug": "taixiu", "name": "Tài Xỉu", "url": "wss://websocket.azhkthg1.net/wsbinary", "zone": "MiniGame", "plugin": "taixiuPlugin", "encoding": "msgpack", "token_query": True, "login_extra": {}, "ping_zone": "Simms", "sub": [{"cmd": 1005}], "result_cmds": (1003, 1004)},
            {"slug": "taixiulive", "name": "Tài Xỉu Live", "url": "wss://ws-taixiu-ls.azhkthg1.com/websocket", "zone": "Livestream", "plugin": "TaiXiuLivestreamPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Livestream", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "sunphung", "name": "Sun Phụng", "url": "wss://xgame.azhkthg1.net/sunphung", "zone": "XGame", "plugin": "SunPhungPlugin", "encoding": "json", "token_query": False, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "XGame", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "sunlan", "name": "Sun Lân", "url": "wss://xgame.azhkthg1.net/qilin", "zone": "ShakeDisk", "plugin": "QilinPlugin", "encoding": "json", "token_query": False, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "sunrong", "name": "Sun Rồng", "url": "wss://xgame.azhkthg1.net/sunrong", "zone": "XGame", "plugin": "DragonWheelPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "XGame", "sub": [{"cmd": 1950}], "result_cmds": (1956, 1962)},
            {"slug": "sunrongho", "name": "Sun Rồng Hổ", "url": "wss://xgame.azhkthg1.net/dragon-tiger", "zone": "ShakeDisk", "plugin": "DragonTigerPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "xocdialive", "name": "Xóc Đĩa Live", "url": "wss://ws-xocdia-ls.azhkthg1.com/websocket", "zone": "Livestream", "plugin": "ShakeDiskLivestreamPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Livestream", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "xocdiatulinh", "name": "Xóc Đĩa Tứ Linh", "url": "wss://xdtl.azhkthg1.net/websocket", "zone": "ShakeDisk", "plugin": "SD_HoangKimLongPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "baucualocthu", "name": "Bầu Cua Lộc Thú", "url": "wss://xdtl.azhkthg1.net/websocket", "zone": "ShakeDisk", "plugin": "BauCuaPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "baucua3d", "name": "Bầu Cua", "url": "wss://wscard.azhkthg1.net/websocket3", "zone": "Simms", "plugin": "channelPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Simms", "sub": [{"cmd": 307, "gid": 12, "aid": 1}], "join_room": True, "result_cmds": (1104,)},
        ],
    },
    "789club": {
        "label": "789Club",
        "api_origin": os.getenv("C789_API_ORIGIN", "https://api.atpman.net").rstrip("/"),
        "origin": os.getenv("C789_ORIGIN", "https://play.789club.hamburg"),
        "session_env": "C789_SESSION_FILE",
        "session_file": "789club_session.json",
        "ws_games": [
            {"slug": "taixiu", "name": "Tài Xỉu", "url": "wss://ws-mini.atpman.net/websocket", "zone": "MiniGame", "plugin": "taixiuCommonPlugin", "encoding": "json", "token_query": True, "login_extra": {}, "ping_zone": "Simms", "sub": [{"cmd": 2100}], "result_cmds": (2106, 2116)},
            {"slug": "taixiulive", "name": "Tài Xỉu Live", "url": "wss://ws-taixiu-ls.atpman.net/websocket", "zone": "Livestream", "plugin": "TaiXiuLivestreamPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Livestream", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "sunphung", "name": "Sun Phụng (IronMan)", "url": "wss://ws-game.atpman.net/ironman", "zone": "XGame", "plugin": "SunPhungPlugin", "encoding": "json", "token_query": False, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "XGame", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "sunrong", "name": "Sun Rồng", "url": "wss://ws-game.atpman.net/dragonwheel", "zone": "XGame", "plugin": "DragonWheelPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "XGame", "sub": [{"cmd": 1950}], "result_cmds": (1956, 1962)},
            {"slug": "sunrongho", "name": "Sun Rồng Hổ", "url": "wss://ws-game.atpman.net/dragontiger", "zone": "ShakeDisk", "plugin": "DragonTigerPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True, "slom": False}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "xocdialive", "name": "Xóc Đĩa Live", "url": "wss://ws-xocdia-ls.atpman.net/websocket", "zone": "Livestream", "plugin": "ShakeDiskLivestreamPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Livestream", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "xocdiaconmuc", "name": "Xóc Đĩa Con Mực", "url": "wss://ws-xdcm.atpman.net/websocket", "zone": "ShakeDisk", "plugin": "SD_ConMucPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "baucualocthu", "name": "Bầu Cua Lộc Thú", "url": "wss://ws-xdcm.atpman.net/websocket", "zone": "ShakeDisk", "plugin": "BauCuaPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Simms", "sub": [{"cmd": 1950}], "result_cmds": (907, 1956)},
            {"slug": "baucua3d", "name": "Bầu Cua", "url": "wss://ws-card.atpman.net/websocket", "zone": "Simms", "plugin": "channelPlugin", "encoding": "json", "token_query": True, "login_extra": {"pid": 4, "subi": True}, "ping_zone": "Simms", "sub": [{"cmd": 307, "gid": 12, "aid": 1}], "join_room": True, "result_cmds": (1104,)},
        ],
    },
}

_started = False
_data_locks = {}
_data_locks_guard = threading.Lock()
_session_locks = {name: threading.Lock() for name in PROVIDERS}
_c5_status = {g["slug"]: {"state": "init", "last_error": None, "last_update": None} for g in C5_GAMES}
_ws_status = {
    p: {g["slug"]: {"state": "init", "last_error": None, "last_update": None} for g in cfg["ws_games"]}
    for p, cfg in PROVIDERS.items()
}
_auth_state = {p: {"state": "init", "last_error": None, "last_update": None} for p in PROVIDERS}


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _get_lock(key):
    with _data_locks_guard:
        if key not in _data_locks:
            _data_locks[key] = threading.Lock()
        return _data_locks[key]


def _data_path(key):
    safe = "".join(c for c in str(key) if c.isalnum() or c in ("-", "_"))
    return os.path.join(DATA_DIR, f"{safe}.json")


def _load(key):
    path = _data_path(key)
    with _get_lock(key):
        if not os.path.isfile(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []


def _save(key, rows):
    path = _data_path(key)
    tmp = f"{path}.tmp"
    with _get_lock(key):
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def _upsert_history(file_key, entries):
    if not entries:
        return 0
    current = _load(file_key)
    by_id = {}
    for row in current:
        if isinstance(row, dict) and row.get("phien") is not None:
            by_id[str(row["phien"])] = row
    added = 0
    for e in entries:
        sid = str(e["phien"])
        if sid not in by_id:
            added += 1
        by_id[sid] = e

    def sort_key(k):
        return (1, int(k)) if k.isdigit() else (0, k)

    merged = [by_id[k] for k in sorted(by_id.keys(), key=sort_key, reverse=True)[:MAX_HISTORY]]
    _save(file_key, merged)
    return added


def _format_simple(history, limit=10):
    out = []
    for row in (history or [])[:limit]:
        if not isinstance(row, dict):
            continue
        xuc = row.get("xuc_xac")
        if isinstance(xuc, list) and len(xuc) >= 3 and all(v is not None for v in xuc[:3]):
            d1, d2, d3 = xuc[0], xuc[1], xuc[2]
            tong = row.get("tong") if row.get("tong") is not None else int(d1) + int(d2) + int(d3)
            out.append({
                "phien": row.get("phien"),
                "xuc_xac": f"{d1} + {d2} + {d3} = {tong}",
                "ket_qua": row.get("ket_qua"),
            })
        else:
            out.append({
                "phien": row.get("phien"),
                "ket_qua": row.get("ket_qua"),
                "last_update": row.get("last_update"),
            })
    return out


def _dice_entry(phien, d1, d2, d3, is_sicbo=False):
    d1, d2, d3 = int(d1), int(d2), int(d3)
    tong = d1 + d2 + d3
    if is_sicbo and d1 == d2 == d3:
        ket_qua = "Bão"
    else:
        ket_qua = "Tài" if tong >= 11 else "Xỉu"
    return {
        "phien": int(phien) if str(phien).isdigit() else str(phien),
        "xuc_xac": [d1, d2, d3],
        "tong": tong,
        "ket_qua": ket_qua,
        "last_update": _now_iso(),
    }


def _generic_entry(phien, ket_qua, raw=None):
    return {
        "phien": int(phien) if str(phien).isdigit() else str(phien),
        "ket_qua": ket_qua,
        "last_update": _now_iso(),
        **({"raw": raw} if raw is not None else {}),
    }


# ---------------------------------------------------------------------------
# Session & 403-aware auto-refresh
# ---------------------------------------------------------------------------
def _session_path(provider):
    cfg = PROVIDERS[provider]
    env_p = os.getenv(cfg["session_env"], "").strip()
    return env_p if env_p else os.path.join(BASE_DIR, cfg["session_file"])


def _unwrap_auth(value, label):
    cur = value
    for _ in range(5):
        if not isinstance(cur, dict):
            break
        if cur.get("accessToken") and cur.get("info") and cur.get("signature"):
            return cur
        cur = cur.get("data")
    raise ValueError(f"Missing accessToken/info/signature in {label} session")


def _load_session(provider):
    cfg = PROVIDERS[provider]
    path = _session_path(provider)
    with _session_locks[provider]:
        if not os.path.isfile(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return _unwrap_auth(json.load(f), cfg["label"])


def _save_session(provider, auth):
    path = _session_path(provider)
    tmp = f"{path}.tmp"
    with _session_locks[provider]:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(auth, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def _http_headers(cfg, token):
    return {
        "accept": "application/json, text/plain, */*",
        "accept-language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
        "authorization": token,
        "origin": cfg["origin"],
        "referer": f"{cfg['origin']}/",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
    }


def _refresh_session(provider, auth, force=False):
    cfg = PROVIDERS[provider]
    now_ms = int(time.time() * 1000)
    expire_in = int(auth.get("expireIn") or 0)
    if not force and expire_in > now_ms + 60_000:
        return auth, None

    token = auth.get("accessToken")
    headers = _http_headers(cfg, token)
    try:
        r = requests.get(f"{cfg['api_origin']}/id?command=loginAccessToken", headers=headers, timeout=15)
        if r.status_code == 403:
            return auth, "403_FORBIDDEN"
        r.raise_for_status()
        new_auth = _unwrap_auth(r.json(), cfg["label"])
        _save_session(provider, new_auth)
        return new_auth, None
    except requests.RequestException as e1:
        if getattr(getattr(e1, "response", None), "status_code", None) == 403:
            return auth, "403_FORBIDDEN"
        rt = auth.get("refreshToken") or (auth.get("info") or {}).get("refreshToken")
        if not rt:
            return auth, "expired_no_refresh"
        try:
            r1 = requests.get(
                f"{cfg['api_origin']}/id",
                params={"command": "refreshToken", "refreshToken": rt},
                headers=headers,
                timeout=15,
            )
            if r1.status_code == 403:
                return auth, "403_FORBIDDEN"
            r1.raise_for_status()
            body = r1.json()
            new_access = (body.get("data") or {}).get("accessToken")
            if body.get("status") != 0 or not new_access:
                return auth, f"refresh_rejected:{body.get('status')}"
            r2 = requests.get(
                f"{cfg['api_origin']}/id?command=loginAccessToken",
                headers=_http_headers(cfg, new_access),
                timeout=15,
            )
            if r2.status_code == 403:
                return auth, "403_FORBIDDEN"
            r2.raise_for_status()
            new_auth = _unwrap_auth(r2.json(), cfg["label"])
            _save_session(provider, new_auth)
            return new_auth, None
        except requests.RequestException as e2:
            sc2 = getattr(getattr(e2, "response", None), "status_code", None)
            if sc2 == 403:
                return auth, "403_FORBIDDEN"
            return auth, f"http_error:{sc2 or 'network'}"


# ---------------------------------------------------------------------------
# C5 Live worker (chạy ẩn danh cho TẤT CẢ 9 game C5)
# ---------------------------------------------------------------------------
def _parse_c5_item(g, sid, result, raw):
    if sid is None or result is None:
        return None
    if g.get("dice"):
        s = str(result).strip()
        if len(s) >= 3 and s[:3].isdigit():
            return _dice_entry(sid, int(s[0]), int(s[1]), int(s[2]), is_sicbo=bool(g.get("is_sicbo")))
        return None
    return _generic_entry(sid, result, raw=raw)


def _parse_c5_frame(g, frame):
    if not isinstance(frame, dict):
        return []
    code = frame.get("code")
    out = []
    if code == 100:
        for item in frame.get("history") or []:
            if isinstance(item, dict):
                e = _parse_c5_item(g, item.get("roundNumber") or item.get("roundId"), item.get("result"), item)
                if e:
                    out.append(e)
    elif code == 104:
        e = _parse_c5_item(g, frame.get("roundNumber") or frame.get("roundId"), frame.get("result"), frame.get("result"))
        if e:
            out.append(e)
    elif code == 101 and str(frame.get("state") or "").lower() in TERMINAL_STATES:
        e = _parse_c5_item(g, frame.get("roundNumber") or frame.get("roundId"), frame.get("result"), frame.get("result"))
        if e:
            out.append(e)
    return out


async def _c5_game_loop(g):
    slug = g["slug"]
    if websockets is None:
        _c5_status[slug] = {"state": "error", "last_error": "Thiếu websockets", "last_update": _now_iso()}
        return
    backoff = 3
    while True:
        try:
            _c5_status[slug] = {"state": "connecting", "last_error": None, "last_update": _now_iso()}
            async with websockets.connect(
                g["url"],
                additional_headers={"Origin": PROVIDERS["sunwin"]["origin"]},
                ping_interval=20,
                ping_timeout=20,
                max_size=10 * 1024 * 1024,
            ) as ws:
                backoff = 3
                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                for req in g["open"]:
                    payload = {k: (today if v == "TODAY" else v) for k, v in req.items()}
                    await ws.send(json.dumps(payload))
                _c5_status[slug] = {"state": "streaming", "last_error": None, "last_update": _now_iso()}
                logger.info(f"✅ [C5:{slug}] Đã kết nối live {g['name']}.")
                async for raw in ws:
                    try:
                        frame = json.loads(raw)
                        entries = _parse_c5_frame(g, frame)
                        if entries:
                            _upsert_history(f"c5-{slug}", entries)
                            _c5_status[slug] = {"state": "streaming", "last_error": None, "last_update": _now_iso()}
                    except Exception:
                        continue
        except Exception as e:
            _c5_status[slug] = {"state": "reconnecting", "last_error": str(e), "last_update": _now_iso()}
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


# ---------------------------------------------------------------------------
# WS games worker (dùng chung 1 hàm refresh auth mỗi provider, không spam 403)
# ---------------------------------------------------------------------------
def _extract_ws_entries(g, payload):
    out = []
    if not isinstance(payload, dict):
        return out
    if isinstance(payload.get("htr"), list):
        for item in payload["htr"]:
            if isinstance(item, dict) and all(item.get(k) is not None for k in ("d1", "d2", "d3", "sid")):
                out.append(_dice_entry(item["sid"], item["d1"], item["d2"], item["d3"], is_sicbo=False))
    cmd = payload.get("cmd")
    if cmd in g.get("result_cmds", ()):
        sid = payload.get("sid") or payload.get("sessionId")
        if sid is not None and all(payload.get(k) is not None for k in ("d1", "d2", "d3")):
            out.append(_dice_entry(sid, payload["d1"], payload["d2"], payload["d3"], is_sicbo=False))
        elif sid is not None:
            res = payload.get("rs") or payload.get("result") or payload.get("r")
            if res is not None:
                out.append(_generic_entry(sid, res, raw=payload))
    return out


async def _ws_ping_task(ws, stop_event, ping_zone, pack_fn):
    seq = 0
    while not stop_event.is_set():
        await asyncio.sleep(5)
        if stop_event.is_set():
            break
        seq += 1
        try:
            await ws.send(pack_fn([7, ping_zone, seq, 0]))
        except Exception:
            break


async def _provider_ws_game_loop(provider, g, shared_auth_box):
    cfg = PROVIDERS[provider]
    slug = g["slug"]
    is_msgpack = g["encoding"] == "msgpack"
    if websockets is None or (is_msgpack and msgpack is None):
        _ws_status[provider][slug] = {"state": "error", "last_error": "Thiếu websockets/msgpack", "last_update": _now_iso()}
        return

    pack_fn = (lambda obj: msgpack.packb(obj, use_bin_type=True)) if is_msgpack else json.dumps
    backoff = 10
    while True:
        auth = shared_auth_box.get("auth")
        warn_code = shared_auth_box.get("warn")
        if not auth:
            _ws_status[provider][slug] = {"state": "no_session", "last_error": f"Thiếu {cfg['session_file']}", "last_update": _now_iso()}
            await asyncio.sleep(30)
            continue

        ws_token = auth.get("wsToken") or (auth.get("info") or {}).get("wsToken")
        info = auth.get("info") or {}
        signature = auth.get("signature") or ""
        if not ws_token:
            _ws_status[provider][slug] = {"state": "no_wstoken", "last_error": "Session thiếu wsToken", "last_update": _now_iso()}
            await asyncio.sleep(60)
            continue

        url = f"{g['url']}?token={ws_token}" if g.get("token_query") else g["url"]
        try:
            async with websockets.connect(
                url,
                additional_headers={"Origin": cfg["origin"]},
                ping_interval=None,
                max_size=10 * 1024 * 1024,
            ) as ws:
                backoff = 10
                opts = {"info": json.dumps(info), "signature": signature, **g.get("login_extra", {})}
                await ws.send(pack_fn([1, g["zone"], "", "", opts]))

                stop_ping = asyncio.Event()
                ping_task = None
                try:
                    async for raw in ws:
                        try:
                            frame = msgpack.unpackb(raw, raw=False) if (is_msgpack and isinstance(raw, (bytes, bytearray))) else json.loads(raw)
                        except Exception:
                            continue
                        if isinstance(frame, list) and frame:
                            if frame[0] == 1:
                                if len(frame) > 1 and frame[1] is True:
                                    for sub in g["sub"]:
                                        await ws.send(pack_fn([6, g["zone"], g["plugin"], sub]))
                                    _ws_status[provider][slug] = {"state": "streaming", "last_error": None, "last_update": _now_iso()}
                                    if ping_task is None:
                                        ping_task = asyncio.create_task(_ws_ping_task(ws, stop_ping, g["ping_zone"], pack_fn))
                                else:
                                    msg = "Session hết hạn & /id bị 403" if warn_code == "403_FORBIDDEN" else "Token bị từ chối"
                                    _ws_status[provider][slug] = {"state": "auth_failed", "last_error": msg, "last_update": _now_iso()}
                                    await asyncio.sleep(300 if warn_code == "403_FORBIDDEN" else 30)
                                    break
                            elif frame[0] == 2:
                                _ws_status[provider][slug] = {"state": "logged_out", "last_error": "Server kết thúc phiên", "last_update": _now_iso()}
                                await asyncio.sleep(30)
                                break
                            elif g.get("join_room") and frame[0] == 5 and len(frame) > 1 and isinstance(frame[1], dict) and frame[1].get("cmd") == 307 and frame[1].get("ri"):
                                ri = frame[1]["ri"]
                                await ws.send(pack_fn([3, g["zone"], ri.get("rid"), ri.get("pwd") or ""]))
                            elif len(frame) > 1 and isinstance(frame[1], dict):
                                entries = _extract_ws_entries(g, frame[1])
                                if entries:
                                    _upsert_history(f"{provider}-{slug}", entries)
                                    _ws_status[provider][slug] = {"state": "streaming", "last_error": None, "last_update": _now_iso()}
                finally:
                    stop_ping.set()
                    if ping_task:
                        ping_task.cancel()
        except Exception as e:
            _ws_status[provider][slug] = {"state": "reconnecting", "last_error": str(e), "last_update": _now_iso()}
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 120)


async def _provider_supervisor(provider):
    cfg = PROVIDERS[provider]
    shared_auth_box = {"auth": None, "warn": None}
    tasks_started = False
    while True:
        try:
            auth = _load_session(provider)
            if not auth:
                _auth_state[provider] = {"state": "no_session", "last_error": f"Thiếu {cfg['session_file']}", "last_update": _now_iso()}
                await asyncio.sleep(60)
                continue
            auth, warn = await asyncio.to_thread(_refresh_session, provider, auth, False)
            shared_auth_box["auth"] = auth
            shared_auth_box["warn"] = warn
            if warn == "403_FORBIDDEN":
                _auth_state[provider] = {"state": "auth_403", "last_error": f"{cfg['label']} /id bị 403 (ẩn token). Các bàn C5 Live vẫn chạy bình thường.", "last_update": _now_iso()}
                logger.warning(f"⚠️ [{cfg['label']}] /id trả 403 (đã ẩn token). Tạm nghỉ 5 phút. 9 bàn C5 Live vẫn chạy bình thường!")
            elif warn:
                _auth_state[provider] = {"state": "auth_warn", "last_error": warn, "last_update": _now_iso()}
            else:
                _auth_state[provider] = {"state": "ok", "last_error": None, "last_update": _now_iso()}

            if not tasks_started:
                tasks_started = True
                for g in cfg["ws_games"]:
                    asyncio.create_task(_provider_ws_game_loop(provider, g, shared_auth_box))
        except Exception as e:
            _auth_state[provider] = {"state": "error", "last_error": str(e), "last_update": _now_iso()}
        await asyncio.sleep(300)


def _run_async(coro_fn):
    def runner():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(coro_fn())
        finally:
            loop.close()
    threading.Thread(target=runner, daemon=True).start()


def start_background():
    global _started
    if _started:
        return
    _started = True
    for g in C5_GAMES:
        _run_async(lambda game=g: _c5_game_loop(game))
    for p in PROVIDERS:
        _run_async(lambda prov=p: _provider_supervisor(prov))


# ---------------------------------------------------------------------------
# API Routes — Full games Sunwin & 789Club
# ---------------------------------------------------------------------------
def _limit():
    return max(1, min(request.args.get("limit", 10, type=int), 100))


def _get_game_data(provider, slug):
    slug = slug.lower()
    if slug in C5_BY_SLUG:
        return _load(f"c5-{slug}")
    return _load(f"{provider}-{slug}")


@bp.route("/api/sun_789/games", methods=["GET"])
def list_games():
    return jsonify({
        "c5_live_no_token": [
            {"slug": g["slug"], "name": g["name"], "sunwin": f"/api/sunwin/{g['slug']}", "789club": f"/api/789club/{g['slug']}", "status": _c5_status[g["slug"]]}
            for g in C5_GAMES
        ],
        "sunwin_ws": [
            {"slug": g["slug"], "name": g["name"], "endpoint": f"/api/sunwin/{g['slug']}", "status": _ws_status["sunwin"][g["slug"]]}
            for g in PROVIDERS["sunwin"]["ws_games"]
        ],
        "789club_ws": [
            {"slug": g["slug"], "name": g["name"], "endpoint": f"/api/789club/{g['slug']}", "status": _ws_status["789club"][g["slug"]]}
            for g in PROVIDERS["789club"]["ws_games"]
        ],
    })


@bp.route("/api/sun_789/status", methods=["GET"])
@bp.route("/api/sunwin/status", methods=["GET"])
@bp.route("/api/789club/status", methods=["GET"])
def full_status():
    return jsonify({"auth": _auth_state, "c5_live": _c5_status, "ws": _ws_status})


@bp.route("/api/sunwin/raw", methods=["GET"])
def sunwin_raw():
    return jsonify({
        "auth": _auth_state["sunwin"],
        "c5_live": {g["slug"]: _load(f"c5-{g['slug']}") for g in C5_GAMES},
        "ws": {g["slug"]: _load(f"sunwin-{g['slug']}") for g in PROVIDERS["sunwin"]["ws_games"]},
    })


@bp.route("/api/789club/raw", methods=["GET"])
def club789_raw():
    return jsonify({
        "auth": _auth_state["789club"],
        "c5_live": {g["slug"]: _load(f"c5-{g['slug']}") for g in C5_GAMES},
        "ws": {g["slug"]: _load(f"789club-{g['slug']}") for g in PROVIDERS["789club"]["ws_games"]},
    })


@bp.route("/api/sun_789/all", methods=["GET"])
def combined_all():
    lim = _limit()
    return jsonify({
        "c5_live": {g["slug"]: _format_simple(_load(f"c5-{g['slug']}"), limit=lim) for g in C5_GAMES},
        "sunwin": {g["slug"]: _format_simple(_load(f"sunwin-{g['slug']}"), limit=lim) for g in PROVIDERS["sunwin"]["ws_games"]},
        "789club": {g["slug"]: _format_simple(_load(f"789club-{g['slug']}"), limit=lim) for g in PROVIDERS["789club"]["ws_games"]},
    })


@bp.route("/api/sunwin/<slug>", methods=["GET"])
def sunwin_game(slug):
    return jsonify(_format_simple(_get_game_data("sunwin", slug), limit=_limit()))


@bp.route("/api/789club/<slug>", methods=["GET"])
def club789_game(slug):
    return jsonify(_format_simple(_get_game_data("789club", slug), limit=_limit()))


if __name__ == "__main__":
    app = Flask(__name__)
    CORS(app)
    app.register_blueprint(bp)

    @app.route("/", methods=["GET"])
    def index():
        return jsonify({
            "service": "Sunwin + 789Club FULL GAME Live API",
            "c5_live_games": [g["slug"] for g in C5_GAMES],
            "sunwin_ws_games": [g["slug"] for g in PROVIDERS["sunwin"]["ws_games"]],
            "789club_ws_games": [g["slug"] for g in PROVIDERS["789club"]["ws_games"]],
            "endpoints": ["/api/sun_789/games", "/api/sun_789/status", "/api/sun_789/all?limit=10"],
        })

    start_background()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=False)
