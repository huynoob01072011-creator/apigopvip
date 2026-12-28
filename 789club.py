#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
789club.py - Gộp toàn bộ core/789club/ thành 1 file Python duy nhất.

Bao gồm đầy đủ:
  - c789-url: Cấu hình domain web/API (C789_URL, C789_API_ORIGIN).
  - redact: Che giấu token/password trong log lỗi.
  - http: Gọi HTTP JSON / Form.
  - session: Lưu/đọc sessions/789-session.json, tự refresh (loginAccessToken / refreshToken) & relogin.
  - login: Đăng nhập /id (loginWebHash, secret YICQFXSBCASEMZWKJBQH, lưu deviceId).
  - ws-client: Kết nối Tài Xỉu (ws-mini, taixiuCommonPlugin cmd 2100), Tài Xỉu Live, Xóc Đĩa Live, C5 Live bằng NativeWebSocket (stdlib).
  - provider-client: Hỗ trợ sport & volta endpoints.
  - Flask Blueprint: Cung cấp API /api/789club/<slug> cho app.py.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

from sunwin import NativeWebSocket, decode_msgpack, http_request

try:
    import storage
except ImportError:
    storage = None  # type: ignore

logger = logging.getLogger("789club")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_C789_URL = "https://play.789club.hamburg"
DEFAULT_API_ORIGIN = "https://api.atpman.net"
DEFAULT_LOGIN_SECRET = "YICQFXSBCASEMZWKJBQH"
# Dữ liệu JSON đã gộp trực tiếp vào code (không cần thư mục account/, sessions/, data/)
EMBEDDED_ACCOUNT_DATA = {"accounts": [{"username": "qqaassdd", "password": "111222333L"}]}
EMBEDDED_DEVICE_ID = "aywgPc97q4PpTBVWb0g"
EMBEDDED_SESSION_DATA = {"accessToken": "b6fa7c9c03854ffeaaa35824ccec60f2", "refreshToken": "36f5b75c08b24f7fa78821e3bf7d288f.144a3efc2d944e33b39e7b65c73ff1f8", "expireIn": 1798359740385, "info": {"ipAddress": "2401:d800:2719:3233:5160:d0c9:79e7:93fa", "wsToken": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJnZW5kZXIiOjAsImNhblZpZXdTdGF0IjpmYWxzZSwiZGlzcGxheU5hbWUiOiJkZnl1dmdzYmFobmoiLCJib3QiOjAsImlzTWVyY2hhbnQiOmZhbHNlLCJ2ZXJpZmllZEJhbmtBY2NvdW50IjpmYWxzZSwicGxheUV2ZW50TG9iYnkiOmZhbHNlLCJjdXN0b21lcklkIjo3Mzc3NjIwNCwiYWZmSWQiOiI3ODkiLCJiYW5uZWQiOmZhbHNlLCJicmFuZCI6Ijc4OS5jbHViIiwiZW1haWwiOiIiLCJ0aW1lc3RhbXAiOjE3OTgzNTg1NDAzODUsImxvY2tHYW1lcyI6W10sImFtb3VudCI6MCwibG9ja0NoYXQiOmZhbHNlLCJwaG9uZVZlcmlmaWVkIjpmYWxzZSwiaXBBZGRyZXNzIjoiMjQwMTpkODAwOjI3MTk6MzIzMzo1MTYwOmQwYzk6NzllNzo5M2ZhIiwibXV0ZSI6ZmFsc2UsImF2YXRhciI6Imh0dHBzOi8vYXBpLnhldWkuaW8vaW1hZ2VzL2F2YXRhci9hdmF0YXJfMjAucG5nIiwicGxhdGZvcm1JZCI6NCwidXNlcklkIjoiMmE3YmJlYzUtZmJiZC00MzNhLWE3NzQtYTZmMjc3ZDc2YzEwIiwiZW1haWxWZXJpZmllZCI6bnVsbCwicmVnVGltZSI6MTc5NjkwNzE5MjQ1MCwicGhvbmUiOiIiLCJkZXBvc2l0IjpmYWxzZSwidXNlcm5hbWUiOiJTOF9xcWFhc3NkZCJ9.hU_8Ba_dwyb6eq6gjXyadP0PVVXQRZ-zr04kgQvuvaE", "locale": "vi", "userId": "2a7bbec5-fbbd-433a-a774-a6f277d76c10", "username": "S8_qqaassdd", "timestamp": 1798358540385, "refreshToken": "36f5b75c08b24f7fa78821e3bf7d288f.144a3efc2d944e33b39e7b65c73ff1f8"}, "signature": "05E04BC409491AC68D06C6D1B47C52CFA43F7C0968966D587606C0798CB2437BA25B995AD2DAD6EC99D1AE12C3453FC4B747059139B539A20465DFEB69AFE5300161F9DF8686E04E673B80E3B77C9E75621C1C996E424B38B127EC1403BE4915E6709556710C36F2134B06168A823041457323031F6E542D68183EB682F41D88", "wsToken": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJnZW5kZXIiOjAsImNhblZpZXdTdGF0IjpmYWxzZSwiZGlzcGxheU5hbWUiOiJkZnl1dmdzYmFobmoiLCJib3QiOjAsImlzTWVyY2hhbnQiOmZhbHNlLCJ2ZXJpZmllZEJhbmtBY2NvdW50IjpmYWxzZSwicGxheUV2ZW50TG9iYnkiOmZhbHNlLCJjdXN0b21lcklkIjo3Mzc3NjIwNCwiYWZmSWQiOiI3ODkiLCJiYW5uZWQiOmZhbHNlLCJicmFuZCI6Ijc4OS5jbHViIiwiZW1haWwiOiIiLCJ0aW1lc3RhbXAiOjE3OTgzNTg1NDAzODUsImxvY2tHYW1lcyI6W10sImFtb3VudCI6MCwibG9ja0NoYXQiOmZhbHNlLCJwaG9uZVZlcmlmaWVkIjpmYWxzZSwiaXBBZGRyZXNzIjoiMjQwMTpkODAwOjI3MTk6MzIzMzo1MTYwOmQwYzk6NzllNzo5M2ZhIiwibXV0ZSI6ZmFsc2UsImF2YXRhciI6Imh0dHBzOi8vYXBpLnhldWkuaW8vaW1hZ2VzL2F2YXRhci9hdmF0YXJfMjAucG5nIiwicGxhdGZvcm1JZCI6NCwidXNlcklkIjoiMmE3YmJlYzUtZmJiZC00MzNhLWE3NzQtYTZmMjc3ZDc2YzEwIiwiZW1haWxWZXJpZmllZCI6bnVsbCwicmVnVGltZSI6MTc5NjkwNzE5MjQ1MCwicGhvbmUiOiIiLCJkZXBvc2l0IjpmYWxzZSwidXNlcm5hbWUiOiJTOF9xcWFhc3NkZCJ9.hU_8Ba_dwyb6eq6gjXyadP0PVVXQRZ-zr04kgQvuvaE", "message": "Thành công"}
EMBEDDED_INITIAL_HISTORY = {
    "789club-tx": [{"ket_qua": "Xỉu", "phien": 3265235, "xuc_xac": "1 + 1 + 3 = 5"}],
    "789club-sicbo": [],
}

DEFAULT_SESSION_FILE = ""
DEFAULT_ACCOUNT_FILE = ""

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/138.0.0.0 Safari/537.36"
)

_SENSITIVE_RE = re.compile(
    r"(?i)(token|password|signature|authorization|refreshToken|accessToken|wsToken|secret)"
    r"([\"']?\s*[:=]\s*[\"']?)([^\"'\s&,}]+)"
)

GAMES_789: List[Dict[str, Any]] = [
    {
        "key": "789club-tx",
        "slug": "tx",
        "name": "789Club Tài Xỉu",
        "adapter": "ws",
        "gameId": 100,
        "url": "wss://ws-mini.atpman.net/websocket",
        "zone": "MiniGame",
        "plugin": "taixiuCommonPlugin",
        "pingZone": "Simms",
        "tokenQuery": True,
        "subscriptions": [{"cmd": 2100}],
    },
    {
        "key": "789club-sicbo",
        "slug": "sicbo",
        "name": "789Club Sicbo MD5 / Tài Phú",
        "adapter": "sicbo",
        "gameId": 407,
        "serviceId": "3986",
        "api": "https://api.xeuigogo.info",
        "url": "wss://wsg02.xeuigogo.info/socket.io/",
    },
]


# ===================== UTILS & REDACT =====================

def now_ms() -> int:
    return int(time.time() * 1000)


def iso_now() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def redact(text: Any) -> str:
    return _SENSITIVE_RE.sub(r"\1\2[REDACTED]", str(text or ""))


def _normalize_origin(value: str, label: str = "C789_URL") -> str:
    raw = str(value or "").strip()
    if not raw:
        raise ValueError(f"Invalid {label}: empty")
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = f"https://{raw}"
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid {label}: {raw}")
    return f"{parsed.scheme.lower()}://{parsed.netloc}"


def c789_origin() -> str:
    return _normalize_origin(os.environ.get("C789_URL", DEFAULT_C789_URL), "C789_URL")


def c789_api_origin() -> str:
    return _normalize_origin(os.environ.get("C789_API_ORIGIN", DEFAULT_API_ORIGIN), "C789_API_ORIGIN")


# ===================== HTTP HELPERS =====================

def get_json(
    url: str,
    *,
    token: Optional[str] = None,
    method: str = "GET",
    body: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout_ms: int = 20000,
) -> Dict[str, Any]:
    hdrs = {
        "Accept": "application/json",
        "Origin": c789_origin(),
        "Referer": f"{c789_origin()}/",
        "User-Agent": BROWSER_USER_AGENT,
    }
    if token:
        hdrs["Authorization"] = token
    payload_str = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        payload_str = json.dumps(body, separators=(",", ":"))
    if headers:
        hdrs.update(headers)
    res = http_request(url, method=method, headers=hdrs, body=payload_str, timeout_ms=timeout_ms)
    code = int(res.get("status_code", 0))
    if code < 200 or code >= 300:
        parsed_u = urllib.parse.urlsplit(url)
        raise RuntimeError(f"HTTP {code} at {parsed_u.scheme}://{parsed_u.netloc}{parsed_u.path}")
    return json.loads(res.get("body") or "{}")


def unwrap_authentication(value: Any) -> Dict[str, Any]:
    cur = value
    for _ in range(5):
        if not isinstance(cur, dict):
            break
        if cur.get("accessToken") and cur.get("info") and cur.get("signature"):
            return cur
        cur = cur.get("data")
    raise RuntimeError("Missing accessToken/info/signature in 789Club session response")


# ===================== AUTH & SESSION =====================

def login_hash(
    username: str,
    password: str,
    device_id: str,
    timestamp: str,
    platform_id: int = 4,
    secret: str = DEFAULT_LOGIN_SECRET,
) -> str:
    raw = f"{username}{password}{platform_id}{device_id}{timestamp}{secret}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest().lower()


def _get_device_id(session_file: str) -> str:
    if EMBEDDED_DEVICE_ID:
        return EMBEDDED_DEVICE_ID
    if session_file and os.path.exists(f"{session_file}.device"):
        try:
            with open(f"{session_file}.device", "r", encoding="utf-8") as fh:
                val = fh.read().strip()
            if val:
                return val
        except Exception:
            pass
    raw = base64.b64encode(secrets.token_bytes(15)).decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]", "", raw)[:20] or secrets.token_hex(10)


def load_account(account_file: str = DEFAULT_ACCOUNT_FILE) -> Tuple[str, str]:
    env_u = os.environ.get("C789_USERNAME", "").strip()
    env_p = os.environ.get("C789_PASSWORD", "").strip()
    if env_u and env_p:
        return env_u, env_p
    if account_file and os.path.exists(account_file):
        try:
            with open(account_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            accounts = data.get("accounts") if isinstance(data, dict) else None
            if isinstance(accounts, list) and accounts:
                first = accounts[0]
                if isinstance(first, dict) and first.get("username") and first.get("password"):
                    return str(first["username"]), str(first["password"])
        except Exception:
            pass
    accounts = EMBEDDED_ACCOUNT_DATA.get("accounts") if isinstance(EMBEDDED_ACCOUNT_DATA, dict) else None
    if isinstance(accounts, list) and accounts:
        first = accounts[0]
        if isinstance(first, dict) and first.get("username") and first.get("password"):
            return str(first["username"]), str(first["password"])
    return "", ""


class Club789Session:
    def __init__(self, auth: Dict[str, Any], file: str = DEFAULT_SESSION_FILE, api_origin: Optional[str] = None) -> None:
        self.auth = unwrap_authentication(auth)
        self.file = file
        self.api_origin = api_origin or c789_api_origin()
        self._lock = threading.Lock()

    @classmethod
    def load(cls, file: str = DEFAULT_SESSION_FILE) -> "Club789Session":
        with open(file, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return cls(data, file=file)

    @property
    def token(self) -> str:
        return str(self.auth.get("accessToken") or "")

    @property
    def ws_token(self) -> str:
        info = self.auth.get("info") if isinstance(self.auth.get("info"), dict) else {}
        return str(self.auth.get("wsToken") or info.get("wsToken") or "")

    @property
    def username(self) -> str:
        info = self.auth.get("info") if isinstance(self.auth.get("info"), dict) else {}
        return str(info.get("username") or "")

    @property
    def expires_at(self) -> int:
        try:
            return int(float(self.auth.get("expireIn") or 0))
        except (TypeError, ValueError):
            return 0

    def save(self) -> None:
        if not self.file:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.file)), exist_ok=True)
        tmp = f"{self.file}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.auth, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.file)

    def refresh(self, force: bool = False) -> Dict[str, Any]:
        with self._lock:
            if not force and self.expires_at > now_ms() + 60000:
                return self.auth
            try:
                res = get_json(f"{self.api_origin}/id?command=loginAccessToken", token=self.token)
                self.auth = unwrap_authentication(res)
                self.save()
                return self.auth
            except Exception:
                pass
            info = self.auth.get("info") if isinstance(self.auth.get("info"), dict) else {}
            rt = self.auth.get("refreshToken") or info.get("refreshToken")
            if rt:
                try:
                    u = f"{self.api_origin}/id?command=refreshToken&refreshToken={urllib.parse.quote(str(rt), safe='')}"
                    r = get_json(u, token=self.token)
                    new_at = (r.get("data") or {}).get("accessToken") if isinstance(r.get("data"), dict) else None
                    if int(r.get("status", -1)) == 0 and new_at:
                        self.auth = unwrap_authentication(
                            get_json(f"{self.api_origin}/id?command=loginAccessToken", token=str(new_at))
                        )
                        self.save()
                        return self.auth
                except Exception:
                    pass
            u, p = load_account()
            if u and p:
                fresh = http_login(u, p, file=self.file)
                self.auth = fresh.auth
                return self.auth
            raise RuntimeError("789Club session expired and no account configured.")

    def login_options(self, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        info = self.auth.get("info")
        info_str = info if isinstance(info, str) else json.dumps(info, separators=(",", ":"), ensure_ascii=False)
        out = {"info": info_str, "signature": self.auth.get("signature", "")}
        if extra:
            out.update(extra)
        return out


def http_login(
    username: str,
    password: str,
    *,
    file: str = DEFAULT_SESSION_FILE,
    brand: Optional[str] = None,
    secret: Optional[str] = None,
    platform_id: Optional[int] = None,
    device_id: Optional[str] = None,
) -> Club789Session:
    if not username or not password:
        raise RuntimeError("Thiếu tài khoản 789Club (account/789club.json hoặc C789_USERNAME/C789_PASSWORD).")
    api_origin = c789_api_origin()
    pid = int(platform_id if platform_id is not None else (os.environ.get("C789_PLATFORM_ID") or 4))
    dev = device_id or os.environ.get("C789_DEVICE_ID") or _get_device_id(file)
    ts = str(now_ms())
    sec = secret or os.environ.get("C789_LOGIN_SECRET") or DEFAULT_LOGIN_SECRET
    body = {
        "command": "loginWebHash",
        "username": username,
        "password": password,
        "platformId": pid,
        "advId": "",
        "deviceId": dev,
        "hash": login_hash(username, password, dev, ts, platform_id=pid, secret=sec),
        "brand": brand or os.environ.get("C789_BRAND") or "789.club",
        "sessionId": "",
        "timestamp": ts,
    }
    resp = get_json(f"{api_origin}/id", method="POST", body=body)
    status = resp.get("status")
    if isinstance(status, (int, float)) and status != 0:
        msg = (resp.get("data") or {}).get("message") if isinstance(resp.get("data"), dict) else resp.get("message")
        raise RuntimeError(msg or f"789Club login rejected (status={status})")
    sess = Club789Session(unwrap_authentication(resp), file=file, api_origin=api_origin)
    sess.save()
    return sess


def load_or_login_session() -> Club789Session:
    if DEFAULT_SESSION_FILE and os.path.exists(DEFAULT_SESSION_FILE):
        try:
            sess = Club789Session.load(DEFAULT_SESSION_FILE)
            if sess.ws_token:
                return sess
        except Exception:
            pass
    if isinstance(EMBEDDED_SESSION_DATA, dict) and EMBEDDED_SESSION_DATA.get("accessToken"):
        try:
            sess = Club789Session(dict(EMBEDDED_SESSION_DATA), file="")
            if sess.ws_token:
                return sess
        except Exception:
            pass
    u, p = load_account()
    return http_login(u, p, file=DEFAULT_SESSION_FILE)


# ===================== STORE =====================

class Club789Store:
    def __init__(self, max_history: int = 100) -> None:
        self.max_history = max_history
        self._lock = threading.RLock()
        self._history: Dict[str, List[Dict[str, Any]]] = {
            k: list(v)[:max_history] for k, v in EMBEDDED_INITIAL_HISTORY.items()
        }
        self._status: Dict[str, Dict[str, Any]] = {}
        if storage is not None:
            for k, v in self._history.items():
                storage.save(k, v)

    def load_key(self, key: str) -> List[Dict[str, Any]]:
        with self._lock:
            if key in self._history:
                return list(self._history[key])
        if storage is not None:
            data = storage.load(key, default=[])
            if isinstance(data, list):
                with self._lock:
                    self._history[key] = data[: self.max_history]
                return list(data[: self.max_history])
        return []

    def push_entry(self, key: str, entry: Dict[str, Any]) -> bool:
        phien = str(entry.get("phien") or "")
        if not phien:
            return False
        with self._lock:
            rows = self._history.get(key)
            if rows is None:
                rows = storage.load(key, default=[]) if storage is not None else []
            if rows and str(rows[0].get("phien") or "") == phien:
                return False
            rows = [r for r in rows if str(r.get("phien") or "") != phien]
            rows.insert(0, entry)
            if len(rows) > self.max_history:
                rows = rows[: self.max_history]
            self._history[key] = rows
        if storage is not None:
            storage.save(key, rows)
        return True

    def set_status(self, key: str, status: str, error: Optional[str] = None) -> None:
        with self._lock:
            self._status[key] = {
                "status": status,
                "error": redact(error) if error else None,
                "updatedAt": iso_now(),
            }

    def all_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._status)


# ===================== WEBSOCKET CLIENTS (CHỈ TX & SICBO) =====================

def _c7_phien_val(raw: Any) -> Any:
    s = str(raw or "").strip().lstrip("#")
    if s.isdigit():
        try:
            return int(s)
        except ValueError:
            pass
    return raw


def _c7_parse_dice_str(raw: Any) -> Optional[Tuple[int, int, int]]:
    if raw is None:
        return None
    s = str(raw).strip()
    parts = [p for p in re.split(r"[,\-\s]+", s) if p]
    if len(parts) == 3 and all(re.fullmatch(r"[1-6]", p) for p in parts):
        return int(parts[0]), int(parts[1]), int(parts[2])
    if re.fullmatch(r"[1-6]{3}", s):
        return int(s[0]), int(s[1]), int(s[2])
    return None


class Club789GameSocket:
    def __init__(self, game: Dict[str, Any], session: Club789Session, store: Club789Store) -> None:
        self.game = game
        self.session = session
        self.store = store
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _push_dice(self, phien: Any, d1: int, d2: int, d3: int) -> None:
        key = self.game["key"]
        tong = d1 + d2 + d3
        is_sicbo = "sicbo" in key
        kq = "Bão" if (is_sicbo and d1 == d2 == d3) else ("Tài" if tong >= 11 else "Xỉu")
        self.store.push_entry(key, {
            "ket_qua": kq,
            "phien": _c7_phien_val(phien),
            "xuc_xac": f"{d1} + {d2} + {d3} = {tong}",
        })

    def _parse_and_store(self, msg: Dict[str, Any]) -> None:
        cmd = msg.get("cmd")
        if cmd in (2100, 2105, 2107, 2110, 2111, 2116, 2106, 1950, 1956, 907):
            htr = msg.get("htr")
            if isinstance(htr, list):
                for item in htr:
                    if isinstance(item, dict) and item.get("sid") is not None and item.get("d1") is not None:
                        self._push_dice(item["sid"], int(item["d1"]), int(item["d2"]), int(item["d3"]))
            sid = msg.get("sid") or msg.get("sessionId")
            if sid is not None and msg.get("d1") is not None and msg.get("d2") is not None and msg.get("d3") is not None:
                self._push_dice(sid, int(msg["d1"]), int(msg["d2"]), int(msg["d3"]))
            elif sid is not None and isinstance(msg.get("resultRaw"), str):
                dice = _c7_parse_dice_str(msg["resultRaw"])
                if dice:
                    self._push_dice(sid, *dice)

    def _run_c5live(self) -> None:
        key = self.game["key"]
        attempt = 0
        while not self._stop.is_set():
            self.store.set_status(key, "connecting")
            ws: Optional[NativeWebSocket] = None
            try:
                headers = {"Origin": c789_origin(), "User-Agent": BROWSER_USER_AGENT}
                ws = NativeWebSocket(self.game["url"], headers=headers, handshake_timeout_s=20.0)
                ws.connect()
                attempt = 0
                self.store.set_status(key, "authenticated")
                today = datetime.datetime.now().strftime("%Y-%m-%d")
                ws.send_now(json.dumps({
                    "code": 216, "type": "day", "date": today,
                    "gameId": self.game["providerGameId"], "tableId": self.game["tableId"],
                }, separators=(",", ":")))
                while not self._stop.is_set() and not ws.closed:
                    for raw_data, _ in ws.poll_messages(wait_s=0.1):
                        try:
                            frame = json.loads(raw_data.decode("utf-8", errors="replace"))
                        except Exception:
                            continue
                        if not isinstance(frame, dict):
                            continue
                        if frame.get("code") == 100 and isinstance(frame.get("history"), list):
                            for row in frame["history"]:
                                if isinstance(row, dict):
                                    dice = _c7_parse_dice_str(row.get("result"))
                                    sid = row.get("roundNumber") or row.get("roundId")
                                    if dice and sid is not None:
                                        self._push_dice(sid, *dice)
                        elif frame.get("code") == 104:
                            dice = _c7_parse_dice_str(frame.get("result"))
                            sid = frame.get("roundNumber") or frame.get("roundId")
                            if dice and sid is not None:
                                self._push_dice(sid, *dice)
            except Exception as exc:
                self.store.set_status(key, "error", str(exc))
            finally:
                if ws is not None:
                    ws.force_close()
            if self._stop.is_set():
                break
            delay = min(30.0, 2.0 ** min(attempt, 5))
            attempt += 1
            self._stop.wait(delay)

    def _run_ws(self) -> None:
        key = self.game["key"]
        attempt = 0
        while not self._stop.is_set():
            self.store.set_status(key, "connecting")
            ws: Optional[NativeWebSocket] = None
            try:
                self.session.refresh()
                base_url = self.game["url"]
                if self.game.get("tokenQuery"):
                    sep = "&" if "?" in base_url else "?"
                    full_url = f"{base_url}{sep}token={urllib.parse.quote(self.session.ws_token, safe='')}"
                else:
                    full_url = base_url
                headers = {
                    "Origin": c789_origin(),
                    "Referer": f"{c789_origin()}/",
                    "User-Agent": BROWSER_USER_AGENT,
                }
                ws = NativeWebSocket(full_url, headers=headers, handshake_timeout_s=20.0)
                ws.connect()
                extra = {} if self.game["gameId"] == 100 else {"pid": 4, "subi": True}
                ws.send_now(json.dumps([1, self.game["zone"], "", "", self.session.login_options(extra)]))
                ping_id = 1
                last_ping = time.monotonic()
                logged_in = False
                while not self._stop.is_set() and not ws.closed:
                    if logged_in and time.monotonic() - last_ping >= 10.0:
                        ping_id += 1
                        ws.send_now(json.dumps([7, self.game.get("pingZone") or self.game["zone"], ping_id, 0]))
                        last_ping = time.monotonic()
                    for raw_data, is_bin in ws.poll_messages(wait_s=0.1):
                        pkt = decode_msgpack(raw_data) if is_bin else json.loads(raw_data.decode("utf-8"))
                        if not isinstance(pkt, list) or not pkt:
                            continue
                        if pkt[0] == 1:
                            if len(pkt) > 1 and pkt[1] is True:
                                logged_in = True
                                attempt = 0
                                self.store.set_status(key, "authenticated")
                                for sub in self.game.get("subscriptions", []):
                                    ws.send_now(json.dumps([6, self.game["zone"], self.game["plugin"], sub]))
                            else:
                                self.session.refresh(force=True)
                                raise RuntimeError(f"789Club login rejected for {key}")
                        elif pkt[0] == 5 and len(pkt) > 1 and isinstance(pkt[1], dict):
                            if pkt[1].get("cmd") != 100:
                                self._parse_and_store(pkt[1])
            except Exception as exc:
                self.store.set_status(key, "error", str(exc))
            finally:
                if ws is not None:
                    ws.force_close()
            if self._stop.is_set():
                break
            delay = min(30.0, 2.0 ** min(attempt, 5))
            attempt += 1
            self._stop.wait(delay)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        target = self._run_c5live if self.game.get("adapter") == "c5live" else self._run_ws
        self._thread = threading.Thread(target=target, name=f"Club789-{self.game['slug']}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


class Club789SicboClient:
    """Socket.IO EIO=3 Sicbo MD5 / Tài Phú client (service 3986) — lấy đúng số phiên `gn` (#3052950)."""

    DEFAULT_API = "https://api.xeuigogo.info"
    DEFAULT_WS = "wss://wsg02.xeuigogo.info/socket.io/"
    SERVICE_ID = "3986"

    def __init__(self, get_access_token, max_history: int = 100) -> None:
        self._get_access_token = get_access_token
        self.max_history = max_history
        self._lock = threading.RLock()
        self._history: List[Dict[str, Any]] = []
        self._seen_sessions = set()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.status = "idle"
        self.last_error: Optional[str] = None
        self.key_ab: Optional[str] = None
        self.q52 = 1
        self.last_ns = ""
        self.joined = False
        self.startup_sent = False
        self.table_id: Optional[str] = None
        self.session_id: Optional[int] = None
        self.provider_token = ""
        self.user_id = ""
        self.ssid = ""

    @staticmethod
    def _parse_dice(raw: Any) -> Optional[Tuple[int, int, int]]:
        if not raw or not isinstance(raw, str):
            return None
        head = raw.split(":", 1)[0].strip()
        parts = [p for p in re.split(r"[,\-\s]+", head) if p]
        if len(parts) == 3 and all(re.fullmatch(r"[1-6]", p) for p in parts):
            return int(parts[0]), int(parts[1]), int(parts[2])
        if re.fullmatch(r"[1-6]{3}", head):
            return int(head[0]), int(head[1]), int(head[2])
        return None

    @staticmethod
    def _state_code(cs: Any) -> Optional[int]:
        try:
            return int(str(cs or "").split(":", 1)[0])
        except (TypeError, ValueError):
            return None

    def _encode_envelope(self, ev: str, payload: Dict[str, Any]) -> bytes:
        import secrets
        env = {"id": secrets.token_hex(16), "da": {"ev": ev, "da": payload, "v": 1}}
        raw = json.dumps(env, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        key_bytes = (self.key_ab or "").encode("utf-8")
        klen = len(key_bytes)
        out = bytearray(len(raw) + 1)
        out[0] = 4
        for i, b in enumerate(raw):
            out[i + 1] = b ^ key_bytes[i % klen]
        return bytes(out)

    def _decode_frame(self, data: bytes, prefer_sub: bool = False) -> Optional[Dict[str, Any]]:
        if len(data) < 2 or data[0] != 4:
            return None
        payload = data[1:]
        sub = bytes((b - 1) & 0xFF for b in payload)
        xor = None
        if self.key_ab:
            kb = self.key_ab.encode("utf-8")
            kl = len(kb)
            xor = bytes(b ^ kb[i % kl] for i, b in enumerate(payload))
        cands = [sub, xor] if prefer_sub else [xor, sub]
        for c in cands:
            if not c:
                continue
            try:
                obj = json.loads(c.decode("utf-8"))
                if isinstance(obj, dict) and isinstance(obj.get("da"), dict) and obj["da"].get("ev"):
                    return obj
            except Exception:
                pass
        return None

    def _push_result(self, phien: Any, d1: int, d2: int, d3: int) -> None:
        s = str(phien or "").strip().lstrip("#")
        if not s.isdigit():
            return
        pval = int(s)
        tong = d1 + d2 + d3
        kq = "Bão" if (d1 == d2 == d3) else ("Tài" if tong >= 11 else "Xỉu")
        item = {"ket_qua": kq, "phien": pval, "xuc_xac": f"{d1} + {d2} + {d3} = {tong}"}
        with self._lock:
            self._seen_sessions.add(pval)
            self._history = [r for r in self._history if r.get("phien") != pval]
            self._history.insert(0, item)
            self._history.sort(key=lambda r: int(r["phien"]), reverse=True)
            if len(self._history) > self.max_history:
                self._history = self._history[: self.max_history]

    def _provider_login(self, access_token: str) -> Tuple[str, str]:
        import secrets
        if not self.ssid:
            self.ssid = secrets.token_hex(16)
        device = json.dumps({
            "os": "Windows", "osVersion": "", "platform": "DESKTOP_BROWSER",
            "browser": "chrome", "browserVersion": "158.0.0.0", "language": "en", "ssid": self.ssid,
        }, separators=(",", ":"))
        origin = c789_origin().rstrip("/")
        body = urllib.parse.urlencode({"token": access_token, "device": device})
        res = http_request(
            f"{self.DEFAULT_API}/v2/auth/token/login",
            method="POST",
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": origin,
                "Referer": f"{origin}/",
                "User-Agent": BROWSER_USER_AGENT,
            },
            body=body,
            timeout_ms=15000,
        )
        parsed = json.loads(res.get("body") or "{}")
        data = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
        uid = data.get("userId")
        tok = data.get("token") or access_token
        if not uid:
            raise RuntimeError(f"Sicbo {self.SERVICE_ID} provider login rejected (HTTP {res.get('status_code')})")
        return str(tok), str(uid)

    def _socket_url(self, token: str) -> str:
        import secrets
        t_raw = re.sub(r"[^a-zA-Z0-9]", "", base64.b64encode(secrets.token_bytes(4)).decode("ascii"))[:7]
        params = {
            "token": token, "sv": "v5", "env": "portal", "games": "all",
            "ssid": self.ssid, "EIO": "3", "transport": "websocket", "t": t_raw or "abc1234",
        }
        return f"{self.DEFAULT_WS}?{urllib.parse.urlencode(params)}"

    def _send_q52(self, ws: NativeWebSocket) -> None:
        ws.send_now(f'451-{self.q52}["q52",{{"p":1,"n":0}}]')
        self.q52 += 1

    def _handle_snapshot(self, ws: NativeWebSocket, ev_name: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        uinfo = payload.get("userInfo") if isinstance(payload.get("userInfo"), dict) else {}
        tid = uinfo.get("tableId")
        if not tid:
            for k in payload.keys():
                if re.fullmatch(r"\d{6,}", str(k)):
                    tid = str(k)
                    break
        if tid:
            self.table_id = str(tid)
        table = payload.get(self.table_id) if self.table_id and isinstance(payload.get(self.table_id), dict) else None
        if table is None and self.user_id and isinstance(payload.get(self.user_id), dict):
            table = payload[self.user_id]
        if table is None:
            for v in payload.values():
                if isinstance(v, dict) and ("gn" in v or "cs" in v or "tbId" in v):
                    table = v
                    break
        if table is None:
            table = payload

        if ev_name == "nlr" and not self.joined and self.table_id and self.key_ab:
            self.joined = True
            self._send_q52(ws)
            ws.send_now(f"40/p-{self.table_id}?token={self.provider_token}&sv=v5,")
            ws.send_now(f"40/p-{self.SERVICE_ID}-notify?token={self.provider_token}&sv=v5,")
            self.status = "live"

        gn = table.get("gn") or table.get("sessionId")
        if gn is not None and str(gn).isdigit():
            self.session_id = int(str(gn))
        st = self._state_code(table.get("cs"))
        if st in (3, 4) and table.get("lhr") and self.session_id:
            dice = self._parse_dice(table.get("lhr"))
            if dice:
                self._push_result(self.session_id, *dice)
        if table.get("dr") and self.session_id:
            dice = self._parse_dice(table.get("dr"))
            if dice:
                self._push_result(self.session_id, *dice)

    def _run(self) -> None:
        import secrets
        attempt = 0
        while not self._stop.is_set():
            self.status = "connecting"
            ws: Optional[NativeWebSocket] = None
            try:
                access_token = self._get_access_token()
                if not access_token:
                    raise RuntimeError("Chưa có accessToken để đăng nhập Sicbo")
                self.provider_token, self.user_id = self._provider_login(access_token)
                self.key_ab = None
                self.q52 = 1
                self.last_ns = ""
                self.joined = False
                self.startup_sent = False
                origin = c789_origin().rstrip("/")
                ws = NativeWebSocket(
                    self._socket_url(self.provider_token),
                    headers={"Origin": origin, "User-Agent": BROWSER_USER_AGENT},
                    handshake_timeout_s=20.0,
                )
                ws.connect()
                attempt = 0
                self.status = "authenticating"
                self.last_error = None
                last_ping = time.monotonic()
                last_join_sent = 0.0
                while not self._stop.is_set() and not ws.closed:
                    now = time.monotonic()
                    if now - last_ping >= 10.0:
                        ws.send_now("2")
                        last_ping = now
                    if (
                        self.startup_sent
                        and not self.joined
                        and self.key_ab
                        and last_join_sent > 0.0
                        and now - last_join_sent >= 5.0
                    ):
                        self._send_q52(ws)
                        ws.send_now(self._encode_envelope("client-join-game-request", {
                            "serviceId": self.SERVICE_ID,
                            "token": self.provider_token,
                            "env": 0,
                            "lang": "vi",
                            "commandId": secrets.token_hex(16),
                        }))
                        last_join_sent = now
                    for raw_data, is_bin in ws.poll_messages(wait_s=0.1):
                        if is_bin:
                            prefer_sub = bool(re.match(rf"^/p-{self.SERVICE_ID}", self.last_ns))
                            decoded = self._decode_frame(raw_data, prefer_sub=prefer_sub)
                            if not decoded:
                                continue
                            inner_da = decoded.get("da") or {}
                            ev = inner_da.get("ev")
                            pl = inner_da.get("da")
                            if ev in ("nlr", "client-join-game-no-lobby-result"):
                                self._handle_snapshot(ws, "nlr", pl)
                            elif ev in ("tsu", "table-state-updated"):
                                self._handle_snapshot(ws, "tsu", pl)
                            elif ev == "pse" and isinstance(pl, dict):
                                gn = pl.get("gn") or pl.get("sessionId")
                                if gn is not None and str(gn).isdigit():
                                    self.session_id = int(str(gn))
                                dice = self._parse_dice(pl.get("dr"))
                                if dice and self.session_id:
                                    self._push_result(self.session_id, *dice)
                        else:
                            text = raw_data.decode("utf-8", errors="replace")
                            if text == "2":
                                ws.send_now("3")
                            elif text.startswith("0"):
                                try:
                                    hs = json.loads(text[1:])
                                    if isinstance(hs.get("sid"), str) and len(hs["sid"]) >= 13:
                                        self.key_ab = hs["sid"][9:13]
                                except Exception:
                                    pass
                            elif text.startswith("45"):
                                m = re.match(r"^45\d+-(?:\d+-)?(/p-[^,]+)", text)
                                self.last_ns = m.group(1) if m else ""
                            elif text.startswith("42["):
                                try:
                                    ev_arr = json.loads(text[2:])
                                except Exception:
                                    continue
                                if isinstance(ev_arr, list) and ev_arr and ev_arr[0] == "socket-info" and len(ev_arr) > 1:
                                    sid_val = (ev_arr[1] or {}).get("sId")
                                    if isinstance(sid_val, str) and len(sid_val) >= 13:
                                        self.key_ab = sid_val[9:13]
                                    if self.key_ab and not self.startup_sent:
                                        self.startup_sent = True
                                        self._send_q52(ws)
                                        time.sleep(0.1)
                                        ws.send_now(self._encode_envelope("client-state-request", {
                                            "serviceId": "wallet-service-id",
                                            "objectId": self.user_id,
                                            "stateType": "wallet-type",
                                            "token": self.provider_token,
                                            "commandId": secrets.token_hex(16),
                                        }))
                                        time.sleep(0.7)
                                        self._send_q52(ws)
                                        ws.send_now(self._encode_envelope("client-join-game-request", {
                                            "serviceId": self.SERVICE_ID,
                                            "token": self.provider_token,
                                            "env": 0,
                                            "lang": "vi",
                                            "commandId": secrets.token_hex(16),
                                        }))
                                        last_join_sent = time.monotonic()
            except Exception as exc:
                self.status = "reconnecting"
                self.last_error = str(exc)
                logger.warning("[789Club Sicbo %s] lỗi kết nối: %s", self.SERVICE_ID, redact(exc))
            finally:
                if ws is not None:
                    ws.force_close()
            if self._stop.is_set():
                break
            delay = min(30.0, 2.0 ** min(attempt, 5))
            attempt += 1
            self._stop.wait(delay)

    def get_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._history[:limit])

    def seed_history(self, items: List[Dict[str, Any]]) -> None:
        with self._lock:
            for item in items:
                p = item.get("phien")
                if isinstance(p, int) or (isinstance(p, str) and p.isdigit()):
                    pval = int(p)
                    if pval not in self._seen_sessions:
                        self._seen_sessions.add(pval)
                        self._history.append({"ket_qua": item["ket_qua"], "phien": pval, "xuc_xac": item["xuc_xac"]})
            self._history.sort(key=lambda r: int(r["phien"]), reverse=True)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="Club789SicboClient", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


# ===================== RUNTIME & BLUEPRINT (CHỈ TX & SICBO) =====================

GAME_ALIASES = {
    "tx": "789club-tx",
    "taixiu": "789club-tx",
    "tai-xiu": "789club-tx",
    "sicbo": "789club-sicbo",
    "sicbo-md5": "789club-sicbo",
}

_STORE = Club789Store()
_WORKERS: List[Any] = []
_SICBO_CLIENT: Optional[Club789SicboClient] = None
_STARTED = False
_INIT_LOCK = threading.Lock()


def _get_789_access_token() -> str:
    sess = load_or_login_session()
    sess.refresh()
    return sess.token


def get_sicbo_client() -> Club789SicboClient:
    global _SICBO_CLIENT
    with _INIT_LOCK:
        if _SICBO_CLIENT is None:
            _SICBO_CLIENT = Club789SicboClient(_get_789_access_token)
        return _SICBO_CLIENT


def start_background() -> None:
    global _STARTED
    with _INIT_LOCK:
        if _STARTED:
            return
        _STARTED = True
    try:
        sess = load_or_login_session()
    except Exception as exc:
        logger.warning("[789Club] Không thể khởi tạo session: %s", redact(exc))
        sess = None
    for g in GAMES_789:
        if g.get("adapter") == "sicbo":
            sc = get_sicbo_client()
            sc.start()
            _WORKERS.append(sc)
        elif sess is not None:
            worker = Club789GameSocket(g, sess, _STORE)
            worker.start()
            _WORKERS.append(worker)
    logger.info("[789Club] Đã khởi động %d bàn game (Tài Xỉu & Sicbo MD5/Tài Phú 3986)", len(_WORKERS))


def _build_blueprint():
    try:
        from flask import Blueprint, Response, request
    except ImportError:
        return None

    club_bp = Blueprint("club789", __name__)

    def _json_utf8(payload: Any, status: int = 200) -> Response:
        return Response(
            json.dumps(payload, ensure_ascii=False),
            status=status,
            mimetype="application/json; charset=utf-8",
        )

    def _lim() -> int:
        val = request.args.get("limit", 20, type=int)
        return max(1, min(val or 20, 200))

    @club_bp.route("/api/789club/games", methods=["GET"])
    def list_games():
        return _json_utf8({
            "games": [{"key": g["key"], "name": g["name"], "ep": f"/api/789club/{g['slug']}"} for g in GAMES_789]
        })

    @club_bp.route("/api/789club/status", methods=["GET"])
    def status():
        sc = get_sicbo_client()
        return _json_utf8({
            "service": "789Club",
            "origin": c789_origin(),
            "apiOrigin": c789_api_origin(),
            "sicboStatus": sc.status,
            "sicboError": sc.last_error,
            "sicboTableId": sc.table_id,
            "sicboSessionId": sc.session_id,
            "workers": _STORE.all_status(),
        })

    @club_bp.route("/api/789club/<slug>", methods=["GET"])
    def by_slug(slug: str):
        key = GAME_ALIASES.get(slug.lower())
        if not key:
            return _json_utf8({"error": "Chỉ hỗ trợ 2 game: tx (Tài Xỉu) và sicbo (Sicbo)"}, 404)
        if key == "789club-sicbo":
            return _json_utf8(get_sicbo_client().get_history(limit=_lim()))
        return _json_utf8(_STORE.load_key(key)[: _lim()])

    return club_bp


bp = _build_blueprint()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    start_background()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        for w in _WORKERS:
            w.stop()
