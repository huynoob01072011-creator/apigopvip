#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sunhot.py - Gộp toàn bộ core/sunhot/ thành 1 file Python duy nhất.

Bao gồm đầy đủ:
  - sunhot-url: Cấu hình domain web/API (SUNHOT_URL, SUNHOT_API_ORIGIN).
  - redact: Che giấu token/password trong log lỗi.
  - http: Gọi HTTP JSON / Form với header Origin/Referer/User-Agent chuẩn.
  - session: Lưu/đọc sessions/sunhot-session.json, tự refresh (loginAccessToken / refreshToken) & relogin.
  - login: Đăng nhập /api/id (loginWebHash, secret kUHH2za4EuRjWGPk, lưu deviceId).
  - game-config: Gọi regdis + acs/get-bid lấy danh sách endpoint WebSocket.
  - ws-client: Kết nối MiniGame/Livestream/XGame/C5 Live bằng NativeWebSocket (stdlib).
  - sicbo-client: Kết nối Sicbo Tài Phú (x88, game 407 / service 3979) qua Socket.IO EIO=3 + binary XOR/byte-1.
  - normalize + Flask Blueprint: Chuẩn hóa dữ liệu lịch sử & cung cấp API cho app.py.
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

from sunwin import NativeWebSocket, decode_msgpack, encode_msgpack, http_request

try:
    import storage
except ImportError:
    storage = None  # type: ignore

logger = logging.getLogger("sunhot")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SUNHOT_URL = "https://web.sunhot1.win"
DEFAULT_API_ORIGIN = "https://api.caithiaxaonam.fun"
API_BASE_PATH = "/api"
DEFAULT_LOGIN_SECRET = "kUHH2za4EuRjWGPk"
# Dữ liệu JSON đã gộp trực tiếp vào code (không cần thư mục account/, sessions/, data/)
EMBEDDED_ACCOUNT_DATA = {"accounts": [{"username": "qqaassdd112", "password": "111222333L"}]}
EMBEDDED_DEVICE_ID = "jiYnFAYdwWrDPf29j"
EMBEDDED_SESSION_DATA = {"signature": "01A840752A01C6010896F13181C1588407C10C3418B8F3F765490639C6DCC5DF8859A3146E9060300BF3E200FDB6E4A35297613F5D976AE8E4FD87327848547E9CDBD3D5540150B6B27476E14BBBFC30D0FA4C5239BD725A770EE942D5A51D364AD38D294E9F35E7F9D145152FF6C65297E4FDEA7950651A5B30CC8E0F24010C", "expireIn": 1798396772438, "wsToken": "5342ed05cee38be40529e8ee143d027f", "accessToken": "5342ed05cee38be40529e8ee143d027f", "message": "Thành công", "refreshToken": "c321e68bc360be96b82ad7ee0eea6205.1bfb338dd31ccac4030d76d62f964587", "info": {"ipAddress": "2401:d800:2719:3233:5160:d0c9:79e7:93fa", "wsToken": "5342ed05cee38be40529e8ee143d027f", "locale": "vi", "userId": "b7f5ce2dd11ea766cde7799786bf2189", "username": "qqaassdd112", "timestamp": 1798353572440, "refreshToken": "c321e68bc360be96b82ad7ee0eea6205.1bfb338dd31ccac4030d76d62f964587"}}
EMBEDDED_INITIAL_HISTORY = {
    "sunhot-tai-xiu": [{"ket_qua": "Tài", "phien": 4252518, "xuc_xac": "3 + 3 + 5 = 11"}],
    "sunhot-sicbo-tai-phu": [],
}

DEFAULT_SESSION_FILE = ""
DEFAULT_ACCOUNT_FILE = ""
DEFAULT_CONFIG_FILE = ""

CONFIG_BUNDLE = "com.gamebai.sunclub"
CONFIG_APP_NAME = "sunprod"
CONFIG_VERSION_ID = 20
CONFIG_PLATFORM_ID = 4
SICBO_SERVICE_ID = "3979"

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/138.0.0.0 Safari/537.36"
)

SICBO_TABLE_FIELDS = ("tId", "v", "gn", "bam", "cs", "lhr", "tbd", "md5", "st", "er", "rh")
SICBO_REVEAL_FIELDS = ("v", "cs", "dr", "gwr", "key", "keyR", "keyS", "gb", "gbr")

_SENSITIVE_RE = re.compile(
    r"(?i)(token|password|signature|authorization|refreshToken|accessToken|wsToken|secret)"
    r"([\"']?\s*[:=]\s*[\"']?)([^\"'\s&,}]+)"
)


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
    s = str(text or "")
    return _SENSITIVE_RE.sub(r"\1\2[REDACTED]", s)


def _normalize_origin(value: str, label: str = "SUNHOT_URL") -> str:
    raw = str(value or "").strip()
    if not raw:
        raise ValueError(f"Invalid {label}: empty")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.IGNORECASE):
        raw = f"https://{raw}"
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid {label}: {raw}")
    return f"{parsed.scheme.lower()}://{parsed.netloc}"


def sunhot_origin() -> str:
    return _normalize_origin(os.environ.get("SUNHOT_URL", DEFAULT_SUNHOT_URL), "SUNHOT_URL")


def sunhot_api_origin() -> str:
    return _normalize_origin(os.environ.get("SUNHOT_API_ORIGIN", DEFAULT_API_ORIGIN), "SUNHOT_API_ORIGIN")


def sunhot_api_base() -> str:
    return f"{sunhot_api_origin()}{API_BASE_PATH}"


def site_headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    origin = sunhot_origin()
    out = {
        "Origin": origin,
        "Referer": f"{origin}/",
        "User-Agent": BROWSER_USER_AGENT,
    }
    if extra:
        out.update(extra)
    return out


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
    hdrs = site_headers({"Accept": "application/json"})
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


def post_form(
    url: str,
    data: Dict[str, Any],
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout_ms: int = 20000,
) -> Dict[str, Any]:
    hdrs = site_headers({
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    if headers:
        hdrs.update(headers)
    body = urllib.parse.urlencode(data)
    res = http_request(url, method="POST", headers=hdrs, body=body, timeout_ms=timeout_ms)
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
    raise RuntimeError("Missing accessToken/info/signature in SunHot session response")


def unwrap_config(value: Any) -> Optional[Dict[str, Any]]:
    cur = value
    for _ in range(4):
        if not isinstance(cur, dict):
            break
        if isinstance(cur.get("config"), dict):
            return cur["config"]
        cur = cur.get("data")
    return None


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
    env_u = os.environ.get("SUNHOT_USERNAME", "").strip()
    env_p = os.environ.get("SUNHOT_PASSWORD", "").strip()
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


class SunHotSession:
    def __init__(self, auth: Dict[str, Any], file: str = DEFAULT_SESSION_FILE, api_base: Optional[str] = None) -> None:
        self.auth = unwrap_authentication(auth)
        self.file = file
        self.api_base = api_base or sunhot_api_base()
        self._lock = threading.Lock()

    @classmethod
    def load(cls, file: str = DEFAULT_SESSION_FILE) -> "SunHotSession":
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
                res = get_json(f"{self.api_base}/id?command=loginAccessToken", token=self.token)
                self.auth = unwrap_authentication(res)
                self.save()
                return self.auth
            except Exception:
                pass
            info = self.auth.get("info") if isinstance(self.auth.get("info"), dict) else {}
            rt = self.auth.get("refreshToken") or info.get("refreshToken")
            if rt:
                try:
                    u = f"{self.api_base}/id?command=refreshToken&refreshToken={urllib.parse.quote(str(rt), safe='')}"
                    r = get_json(u, token=self.token)
                    new_at = (r.get("data") or {}).get("accessToken") if isinstance(r.get("data"), dict) else None
                    if int(r.get("status", -1)) == 0 and new_at:
                        self.auth = unwrap_authentication(
                            get_json(f"{self.api_base}/id?command=loginAccessToken", token=str(new_at))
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
            raise RuntimeError("SunHot session expired and no account configured.")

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
) -> SunHotSession:
    if not username or not password:
        raise RuntimeError("Thiếu tài khoản SunHot (account/sunhot.json hoặc SUNHOT_USERNAME/SUNHOT_PASSWORD).")
    api_base = sunhot_api_base()
    pid = int(platform_id if platform_id is not None else (os.environ.get("SUNHOT_PLATFORM_ID") or 4))
    dev = device_id or os.environ.get("SUNHOT_DEVICE_ID") or _get_device_id(file)
    ts = str(now_ms())
    sec = secret or os.environ.get("SUNHOT_LOGIN_SECRET") or DEFAULT_LOGIN_SECRET
    body = {
        "command": "loginWebHash",
        "username": username,
        "password": password,
        "platformId": pid,
        "advId": "",
        "deviceId": dev,
        "hash": login_hash(username, password, dev, ts, platform_id=pid, secret=sec),
        "brand": brand or os.environ.get("SUNHOT_BRAND") or "sun.win",
        "sessionId": "",
        "timestamp": ts,
    }
    resp = get_json(f"{api_base}/id", method="POST", body=body)
    status = resp.get("status")
    if isinstance(status, (int, float)) and status != 0:
        msg = (resp.get("data") or {}).get("message") if isinstance(resp.get("data"), dict) else resp.get("message")
        raise RuntimeError(msg or f"SunHot login rejected (status={status})")
    sess = SunHotSession(unwrap_authentication(resp), file=file, api_base=api_base)
    sess.save()
    return sess


def load_or_login_session() -> SunHotSession:
    if DEFAULT_SESSION_FILE and os.path.exists(DEFAULT_SESSION_FILE):
        try:
            sess = SunHotSession.load(DEFAULT_SESSION_FILE)
            if sess.ws_token:
                return sess
        except Exception:
            pass
    if isinstance(EMBEDDED_SESSION_DATA, dict) and EMBEDDED_SESSION_DATA.get("accessToken"):
        try:
            sess = SunHotSession(dict(EMBEDDED_SESSION_DATA), file="")
            if sess.ws_token:
                return sess
        except Exception:
            pass
    u, p = load_account()
    return http_login(u, p, file=DEFAULT_SESSION_FILE)


# ===================== GAME CONFIG =====================

def fallback_game_config() -> Dict[str, Any]:
    ws = re.sub(r"^http", "ws", sunhot_api_origin(), flags=re.IGNORECASE)
    return {
        "api_domain": f"{sunhot_api_base()}/",
        "miniGameServer": {"websocketEndpoint": f"{ws}/ws/mini", "binaryWebsocketEndpoint": f"{ws}/ws/mini"},
        "cardGameLobby": {"jsonWebsocketEndpoint": f"{ws}/ws/card", "binaryWebsocketEndpoint": f"{ws}/ws/card"},
        "cardGameServer2": {"websocketEndpoint": f"{ws}/ws/table", "binaryWebsocketEndpoint": f"{ws}/ws/table"},
        "shakedisk_ws_url": f"{ws}/ws/xocdiatulinh",
        "dragon_ball_ws_url": f"{ws}/ws/sundragon",
        "livestreamConfigs": {
            "tx_livestream_ws_url": f"{ws}/ws/taixiulive",
            "xd_livestream_ws_url": f"{ws}/ws/xocdialive",
            "tx88_livestream_ws_url": "wss://livecasino.azhkthg1.com/websocket",
        },
        "c5_config": {
            "c5_rongholive_ws_url": "wss://dragon-api.streamingtp.com/ws",
            "c5_xocdialive_ws_url": "wss://xocdia-api.streamingtp.com/ws",
            "c5_sicbo_live_ws_url": "wss://sicbo-api.streamingtp.com/ws",
            "c5_baucualive_ws_url": "wss://baucua-api.streamingtp.com/ws",
            "c5_bacclive_ws_url": "wss://baccarat-api.streamingtp.com/ws",
            "c5_taixiujackpot_ws_url": "wss://sicbo-api.streamingtp.com/ws",
            "c5_bacclivelongbao_ws_url": "wss://baccarat-api.streamingtp.com/ws",
            "c5_xocdiajackpot_ws_url": "wss://xocdia-api.streamingtp.com/ws",
            "c5_roulletlive_ws_url": "wss://roulette-bw-api.streamingtp.com/ws",
        },
    }


def fetch_game_config(api_base: Optional[str] = None) -> Dict[str, Any]:
    base = api_base or sunhot_api_base()
    reg_url = (
        f"{base}/distributor?command=regdis"
        f"&bundle={urllib.parse.quote(CONFIG_BUNDLE, safe='')}"
        f"&appName={urllib.parse.quote(CONFIG_APP_NAME, safe='')}"
    )
    reg = get_json(reg_url)
    data = reg.get("data") if isinstance(reg.get("data"), dict) else {}
    dist_id = data.get("distId")
    app_id = data.get("applicationId")
    if not dist_id or not app_id:
        raise RuntimeError("regdis missing distId/applicationId")
    acs_url = (
        f"{base}/acs?command=get-bid"
        f"&distId={urllib.parse.quote(str(dist_id), safe='')}"
        f"&versionId={CONFIG_VERSION_ID}&platformId={CONFIG_PLATFORM_ID}"
        f"&appId={urllib.parse.quote(str(app_id), safe='')}"
    )
    acs = get_json(acs_url, timeout_ms=30000)
    cfg = unwrap_config(acs)
    if not cfg:
        raise RuntimeError("acs response missing config")
    return cfg


def resolve_endpoints(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    fb = fallback_game_config()
    cfg = config or fb
    ws = re.sub(r"^http", "ws", sunhot_api_origin(), flags=re.IGNORECASE)
    c5 = {**fb.get("c5_config", {}), **(cfg.get("c5_config") or {})}
    return {
        "mini": (cfg.get("miniGameServer") or {}).get("websocketEndpoint") or fb["miniGameServer"]["websocketEndpoint"],
        "card": (cfg.get("cardGameLobby") or {}).get("jsonWebsocketEndpoint") or fb["cardGameLobby"]["jsonWebsocketEndpoint"],
        "xdtl": cfg.get("shakedisk_ws_url") or fb["shakedisk_ws_url"],
        "taixiulive": (cfg.get("livestreamConfigs") or {}).get("tx_livestream_ws_url") or fb["livestreamConfigs"]["tx_livestream_ws_url"],
        "xocdialive": (cfg.get("livestreamConfigs") or {}).get("xd_livestream_ws_url") or fb["livestreamConfigs"]["xd_livestream_ws_url"],
        "sunlan": f"{ws}/ws/sunlan",
        "sunphung": f"{ws}/ws/sunphung",
        "sundragon": cfg.get("dragon_ball_ws_url") or fb["dragon_ball_ws_url"],
        "rongho": f"{ws}/ws/rongho",
        "c5": c5,
    }


# ===================== STORE =====================

class SunHotStore:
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

    def _file_key(self, key: str) -> str:
        return key if key.startswith("sunhot-") else f"sunhot-{key}"

    def load_key(self, key: str) -> List[Dict[str, Any]]:
        fkey = self._file_key(key)
        with self._lock:
            if fkey in self._history:
                return list(self._history[fkey])
        if storage is not None:
            data = storage.load(fkey, default=[])
            if isinstance(data, list):
                with self._lock:
                    self._history[fkey] = data[: self.max_history]
                return list(data[: self.max_history])
        return []

    def push_entry(self, key: str, entry: Dict[str, Any]) -> bool:
        fkey = self._file_key(key)
        phien = str(entry.get("phien") or entry.get("session") or "")
        if not phien:
            return False
        with self._lock:
            rows = self._history.get(fkey)
            if rows is None:
                rows = storage.load(fkey, default=[]) if storage is not None else []
            if rows and str(rows[0].get("phien") or rows[0].get("session") or "") == phien:
                return False
            rows = [r for r in rows if str(r.get("phien") or r.get("session") or "") != phien]
            rows.insert(0, entry)
            def _sort_key(r: Dict[str, Any]) -> Tuple[int, str]:
                p = str(r.get("phien") or r.get("session") or "").strip().lstrip("#")
                return (int(p), "") if p.isdigit() else (-1, p)
            rows.sort(key=_sort_key, reverse=True)
            if len(rows) > self.max_history:
                rows = rows[: self.max_history]
            self._history[fkey] = rows
        if storage is not None:
            storage.save(fkey, rows)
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


# ===================== SICBO TÀI PHÚ (x88, service 3979) =====================

def sicbo_key_from_socket_info(s_id: Any) -> Optional[str]:
    if not isinstance(s_id, str) or len(s_id) < 13:
        return None
    return s_id[9:13]


def sicbo_encode_frame(envelope: Dict[str, Any], key_ab: str) -> bytes:
    raw = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    key_bytes = key_ab.encode("utf-8")
    klen = len(key_bytes)
    out = bytearray(len(raw) + 1)
    out[0] = 4
    for i, b in enumerate(raw):
        out[i + 1] = b ^ key_bytes[i % klen]
    return bytes(out)


def sicbo_decode_frame(data: bytes, key_ab: str) -> Optional[Dict[str, Any]]:
    if not key_ab or not data or len(data) < 3 or data[0] != 4:
        return None
    payload = data[1:]
    key_bytes = key_ab.encode("utf-8")
    klen = len(key_bytes)
    cand_xor = bytes(b ^ key_bytes[i % klen] for i, b in enumerate(payload))
    cand_sub = bytes((b - 1) & 0xFF for b in payload)
    for cand in (cand_xor, cand_sub):
        try:
            obj = json.loads(cand.decode("utf-8"))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _pick_scalars(source: Dict[str, Any], fields: Tuple[str, ...]) -> Dict[str, Any]:
    return {k: source[k] for k in fields if k in source and source[k] is not None and not isinstance(source[k], (dict, list))}


def _parse_dice_str(raw: Any) -> Optional[Tuple[int, int, int]]:
    if raw is None:
        return None
    s = str(raw).strip()
    parts = [p for p in re.split(r"[,\-\s]+", s) if p]
    if len(parts) == 3 and all(re.fullmatch(r"[1-6]", p) for p in parts):
        return int(parts[0]), int(parts[1]), int(parts[2])
    if re.fullmatch(r"[1-6]{3}", s):
        return int(s[0]), int(s[1]), int(s[2])
    return None


def _dice_outcome(d1: int, d2: int, d3: int) -> str:
    if d1 == d2 == d3:
        return "Bão"
    return "Tài" if (d1 + d2 + d3) >= 11 else "Xỉu"


class SicboTaiPhuClient:
    """Client Socket.IO EIO=3 cho bàn Sicbo Tài Phú (x88, service 3979)."""

    GAME_KEY = "sunhot-sicbo-tai-phu"

    def __init__(self, session: SunHotSession, store: SunHotStore) -> None:
        self.session = session
        self.store = store
        self.origin = sunhot_origin()
        self.api_origin = sunhot_api_origin()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.key_ab: Optional[str] = None
        self.q52 = 1
        self.started = False
        self.table_id: Optional[str] = None
        self.joined_table: Optional[str] = None
        self.last_gn: Optional[str] = None
        self.provider_token = ""
        self.user_id = ""
        self.last_reveal_sig = ""

    def provider_login(self, ssid: str) -> Tuple[str, str]:
        device = json.dumps({
            "os": "Windows", "osVersion": "", "platform": "DESKTOP_BROWSER",
            "browser": "chrome", "browserVersion": "138.0.0.0", "language": "en", "ssid": ssid,
        }, separators=(",", ":"))
        res = post_form(
            f"{self.api_origin}/api/auth/token/login",
            {"token": self.session.token, "device": device},
            timeout_ms=15000,
        )
        data = res.get("data") if isinstance(res.get("data"), dict) else {}
        tok = data.get("token")
        uid = data.get("userId")
        if not tok or not uid:
            raise RuntimeError("Sicbo Tài Phú provider auth failed")
        return str(tok), str(uid)

    def socket_url(self, token: str, ssid: str) -> str:
        ws_base = re.sub(r"^http", "ws", self.api_origin, flags=re.IGNORECASE)
        t_raw = re.sub(r"[^a-zA-Z0-9]", "", base64.b64encode(secrets.token_bytes(8)).decode("ascii"))[:7]
        params = {
            "token": token, "sv": "v5", "env": "portal", "games": "all",
            "ssid": ssid, "EIO": "3", "transport": "websocket", "t": t_raw or secrets.token_hex(4),
        }
        return f"{ws_base}/socket.io/?{urllib.parse.urlencode(params)}"

    def _send_q52(self, ws: NativeWebSocket) -> None:
        ws.send_now(f'451-{self.q52}["q52",{{"p":1,"n":0}}]')
        self.q52 += 1

    def _send_envelope(self, ws: NativeWebSocket, ev: str, payload: Dict[str, Any]) -> None:
        if not self.key_ab:
            return
        env = {"id": secrets.token_hex(16), "da": {"ev": ev, "da": payload, "v": 1}}
        ws.send_now(sicbo_encode_frame(env, self.key_ab))

    def _push_sicbo_dice(self, raw_dice: Any, phien: Any = None) -> None:
        head = str(raw_dice or "").split(":", 1)[0].strip()
        dice = _parse_dice_str(head)
        target_gn = phien if phien is not None else self.last_gn
        if not dice or not target_gn:
            return
        p_str = str(target_gn).strip().lstrip("#")
        if not p_str.isdigit():
            return
        d1, d2, d3 = dice
        tong = d1 + d2 + d3
        entry = {
            "ket_qua": _dice_outcome(d1, d2, d3),
            "phien": int(p_str),
            "xuc_xac": f"{d1} + {d2} + {d3} = {tong}",
        }
        if self.store.push_entry(self.GAME_KEY, entry):
            logger.info("[SunHot Sicbo Tài Phú] #%s: %s (%d-%d-%d) = %d", entry["phien"], entry["ket_qua"], d1, d2, d3, tong)

    @staticmethod
    def _state_code(cs: Any) -> Optional[int]:
        try:
            return int(str(cs or "").split(":", 1)[0])
        except (TypeError, ValueError):
            return None

    def _handle_game_event(self, ws: NativeWebSocket, msg: Dict[str, Any]) -> None:
        ev = msg.get("ev")
        inner = msg.get("da")
        if ev == "nlr" and isinstance(inner, dict):
            for k, v in inner.items():
                if re.fullmatch(r"\d{6,}", str(k)) and isinstance(v, dict):
                    fields = _pick_scalars(v, SICBO_TABLE_FIELDS)
                    self.table_id = str(fields.get("tId") or k)
                    if fields.get("gn"):
                        self.last_gn = str(fields["gn"])
                    if self._state_code(fields.get("cs")) in (3, 4) and fields.get("lhr"):
                        self._push_sicbo_dice(fields.get("lhr"), fields.get("gn") or self.last_gn)
                    if self.joined_table != self.table_id:
                        self._send_q52(ws)
                        self._send_envelope(ws, "get-chat-history", {
                            "chatServiceId": SICBO_SERVICE_ID,
                            "commandId": secrets.token_hex(16),
                            "groupId": self.table_id,
                            "numberRecord": 40,
                            "serviceId": "chat-service",
                            "token": self.provider_token,
                        })
                        ws.send_now(f"40/p-{self.table_id}?token={self.provider_token}&sv=v5,")
                        self.joined_table = self.table_id
                        self.store.set_status(self.GAME_KEY, "joined")
                    break
            return

        if ev == "tsu" and isinstance(inner, dict):
            fields = _pick_scalars(inner, SICBO_TABLE_FIELDS)
            if fields.get("tId"):
                self.table_id = str(fields["tId"])
            if fields.get("gn"):
                self.last_gn = str(fields["gn"])
            if self._state_code(fields.get("cs")) in (3, 4) and fields.get("lhr"):
                self._push_sicbo_dice(fields.get("lhr"), fields.get("gn") or self.last_gn)
            if inner.get("dr"):
                self._push_sicbo_dice(inner.get("dr"), fields.get("gn") or self.last_gn)
            return

        if ev == "pse" and isinstance(inner, dict):
            fields = _pick_scalars(inner, SICBO_REVEAL_FIELDS)
            dr = fields.get("dr")
            if not dr:
                return
            gn = inner.get("gn") or inner.get("sessionId")
            if gn is not None and str(gn).isdigit():
                self.last_gn = str(gn)
            sig = json.dumps({**fields, "gn": self.last_gn}, sort_keys=True)
            if sig == self.last_reveal_sig:
                return
            self.last_reveal_sig = sig
            self._push_sicbo_dice(dr, self.last_gn)

    def _run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            self.store.set_status(self.GAME_KEY, "connecting")
            ws: Optional[NativeWebSocket] = None
            try:
                self.session.refresh()
                ssid = secrets.token_hex(16)
                self.provider_token, self.user_id = self.provider_login(ssid)
                self.key_ab = None
                self.q52 = 1
                self.started = False
                self.joined_table = None
                url = self.socket_url(self.provider_token, ssid)
                ws = NativeWebSocket(url, headers=site_headers(), handshake_timeout_s=20.0)
                ws.connect()
                attempt = 0
                self.store.set_status(self.GAME_KEY, "authenticated")
                last_ping = time.monotonic()
                last_join_sent = 0.0
                while not self._stop.is_set() and not ws.closed:
                    now = time.monotonic()
                    if now - last_ping >= 10.0:
                        ws.send_now("2")
                        last_ping = now
                    if (
                        self.started
                        and not self.joined_table
                        and self.key_ab
                        and last_join_sent > 0.0
                        and now - last_join_sent >= 5.0
                    ):
                        self._send_q52(ws)
                        self._send_envelope(ws, "client-join-game-request", {
                            "serviceId": SICBO_SERVICE_ID,
                            "token": self.provider_token,
                            "env": 0,
                            "lang": "vi",
                            "commandId": secrets.token_hex(16),
                        })
                        last_join_sent = now
                    for raw_data, is_bin in ws.poll_messages(wait_s=0.1):
                        if is_bin:
                            if self.key_ab:
                                env = sicbo_decode_frame(raw_data, self.key_ab)
                                if env:
                                    msg = env.get("da") if isinstance(env.get("da"), dict) and env["da"].get("ev") else env
                                    if isinstance(msg, dict) and msg.get("ev"):
                                        self._handle_game_event(ws, msg)
                        else:
                            text = raw_data.decode("utf-8", errors="replace")
                            if text == "2":
                                ws.send_now("3")
                            elif text.startswith("42"):
                                try:
                                    frame = json.loads(text[2:])
                                except Exception:
                                    continue
                                if isinstance(frame, list) and frame:
                                    if frame[0] == "socket-info" and len(frame) > 1 and isinstance(frame[1], dict):
                                        k = sicbo_key_from_socket_info(frame[1].get("sId"))
                                        if k:
                                            self.key_ab = k
                                        ver = str(frame[1].get("client") or frame[1].get("server") or "")
                                        if self.key_ab and not self.started:
                                            self.started = True
                                            self._send_q52(ws)
                                            self._send_envelope(ws, "client-state-request", {
                                                "serviceId": "wallet-service-id",
                                                "objectId": self.user_id,
                                                "stateType": "wallet-type",
                                                "token": self.provider_token,
                                                "commandId": str(now_ms()),
                                            })
                                            time.sleep(0.5)
                                            self._send_q52(ws)
                                            self._send_envelope(ws, "client-join-game-request", {
                                                "serviceId": SICBO_SERVICE_ID,
                                                "token": self.provider_token,
                                                "env": 0,
                                                "lang": "vi",
                                                "commandId": secrets.token_hex(16),
                                            })
                                            last_join_sent = time.monotonic()
                                        elif self.key_ab and ver == "v4":
                                            self._send_q52(ws)
                                            self._send_envelope(ws, "client-state-request", {
                                                "serviceId": "wallet-service-id",
                                                "objectId": self.user_id,
                                                "stateType": "wallet-type",
                                                "token": self.provider_token,
                                                "commandId": str(now_ms()),
                                            })
                                    elif frame[0] == "p" and len(frame) > 1 and isinstance(frame[1], dict):
                                        env = frame[1]
                                        msg = env.get("da") if isinstance(env.get("da"), dict) and env["da"].get("ev") else env
                                        if isinstance(msg, dict) and msg.get("ev"):
                                            self._handle_game_event(ws, msg)
            except Exception as exc:
                self.store.set_status(self.GAME_KEY, "error", str(exc))
                logger.warning("[SunHot Sicbo Tài Phú] lỗi kết nối: %s", redact(exc))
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
        self._thread = threading.Thread(target=self._run, name="SunHotSicboTaiPhu", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


# ===================== SUNHOT TAI XIU (MINI) SOCKET =====================

class SunHotMiniClient:
    """WebSocket client cho bàn Tài Xỉu SunHot (/ws/mini, taixiuPlugin cmd 1005)."""

    GAME_KEY = "sunhot-tai-xiu"

    def __init__(self, session: SunHotSession, store: SunHotStore, endpoints: Dict[str, Any]) -> None:
        self.session = session
        self.store = store
        self.endpoints = endpoints
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            self.store.set_status(self.GAME_KEY, "connecting")
            ws: Optional[NativeWebSocket] = None
            try:
                self.session.refresh()
                base_ws = self.endpoints.get("mini") or ""
                sep = "&" if "?" in base_ws else "?"
                url = f"{base_ws}{sep}token={urllib.parse.quote(self.session.ws_token, safe='')}"
                ws = NativeWebSocket(url, headers=site_headers(), handshake_timeout_s=20.0)
                ws.connect()
                ws.send_now(json.dumps([1, "MiniGame", "", "", self.session.login_options()]))
                ping_id = 1
                last_ping = time.monotonic()
                logged_in = False
                while not self._stop.is_set() and not ws.closed:
                    if logged_in and time.monotonic() - last_ping >= 5.0:
                        ping_id += 1
                        ws.send_now(json.dumps([7, "Simms", ping_id, 0]))
                        last_ping = time.monotonic()
                    for raw_data, is_bin in ws.poll_messages(wait_s=0.1):
                        pkt = decode_msgpack(raw_data) if is_bin else json.loads(raw_data.decode("utf-8"))
                        if not isinstance(pkt, list) or not pkt:
                            continue
                        if pkt[0] == 1:
                            if len(pkt) > 1 and pkt[1] is True:
                                logged_in = True
                                attempt = 0
                                self.store.set_status(self.GAME_KEY, "authenticated")
                                ws.send_now(json.dumps([6, "MiniGame", "taixiuPlugin", {"cmd": 1005}]))
                            else:
                                self.session.refresh(force=True)
                                raise RuntimeError("SunHot MiniGame login rejected")
                        elif pkt[0] == 5 and len(pkt) > 1 and isinstance(pkt[1], dict):
                            msg = pkt[1]
                            cmd = msg.get("cmd")
                            if cmd == 1005 and isinstance(msg.get("htr"), list):
                                for item in msg["htr"]:
                                    if isinstance(item, dict) and item.get("sid") is not None and item.get("d1") is not None:
                                        d1, d2, d3 = int(item["d1"]), int(item["d2"]), int(item["d3"])
                                        tong = d1 + d2 + d3
                                        p_str = str(item["sid"]).strip().lstrip("#")
                                        self.store.push_entry(self.GAME_KEY, {
                                            "ket_qua": "Tài" if tong >= 11 else "Xỉu",
                                            "phien": int(p_str) if p_str.isdigit() else p_str,
                                            "xuc_xac": f"{d1} + {d2} + {d3} = {tong}",
                                        })
                            elif cmd in (1003, 1004, 1005, 1007) and msg.get("sid") is not None and msg.get("d1") is not None:
                                d1, d2, d3 = int(msg["d1"]), int(msg["d2"]), int(msg["d3"])
                                tong = d1 + d2 + d3
                                p_str = str(msg["sid"]).strip().lstrip("#")
                                self.store.push_entry(self.GAME_KEY, {
                                    "ket_qua": "Tài" if tong >= 11 else "Xỉu",
                                    "phien": int(p_str) if p_str.isdigit() else p_str,
                                    "xuc_xac": f"{d1} + {d2} + {d3} = {tong}",
                                })
            except Exception as exc:
                self.store.set_status(self.GAME_KEY, "error", str(exc))
                logger.warning("[SunHot TX] lỗi kết nối: %s", redact(exc))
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
        self._thread = threading.Thread(target=self._run, name="SunHotMiniTX", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


# ===================== RUNTIME & BLUEPRINT (CHỈ TX & SICBO) =====================

GAME_ALIASES = {
    "tx": "sunhot-tai-xiu",
    "taixiu": "sunhot-tai-xiu",
    "tai-xiu": "sunhot-tai-xiu",
    "sicbo": "sunhot-sicbo-tai-phu",
    "sicbo-tai-phu": "sunhot-sicbo-tai-phu",
    "sicbotaiphu": "sunhot-sicbo-tai-phu",
}

_STORE = SunHotStore()
_WORKERS: List[Any] = []
_STARTED = False
_INIT_LOCK = threading.Lock()


def start_background() -> None:
    global _STARTED
    with _INIT_LOCK:
        if _STARTED:
            return
        _STARTED = True
    try:
        sess = load_or_login_session()
    except Exception as exc:
        logger.warning("[SunHot] Không thể khởi tạo session: %s", redact(exc))
        _STORE.set_status("sunhot", "error", str(exc))
        return
    try:
        cfg = fetch_game_config()
    except Exception:
        cfg = fallback_game_config()
    endpoints = resolve_endpoints(cfg)

    mini = SunHotMiniClient(sess, _STORE, endpoints)
    sicbo = SicboTaiPhuClient(sess, _STORE)
    mini.start()
    sicbo.start()
    _WORKERS.extend([mini, sicbo])
    logger.info("[SunHot] Đã khởi động Tài Xỉu & Sicbo Tài Phú (x88, service 3979)")


def _build_blueprint():
    try:
        from flask import Blueprint, Response, request
    except ImportError:
        return None

    sunhot_bp = Blueprint("sunhot", __name__)

    def _json_utf8(payload: Any, status: int = 200) -> Response:
        return Response(
            json.dumps(payload, ensure_ascii=False),
            status=status,
            mimetype="application/json; charset=utf-8",
        )

    def _lim() -> int:
        val = request.args.get("limit", 20, type=int)
        return max(1, min(val or 20, 200))

    @sunhot_bp.route("/api/sunhot/games", methods=["GET"])
    def list_games():
        return _json_utf8({
            "games": [
                {"key": "sunhot-tai-xiu", "name": "SunHot Tài Xỉu", "ep": "/api/sunhot/tx"},
                {"key": "sunhot-sicbo-tai-phu", "name": "Sicbo Tài Phú (x88)", "serviceId": SICBO_SERVICE_ID, "ep": "/api/sunhot/sicbo"},
            ]
        })

    @sunhot_bp.route("/api/sunhot/status", methods=["GET"])
    def status():
        return _json_utf8({"service": "SunHot", "origin": sunhot_origin(), "apiOrigin": sunhot_api_origin(), "workers": _STORE.all_status()})

    @sunhot_bp.route("/api/x88/sicbo-tai-phu", methods=["GET"])
    @sunhot_bp.route("/api/x88/sicbo", methods=["GET"])
    @sunhot_bp.route("/api/sunhot/sicbo-tai-phu", methods=["GET"])
    @sunhot_bp.route("/api/sunhot/sicbo", methods=["GET"])
    def sicbo_tai_phu():
        return _json_utf8(_STORE.load_key("sunhot-sicbo-tai-phu")[: _lim()])

    @sunhot_bp.route("/api/sunhot/tx", methods=["GET"])
    @sunhot_bp.route("/api/sunhot/taixiu", methods=["GET"])
    def taixiu():
        return _json_utf8(_STORE.load_key("sunhot-tai-xiu")[: _lim()])

    @sunhot_bp.route("/api/sunhot/<slug>", methods=["GET"])
    def by_slug(slug: str):
        key = GAME_ALIASES.get(slug.lower())
        if not key:
            return _json_utf8({"error": "Chỉ hỗ trợ 2 game: tx (Tài Xỉu) và sicbo (Sicbo Tài Phú x88)"}, 404)
        return _json_utf8(_STORE.load_key(key)[: _lim()])

    return sunhot_bp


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
