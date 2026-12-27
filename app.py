"""
app.py — Chạy toàn bộ API + Giao diện HTML (index.html) trong cùng 1 thư mục.
Chạy: python3 app.py
Mở trình duyệt: http://127.0.0.1:5000

- Sunwin: sunwin.py (tự lấy web_domains["sun.win"] từ swebv363.json, bỏ link worker cũ dùng file proxy-sunwin.js, gồm Tài Xỉu + Sicbo Tài Phú x88).
- 789Club & SunHot: gộp đầy đủ trong 789club.py (từ apitestgop.zip, gồm 21 bàn 789Club + 20 bàn SunHot).
- Đã bỏ MBBank & Luck8.
"""
import os
import importlib
import logging
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

import storage
import algo
import sunwin
import lc79
import betvip
import xocdia88
import son789
import max789
import rikvip
import sao789
import hitclub
import b52
import sumclub

c789_sunhot = importlib.import_module("789club")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__, static_folder=BASE_DIR)
CORS(app)

# ---------------------------------------------------------------------------
# Khởi tạo Sunwin Tài Xỉu + Sicbo Tài Phú (x88)
# ---------------------------------------------------------------------------
_sunwin_cfg = sunwin.SunWinConfig(
    session_file=os.path.join(DATA_DIR, "sunwin_session.json"),
    history_file=os.path.join(DATA_DIR, "sunwin_history.json"),
)
sunwin_client = sunwin.SunWinClient(_sunwin_cfg)
sunwin_sicbo_client = sunwin.SunWinSicboClient(
    sunwin_client,
    session_file=os.path.join(DATA_DIR, "sunwin_session.json"),
    history_file=os.path.join(DATA_DIR, "sunwin_sicbo_history.json"),
)


def _sunwin_to_standard_raw(limit=None):
    """Đổi dữ liệu từ sunwin.py sang cùng schema nội bộ (xuc_xac list) để algo.py xử lý y hệt game khác."""
    rows = sunwin_client.get_history(limit=limit)
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        phien = r.get("phien")
        try:
            phien = int(phien)
        except Exception:
            pass
        d1 = r.get("xuc_xac_1")
        d2 = r.get("xuc_xac_2")
        d3 = r.get("xuc_xac_3")
        tong = r.get("tong")
        if tong is None and all(v is not None for v in (d1, d2, d3)):
            tong = int(d1) + int(d2) + int(d3)
        out.append({
            "phien": phien,
            "xuc_xac": [d1, d2, d3],
            "tong": tong,
            "ket_qua": r.get("ket_qua"),
            "last_update": r.get("thoi_gian"),
        })
    return out


# ---------------------------------------------------------------------------
# Các game Python khác (giữ nguyên bản gốc + 789club.py gộp SunHot)
# ---------------------------------------------------------------------------
GAME_MODULES = {
    "789club": c789_sunhot,
    "lc79": lc79,
    "betvip": betvip,
    "xocdia88": xocdia88,
    "son789": son789,
    "max789": max789,
    "rikvip": rikvip,
    "sao789": sao789,
    "hitclub": hitclub,
    "b52": b52,
    "sumclub": sumclub,
}

KEY_ALIAS = {
    "sunwin-taixiu": "sunwin-tx",
    "sunwin-tx": "sunwin-tx",
    "sun-taixiu": "sunwin-tx",
    "sun-tx": "sunwin-tx",
    "sunwin-sicbo": "sunwin-sicbo",
    "sunwin-sicbotaiphu": "sunwin-sicbo",
    "sunwin-sicbo-tai-phu": "sunwin-sicbo",
    "sunwin-sicbox88": "sunwin-sicbo",
    "sun-sicbo": "sunwin-sicbo",
    "789club-tx": "789-tai-xiu",
    "789club-taixiu": "789-tai-xiu",
    "789club-sicbo": "789-sicbo-md5",
    "789club-sicbomd5": "789-sicbo-md5",
    "789club-sicbotaiphu": "789-sicbo-md5",
    "789-tx": "789-tai-xiu",
    "789-taixiu": "789-tai-xiu",
    "789-sicbo": "789-sicbo-md5",
    "sunhot-tx": "sunhot-tai-xiu",
    "sunhot-taixiu": "sunhot-tai-xiu",
    "sunhot-sicbo": "sunhot-sicbo-tai-phu",
    "sunhot-sicbotaiphu": "sunhot-sicbo-tai-phu",
    "lc79bet-tx": "lc79-tx",
    "lc79bet-taixiu": "lc79-tx",
    "lc79bet-txmd5": "lc79-md5",
    "lc79bet-md5": "lc79-md5",
    "lc79-txmd5": "lc79-md5",
    "lc79-taixiu": "lc79-tx",
    "betvip-txmd5": "betvip-md5",
    "betvip-taixiu": "betvip-tx",
    "xocdia88-txmd5": "xocdia88-md5",
    "xocdia88-taixiu": "xocdia88-tx",
    "son789-txmd5": "son789-tx",
    "son789-taixiu": "son789-tx",
    "max789-txmd5": "max789-md5",
    "max789-taixiu": "max789-tx",
    "rikvip-txmd5": "rikvip-md5",
    "rikvip-taixiu": "rikvip-tx",
    "sao789-txmd5": "sao789-md5",
    "sao789-taixiu": "sao789-tx",
    "hitclub-txmd5": "hitclub-md5",
    "hitclub-taixiu": "hitclub-tx",
    "b52club-tx": "b52-tx",
    "b52club-taixiu": "b52-tx",
    "b52club-md5": "b52-md5",
    "b52club-txmd5": "b52-md5",
    "b52club-sicbo": "b52-sicbo",
    "b52-taixiu": "b52-tx",
    "sumclub-txmd5": "sumclub-md5",
    "sumclub-taixiu": "sumclub-tx",
}

for name, mod in GAME_MODULES.items():
    app.register_blueprint(mod.bp)


def _resolve_key(game, table):
    raw_key = f"{game.lower()}-{table.lower()}"
    return KEY_ALIAS.get(raw_key, raw_key)


def _split_key(key):
    if "-" in key:
        g, t = key.split("-", 1)
        return g, t
    return key, "tx"


def _load_by_key(key):
    if key == "sunwin-tx":
        return _sunwin_to_standard_raw()
    if key == "sunwin-sicbo":
        return sunwin_sicbo_client.get_history()
    return storage.load(key)


def _load_all_merged():
    data = storage.load_all_raw()
    data["sunwin-tx"] = _sunwin_to_standard_raw()
    data["sunwin-sicbo"] = sunwin_sicbo_client.get_history()
    return data


@app.route("/", methods=["GET"])
def home_ui():
    """Mở trực tiếp giao diện HTML gộp."""
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/info", methods=["GET"])
def api_info():
    keys = sorted(
        set(storage.list_all_keys())
        | {"sunwin-tx", "sunwin-sicbo"}
        | set(c789_sunhot.GAME_KEYS_789)
        | set(c789_sunhot.GAME_KEYS_SUNHOT)
    )
    return jsonify({
        "service": "API Hub — Raw + Lịch sử + Dự đoán (algo.py)",
        "games": ["sunwin", "sunhot"] + list(GAME_MODULES.keys()),
        "data_keys": keys,
        "notes": {
            "sunwin": "Tài Xỉu + Sicbo Tài Phú (x88); tự lấy web_domains['sun.win'] từ swebv363.json; proxy dùng file proxy-sunwin.js",
            "789club": f"Gộp {len(c789_sunhot.GAME_KEYS_789)} bàn trong 789club.py",
            "sunhot": f"Gộp {len(c789_sunhot.GAME_KEYS_SUNHOT)} bàn trong 789club.py",
        },
        "endpoints": {
            "sunwin_taixiu": "/api/sunwin/taixiu?limit=10",
            "sunwin_sicbo": "/api/sunwin/sicbo?limit=10",
            "sunwin_status": "/api/sunwin/status",
            "c789_status": "/api/789club/status",
            "sunhot_status": "/api/sunhot/status",
            "raw_all": "/api/all/raw",
            "raw_one": "/api/raw/<game>/<table>",
            "history_all": "/api/all/history?limit=10",
            "history_one": "/api/<game>/<table>?limit=10",
            "predict_all": "/api/all/predict",
            "predict_one": "/api/predict/<game>/<table>",
        }
    })


@app.route("/api/sunwin/status", methods=["GET"])
def api_sunwin_status():
    dyn_origin, _ = sunwin.get_dynamic_origin_headers()
    return jsonify({
        "taixiu": sunwin_client.get_status(),
        "sicbo_tai_phu": sunwin_sicbo_client.get_status(),
        "dynamic_origin": dyn_origin,
        "proxy_file": "proxy-sunwin.js",
    })


@app.route("/api/sunwin/relogin", methods=["POST"])
def api_sunwin_relogin():
    sunwin_client.trigger_relogin("API /api/sunwin/relogin")
    return jsonify({"ok": True, "message": "Đang đăng nhập lại Sunwin Tài Xỉu & Sicbo Tài Phú"})


@app.route("/api/all/raw", methods=["GET"])
def api_all_raw():
    return jsonify(_load_all_merged())


@app.route("/api/raw/<game>/<table>", methods=["GET"])
def api_raw_one(game, table):
    key = _resolve_key(game, table)
    if key == "sunwin-tx":
        data = sunwin_client.get_history()
    elif key == "sunwin-sicbo":
        data = sunwin_sicbo_client.get_history()
    else:
        data = storage.load(key)
    return jsonify({"key": key, "total": len(data), "raw": data})


@app.route("/api/all/history", methods=["GET"])
def api_all_history():
    limit = max(1, min(request.args.get("limit", 10, type=int), 100))
    all_raw = _load_all_merged()
    return jsonify({k: algo.format_simple_history(h, limit=limit) for k, h in all_raw.items()})


@app.route("/api/history/<game>/<table>", methods=["GET"])
@app.route("/api/<game>/<table>", methods=["GET"])
def api_history_one(game, table):
    limit = max(1, min(request.args.get("limit", 10, type=int), 100))
    key = _resolve_key(game, table)
    hist = _load_by_key(key)
    return jsonify(algo.format_simple_history(hist, limit=limit))


@app.route("/api/all/predict", methods=["GET"])
def api_all_predict():
    all_raw = _load_all_merged()
    out = {}
    for key, hist in all_raw.items():
        g, t = _split_key(key)
        out[key] = algo.predict(hist, game_name=g, table_name=t)
    return jsonify(out)


@app.route("/api/predict/<game>/<table>", methods=["GET"])
def api_predict_one(game, table):
    key = _resolve_key(game, table)
    g, t = _split_key(key)
    hist = _load_by_key(key)
    return jsonify(algo.predict(hist, game_name=g, table_name=t))


def start_all_workers():
    try:
        sunwin_client.start()
        sunwin_sicbo_client.start()
        logger.info("✅ Đã khởi động worker: sunwin (Tài Xỉu + Sicbo Tài Phú x88)")
    except Exception as e:
        logger.error(f"❌ Lỗi khởi động sunwin: {e}")

    for name, mod in GAME_MODULES.items():
        if hasattr(mod, "start_background"):
            try:
                mod.start_background()
                logger.info(f"✅ Đã khởi động worker: {name}")
            except Exception as e:
                logger.error(f"❌ Lỗi khởi động {name}: {e}")


if __name__ == "__main__":
    start_all_workers()
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
