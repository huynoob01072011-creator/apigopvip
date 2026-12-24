"""
sun_789.py — Gộp toàn bộ Sunwin + 789Club (chỉ Tài Xỉu & Sicbo Live C5) vào 1 file duy nhất.
Có thể chạy độc lập:
    python3 sun_789.py
Hoặc import làm Blueprint trong app.py:
    import sun_789
    app.register_blueprint(sun_789.bp)
    sun_789.start_background()

Nguồn session (cùng thư mục hoặc qua biến môi trường):
    - Sunwin:  SUNWIN_SESSION_FILE  hoặc  sunwin_session.json
    - 789Club: C789_SESSION_FILE    hoặc  789club_session.json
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
SICBO_WS_URL = "wss://sicbo-api.streamingtp.com/ws?tableId=77783&gameId=sb_77783"

# Cấu hình chỉ lấy Tài Xỉu & Sicbo Live C5 cho Sunwin và 789Club
PROVIDERS = {
    "sunwin": {
        "label": "Sunwin",
        "tx_key": "sunwin-tx",
        "sicbo_key": "sunwin-sicbo",
        "api_origin": os.getenv("SUNWIN_API_ORIGIN", "https://api.azhkthg1.net").rstrip("/"),
        "origin": os.getenv("SUNWIN_ORIGIN", "https://web.sunwin.republican"),
        "tx_ws_url": "wss://websocket.azhkthg1.net/wsbinary",
        "encoding": "msgpack",
        "plugin": "taixiuPlugin",
        "sub_cmd": 1005,
        "result_cmds": (1003, 1004),
        "session_env": "SUNWIN_SESSION_FILE",
        "session_file": "sunwin_session.json",
    },
    "789club": {
        "label": "789Club",
        "tx_key": "789club-tx",
        "sicbo_key": "789club-sicbo",
        "api_origin": os.getenv("C789_API_ORIGIN", "https://api.atpman.net").rstrip("/"),
        "origin": os.getenv("C789_ORIGIN", "https://play.789club.hamburg"),
        "tx_ws_url": "wss://ws-mini.atpman.net/websocket",
        "encoding": "json",
        "plugin": "taixiuCommonPlugin",
        "sub_cmd": 2100,
        "result_cmds": (2106, 2116),
        "session_env": "C789_SESSION_FILE",
        "session_file": "789club_session.json",
    },
}

_started = False
_data_locks = {}
_data_locks_guard = threading.Lock()
_session_locks = {name: threading.Lock() for name in PROVIDERS}
_status = {
    name: {
        "tx": {"state": "init", "last_error": None, "last_update": None},
        "sicbo": {"state": "init", "last_error": None, "last_update": None},
    }
    for name in PROVIDERS
}


# ---------------------------------------------------------------------------
# Storage & format helpers (độc lập, không phụ thuộc file ngoài)
# ---------------------------------------------------------------------------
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


def _format_simple(history, limit=10):
    """Định dạng gọn: [{"phien": ..., "xuc_xac": "2 + 4 + 1 = 7", "ket_qua": "Xỉu"}, ...]"""
    out = []
    for row in (history or [])[:limit]:
        if not isinstance(row, dict):
            continue
        xuc = row.get("xuc_xac")
        if isinstance(xuc, list) and len(xuc) >= 3 and all(v is not None for v in xuc[:3]):
            d1, d2, d3 = xuc[0], xuc[1], xuc[2]
            tong = row.get("tong") if row.get("tong") is not None else int(d1) + int(d2) + int(d3)
            xx_str = f"{d1} + {d2} + {d3} = {tong}"
        else:
            xx_str = None
        out.append({
            "phien": row.get("phien"),
            "xuc_xac": xx_str,
            "ket_qua": row.get("ket_qua"),
        })
    return out


def _set_status(provider, kind, state, err=None):
    _status[provider][kind] = {
        "state": state,
        "last_error": str(err) if err else None,
        "last_update": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def _dice_entry(phien, d1, d2, d3, is_sicbo=False):
    d1, d2, d3 = int(d1), int(d2), int(d3)
    tong = d1 + d2 + d3
    if is_sicbo and d1 == d2 == d3:
        ket_qua = "Bão"
    else:
        ket_qua = "Tài" if tong >= 11 else "Xỉu"
    return {
        "phien": int(phien),
        "xuc_xac": [d1, d2, d3],
        "tong": tong,
        "ket_qua": ket_qua,
        "last_update": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def _upsert_history(file_key, entries):
    if not entries:
        return 0
    current = _load(file_key)
    by_id = {}
    for row in current:
        if isinstance(row, dict) and row.get("phien") is not None:
            try:
                by_id[int(row["phien"])] = row
            except Exception:
                pass
    added = 0
    for e in entries:
        sid = int(e["phien"])
        if sid not in by_id:
            added += 1
        by_id[sid] = e
    merged = [by_id[k] for k in sorted(by_id.keys(), reverse=True)[:MAX_HISTORY]]
    _save(file_key, merged)
    return added


# ---------------------------------------------------------------------------
# Session & token auto-refresh (chung cho Sunwin và 789Club)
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
    raise ValueError(f"Missing accessToken/info/signature in {label} session response")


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


def _refresh_session(provider, auth, force=False):
    cfg = PROVIDERS[provider]
    now_ms = int(time.time() * 1000)
    expire_in = int(auth.get("expireIn") or 0)
    if not force and expire_in > now_ms + 60_000:
        return auth

    token = auth.get("accessToken")
    headers = {"accept": "application/json", "authorization": token, "origin": cfg["origin"]}
    try:
        r = requests.get(f"{cfg['api_origin']}/id?command=loginAccessToken", headers=headers, timeout=15)
        r.raise_for_status()
        new_auth = _unwrap_auth(r.json(), cfg["label"])
        _save_session(provider, new_auth)
        return new_auth
    except Exception as first_err:
        rt = auth.get("refreshToken") or (auth.get("info") or {}).get("refreshToken")
        if not rt:
            raise RuntimeError(f"{cfg['label']} session expired & missing refreshToken: {first_err}")
        r1 = requests.get(
            f"{cfg['api_origin']}/id",
            params={"command": "refreshToken", "refreshToken": rt},
            headers=headers,
            timeout=15,
        )
        r1.raise_for_status()
        body = r1.json()
        new_access = (body.get("data") or {}).get("accessToken")
        if body.get("status") != 0 or not new_access:
            raise RuntimeError(f"{cfg['label']} refreshToken rejected: {body.get('message') or body.get('status')}")
        r2 = requests.get(
            f"{cfg['api_origin']}/id?command=loginAccessToken",
            headers={"accept": "application/json", "authorization": new_access, "origin": cfg["origin"]},
            timeout=15,
        )
        r2.raise_for_status()
        new_auth = _unwrap_auth(r2.json(), cfg["label"])
        _save_session(provider, new_auth)
        return new_auth


# ---------------------------------------------------------------------------
# Sicbo Live C5 observer socket (dùng chung cho Sunwin & 789Club, không cần token)
# ---------------------------------------------------------------------------
def _parse_c5_result(result_str):
    s = str(result_str or "").strip()
    if len(s) >= 3 and s[:3].isdigit():
        return int(s[0]), int(s[1]), int(s[2])
    return None


def _parse_c5_frame(frame):
    if not isinstance(frame, dict):
        return []
    code = frame.get("code")
    out = []
    if code == 100:
        for item in frame.get("history") or []:
            if not isinstance(item, dict):
                continue
            sid = item.get("roundNumber") or item.get("roundId")
            dice = _parse_c5_result(item.get("result"))
            if sid is not None and str(sid).isdigit() and dice:
                out.append(_dice_entry(sid, *dice, is_sicbo=True))
    elif code == 104:
        sid = frame.get("roundNumber") or frame.get("roundId")
        dice = _parse_c5_result(frame.get("result"))
        if sid is not None and str(sid).isdigit() and dice:
            out.append(_dice_entry(sid, *dice, is_sicbo=True))
    elif code == 101:
        state = str(frame.get("state") or "").lower()
        if state in ("result", "showresults", "end", "ended", "finished", "settled"):
            sid = frame.get("roundNumber") or frame.get("roundId")
            dice = _parse_c5_result(frame.get("result"))
            if sid is not None and str(sid).isdigit() and dice:
                out.append(_dice_entry(sid, *dice, is_sicbo=True))
    return out


async def _sicbo_shared_loop():
    """Kết nối 1 socket Sicbo Live C5 duy nhất và cập nhật cả Sunwin lẫn 789Club."""
    if websockets is None:
        for p in PROVIDERS:
            _set_status(p, "sicbo", "error", "Thiếu package websockets")
        logger.warning("⚠️ Sicbo Live C5 cần package websockets.")
        return

    backoff = 3
    while True:
        try:
            for p in PROVIDERS:
                _set_status(p, "sicbo", "connecting")
            async with websockets.connect(
                SICBO_WS_URL,
                additional_headers={"Origin": PROVIDERS["sunwin"]["origin"]},
                ping_interval=20,
                ping_timeout=20,
                max_size=10 * 1024 * 1024,
            ) as ws:
                backoff = 3
                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                await ws.send(json.dumps({
                    "code": 216,
                    "type": "day",
                    "date": today,
                    "gameId": "sb_77783",
                    "tableId": "77783",
                }))
                for p in PROVIDERS:
                    _set_status(p, "sicbo", "streaming")
                logger.info("✅ [Sicbo C5] Đã kết nối live observer socket cho Sunwin + 789Club.")
                async for raw in ws:
                    try:
                        frame = json.loads(raw)
                        entries = _parse_c5_frame(frame)
                        if entries:
                            for p, cfg in PROVIDERS.items():
                                _upsert_history(cfg["sicbo_key"], entries)
                                _set_status(p, "sicbo", "streaming")
                    except Exception:
                        continue
        except Exception as e:
            for p in PROVIDERS:
                _set_status(p, "sicbo", "reconnecting", e)
            logger.warning(f"⚠️ [Sicbo C5] Mất kết nối ({e}), thử lại sau {backoff}s...")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


# ---------------------------------------------------------------------------
# Tài Xỉu WebSocket worker (hỗ trợ cả MessagePack cho Sunwin & JSON cho 789Club)
# ---------------------------------------------------------------------------
def _extract_tx_entries(payload, result_cmds):
    out = []
    if not isinstance(payload, dict):
        return out
    if isinstance(payload.get("htr"), list):
        for item in payload["htr"]:
            if isinstance(item, dict) and all(item.get(k) is not None for k in ("d1", "d2", "d3", "sid")):
                out.append(_dice_entry(item["sid"], item["d1"], item["d2"], item["d3"], is_sicbo=False))
    if payload.get("cmd") in result_cmds:
        sid = payload.get("sid")
        if sid is not None and all(payload.get(k) is not None for k in ("d1", "d2", "d3")):
            out.append(_dice_entry(sid, payload["d1"], payload["d2"], payload["d3"], is_sicbo=False))
    return out


async def _ws_ping_task(ws, stop_event, pack_fn):
    seq = 0
    while not stop_event.is_set():
        await asyncio.sleep(5)
        if stop_event.is_set():
            break
        seq += 1
        try:
            await ws.send(pack_fn([7, "Simms", seq, 0]))
        except Exception:
            break


async def _tx_loop(provider):
    cfg = PROVIDERS[provider]
    label = cfg["label"]
    is_msgpack = cfg["encoding"] == "msgpack"

    if websockets is None or (is_msgpack and msgpack is None):
        need = "websockets và msgpack" if is_msgpack else "websockets"
        _set_status(provider, "tx", "error", f"Thiếu package {need}")
        logger.warning(f"⚠️ [{label} TX] Cần package {need}.")
        return

    pack_fn = (lambda obj: msgpack.packb(obj, use_bin_type=True)) if is_msgpack else json.dumps
    backoff = 5
    force_refresh = False

    while True:
        try:
            auth = _load_session(provider)
            if not auth:
                _set_status(provider, "tx", "no_session", f"Thiếu {cfg['session_file']} / {cfg['session_env']}")
                logger.warning(f"⚠️ [{label} TX] Chưa có {cfg['session_file']}, thử lại sau 30s...")
                await asyncio.sleep(30)
                continue

            _set_status(provider, "tx", "refreshing_token")
            auth = await asyncio.to_thread(_refresh_session, provider, auth, force_refresh)
            force_refresh = False

            ws_token = auth.get("wsToken") or (auth.get("info") or {}).get("wsToken")
            info = auth.get("info") or {}
            signature = auth.get("signature") or ""
            if not ws_token:
                raise RuntimeError("Session thiếu wsToken")

            _set_status(provider, "tx", "connecting")
            url = f"{cfg['tx_ws_url']}?token={ws_token}"
            async with websockets.connect(
                url,
                additional_headers={"Origin": cfg["origin"]},
                ping_interval=None,
                max_size=10 * 1024 * 1024,
            ) as ws:
                backoff = 5
                login_frame = [1, "MiniGame", "", "", {"info": json.dumps(info), "signature": signature}]
                await ws.send(pack_fn(login_frame))

                stop_ping = asyncio.Event()
                ping_task = None
                try:
                    async for raw in ws:
                        try:
                            if is_msgpack and isinstance(raw, (bytes, bytearray)):
                                frame = msgpack.unpackb(raw, raw=False)
                            else:
                                frame = json.loads(raw)
                        except Exception:
                            continue

                        if isinstance(frame, list) and frame:
                            if frame[0] == 1:
                                if len(frame) > 1 and frame[1] is True:
                                    await ws.send(pack_fn([6, "MiniGame", cfg["plugin"], {"cmd": cfg["sub_cmd"]}]))
                                    _set_status(provider, "tx", "streaming")
                                    logger.info(f"✅ [{label} TX] Đăng nhập thành công & subscribe cmd {cfg['sub_cmd']}.")
                                    if ping_task is None:
                                        ping_task = asyncio.create_task(_ws_ping_task(ws, stop_ping, pack_fn))
                                else:
                                    force_refresh = True
                                    _set_status(provider, "tx", "auth_retry", "Token bị từ chối, đang force-refresh...")
                                    logger.warning(f"⚠️ [{label} TX] Token bị từ chối, sẽ force-refresh.")
                                    break
                            elif frame[0] == 2:
                                _set_status(provider, "tx", "logged_out", "Server kết thúc phiên")
                                logger.warning(f"⚠️ [{label} TX] Server kết thúc phiên.")
                                break
                            elif len(frame) > 1 and isinstance(frame[1], dict):
                                entries = _extract_tx_entries(frame[1], cfg["result_cmds"])
                                if entries:
                                    _upsert_history(cfg["tx_key"], entries)
                                    _set_status(provider, "tx", "streaming")
                finally:
                    stop_ping.set()
                    if ping_task:
                        ping_task.cancel()
        except Exception as e:
            _set_status(provider, "tx", "reconnecting", e)
            logger.warning(f"⚠️ [{label} TX] Lỗi ({e}), thử lại sau {backoff}s...")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


def _run_async_worker(coro_fn):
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
    _run_async_worker(_sicbo_shared_loop)
    _run_async_worker(lambda: _tx_loop("sunwin"))
    _run_async_worker(lambda: _tx_loop("789club"))


# ---------------------------------------------------------------------------
# API Routes — Sunwin & 789Club (Tài Xỉu + Sicbo)
# ---------------------------------------------------------------------------
def _limit():
    return max(1, min(request.args.get("limit", 10, type=int), 100))


@bp.route("/api/sunwin/status", methods=["GET"])
def sunwin_status():
    return jsonify(_status["sunwin"])


@bp.route("/api/sunwin/raw", methods=["GET"])
def sunwin_raw():
    return jsonify({
        "status": _status["sunwin"],
        "taixiu": _load(PROVIDERS["sunwin"]["tx_key"]),
        "sicbo": _load(PROVIDERS["sunwin"]["sicbo_key"]),
    })


@bp.route("/api/sunwin/taixiu", methods=["GET"])
def sunwin_taixiu():
    return jsonify(_format_simple(_load(PROVIDERS["sunwin"]["tx_key"]), limit=_limit()))


@bp.route("/api/sunwin/sicbo", methods=["GET"])
def sunwin_sicbo():
    return jsonify(_format_simple(_load(PROVIDERS["sunwin"]["sicbo_key"]), limit=_limit()))


@bp.route("/api/789club/status", methods=["GET"])
def club789_status():
    return jsonify(_status["789club"])


@bp.route("/api/789club/raw", methods=["GET"])
def club789_raw():
    return jsonify({
        "status": _status["789club"],
        "taixiu": _load(PROVIDERS["789club"]["tx_key"]),
        "sicbo": _load(PROVIDERS["789club"]["sicbo_key"]),
    })


@bp.route("/api/789club/taixiu", methods=["GET"])
def club789_taixiu():
    return jsonify(_format_simple(_load(PROVIDERS["789club"]["tx_key"]), limit=_limit()))


@bp.route("/api/789club/sicbo", methods=["GET"])
def club789_sicbo():
    return jsonify(_format_simple(_load(PROVIDERS["789club"]["sicbo_key"]), limit=_limit()))


@bp.route("/api/sun_789/status", methods=["GET"])
def combined_status():
    return jsonify(_status)


@bp.route("/api/sun_789/all", methods=["GET"])
def combined_all():
    lim = _limit()
    return jsonify({
        "sunwin": {
            "taixiu": _format_simple(_load(PROVIDERS["sunwin"]["tx_key"]), limit=lim),
            "sicbo": _format_simple(_load(PROVIDERS["sunwin"]["sicbo_key"]), limit=lim),
        },
        "789club": {
            "taixiu": _format_simple(_load(PROVIDERS["789club"]["tx_key"]), limit=lim),
            "sicbo": _format_simple(_load(PROVIDERS["789club"]["sicbo_key"]), limit=lim),
        },
    })


# ---------------------------------------------------------------------------
# Chạy độc lập nếu gọi trực tiếp: python3 sun_789.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app = Flask(__name__)
    CORS(app)
    app.register_blueprint(bp)

    @app.route("/", methods=["GET"])
    def index():
        return jsonify({
            "service": "Sunwin + 789Club Live API (Tài Xỉu & Sicbo)",
            "status": _status,
            "endpoints": [
                "/api/sunwin/taixiu?limit=10",
                "/api/sunwin/sicbo?limit=10",
                "/api/sunwin/raw",
                "/api/sunwin/status",
                "/api/789club/taixiu?limit=10",
                "/api/789club/sicbo?limit=10",
                "/api/789club/raw",
                "/api/789club/status",
                "/api/sun_789/all?limit=10",
                "/api/sun_789/status",
            ],
        })

    start_background()
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
