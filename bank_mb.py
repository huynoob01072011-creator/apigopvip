"""
bank_mb.py — API Bank MBBank theo cơ chế cấp Token.
Luồng sử dụng:
    1. POST /api/bank/mbbank/connect  {"phone": "...", "password": "...", "account_no": "..."}
       -> Đăng nhập kiểm tra qua thư viện mbbank, lưu cấu hình vào data/mbbank_accounts.json và trả về token.
    2. Dùng token để gọi trực tiếp:
       - GET /api/bank/mbbank/balance/<token>
       - GET /api/bank/mbbank/history/<token>?days=7&limit=20
       - GET /api/bank/mbbank/accounts   (liệt kê token đã tạo, ẩn mật khẩu)
       - DELETE /api/bank/mbbank/disconnect/<token>
"""
import datetime
import json
import logging
import os
import secrets
import threading
from flask import Blueprint, jsonify, request

try:
    import mbbank
except ImportError:
    mbbank = None

logger = logging.getLogger("bank_mb")
bp = Blueprint("bank_mb", __name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
STORE_FILE = os.path.join(DATA_DIR, "mbbank_accounts.json")

_lock = threading.Lock()
_clients = {}  # token -> mbbank.MBBank instance (cache trong RAM)


def _load_accounts():
    with _lock:
        if not os.path.isfile(STORE_FILE):
            return {}
        try:
            with open(STORE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def _save_accounts(accounts):
    tmp = f"{STORE_FILE}.tmp"
    with _lock:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(accounts, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STORE_FILE)


def _mask_acct(acct):
    s = str(acct or "").strip()
    if len(s) <= 4:
        return "****"
    return f"{'*' * (len(s) - 4)}{s[-4:]}"


def _get_client(token, record):
    if mbbank is None:
        raise RuntimeError("Thiếu thư viện mbbank / dependencies (Pillow, aiohttp, mb-capcha-ocr, pydantic, cryptography).")
    client = _clients.get(token)
    if client is None:
        client = mbbank.MBBank(username=record["phone"], password=record["password"])
        _clients[token] = client
    return client


def _resolve_token():
    return (
        request.view_args.get("token")
        or request.args.get("token")
        or request.headers.get("X-Bank-Token")
        or ""
    ).strip()


@bp.route("/api/bank/mbbank/connect", methods=["POST"])
def mb_connect():
    body = request.get_json(silent=True) or {}
    phone = str(body.get("phone") or body.get("username") or body.get("sdt") or "").strip()
    password = str(body.get("password") or body.get("matkhau") or "").strip()
    account_no = str(body.get("account_no") or body.get("stk") or "").strip()

    if not phone or not password or not account_no:
        return jsonify({
            "ok": False,
            "error": "Vui lòng nhập đủ phone (SĐT/tên đăng nhập), password (mật khẩu) và account_no (STK)."
        }), 400

    if mbbank is None:
        return jsonify({
            "ok": False,
            "error": "Server chưa cài đủ thư viện MBBank (xem requirements.txt)."
        }), 500

    try:
        client = mbbank.MBBank(username=phone, password=password)
        balance_info = client.getBalance()
        acct_list = getattr(balance_info, "acct_list", []) or []
        matched = next((a for a in acct_list if str(getattr(a, "acctNo", "")) == account_no), None)
        if acct_list and matched is None:
            available = [str(getattr(a, "acctNo", "")) for a in acct_list]
            return jsonify({
                "ok": False,
                "error": f"STK {account_no} không thuộc tài khoản này. STK tìm thấy: {', '.join(available)}"
            }), 400
    except Exception as e:
        logger.warning(f"MBBank login failed: {e}")
        return jsonify({
            "ok": False,
            "error": f"Đăng nhập MBBank thất bại: {e}"
        }), 401

    token = f"mb_{secrets.token_urlsafe(18)}"
    accounts = _load_accounts()
    accounts[token] = {
        "phone": phone,
        "password": password,
        "account_no": account_no,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    _save_accounts(accounts)
    _clients[token] = client

    return jsonify({
        "ok": True,
        "token": token,
        "account_no": _mask_acct(account_no),
        "endpoints": {
            "balance": f"/api/bank/mbbank/balance/{token}",
            "history": f"/api/bank/mbbank/history/{token}?days=7&limit=20",
        }
    })


@bp.route("/api/bank/mbbank/accounts", methods=["GET"])
def mb_accounts():
    accounts = _load_accounts()
    items = [
        {
            "token": tok,
            "account_no": _mask_acct(rec.get("account_no")),
            "created_at": rec.get("created_at"),
            "endpoints": {
                "balance": f"/api/bank/mbbank/balance/{tok}",
                "history": f"/api/bank/mbbank/history/{tok}?days=7&limit=20",
            }
        }
        for tok, rec in accounts.items()
    ]
    return jsonify({"ok": True, "count": len(items), "accounts": items})


@bp.route("/api/bank/mbbank/disconnect/<token>", methods=["DELETE", "POST"])
def mb_disconnect(token):
    accounts = _load_accounts()
    if token not in accounts:
        return jsonify({"ok": False, "error": "Token không tồn tại."}), 404
    del accounts[token]
    _save_accounts(accounts)
    _clients.pop(token, None)
    return jsonify({"ok": True, "message": "Đã hủy kết nối token."})


@bp.route("/api/bank/mbbank/balance/<token>", methods=["GET"])
@bp.route("/api/bank/mbbank/balance", methods=["GET"])
def mb_balance(token=None):
    tok = _resolve_token()
    accounts = _load_accounts()
    rec = accounts.get(tok)
    if not rec:
        return jsonify({"ok": False, "error": "Token không hợp lệ hoặc đã bị xóa."}), 401
    try:
        client = _get_client(tok, rec)
        info = client.getBalance()
        acct_list = getattr(info, "acct_list", []) or []
        target_no = str(rec["account_no"])
        target = next((a for a in acct_list if str(getattr(a, "acctNo", "")) == target_no), None)
        if target is None:
            return jsonify({"ok": False, "error": "Không tìm thấy STK trong tài khoản."}), 404
        return jsonify({
            "ok": True,
            "account_no": target_no,
            "account_name": getattr(target, "acctNm", None) or getattr(target, "acctAlias", None),
            "currency": getattr(target, "ccyCd", "VND"),
            "balance": getattr(target, "currentBalance", None),
        })
    except Exception as e:
        _clients.pop(tok, None)
        return jsonify({"ok": False, "error": f"Lỗi lấy số dư MBBank: {e}"}), 502


@bp.route("/api/bank/mbbank/history/<token>", methods=["GET"])
@bp.route("/api/bank/mbbank/history", methods=["GET"])
def mb_history(token=None):
    tok = _resolve_token()
    accounts = _load_accounts()
    rec = accounts.get(tok)
    if not rec:
        return jsonify({"ok": False, "error": "Token không hợp lệ hoặc đã bị xóa."}), 401

    days = max(1, min(request.args.get("days", 7, type=int), 30))
    limit = max(1, min(request.args.get("limit", 20, type=int), 100))
    to_date = datetime.datetime.now()
    from_date = to_date - datetime.timedelta(days=days)

    try:
        client = _get_client(tok, rec)
        res = client.getTransactionAccountHistory(
            accountNo=str(rec["account_no"]),
            from_date=from_date,
            to_date=to_date,
        )
        tx_list = getattr(res, "transactionHistoryList", []) or []
        items = []
        for tx in tx_list[:limit]:
            credit = int(float(getattr(tx, "creditAmount", 0) or 0))
            debit = int(float(getattr(tx, "debitAmount", 0) or 0))
            tx_type = "IN" if credit > 0 else "OUT"
            amount = credit if credit > 0 else -debit
            items.append({
                "date": getattr(tx, "transactionDate", None),
                "type": tx_type,
                "amount": amount,
                "description": getattr(tx, "description", ""),
                "balance": getattr(tx, "availableBalance", None),
                "ref_no": getattr(tx, "refNo", None),
            })
        return jsonify({
            "ok": True,
            "account_no": str(rec["account_no"]),
            "days": days,
            "count": len(items),
            "transactions": items,
        })
    except Exception as e:
        _clients.pop(tok, None)
        return jsonify({"ok": False, "error": f"Lỗi lấy lịch sử giao dịch MBBank: {e}"}), 502
