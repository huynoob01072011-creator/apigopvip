import threading

_mem_store = {}
_locks = {}
_locks_guard = threading.Lock()


def _get_lock(key):
    with _locks_guard:
        if key not in _locks:
            _locks[key] = threading.Lock()
        return _locks[key]


def _safe_key(key):
    return "".join(c for c in str(key) if c.isalnum() or c in ("-", "_"))


def load(key, default=None):
    """Đọc lịch sử trong bộ nhớ RAM theo tên game (không cần thư mục data/)."""
    sk = _safe_key(key)
    lock = _get_lock(sk)
    with lock:
        if sk not in _mem_store:
            return [] if default is None else default
        data = _mem_store[sk]
        return list(data) if isinstance(data, list) else data


def save(key, data):
    """Lưu lịch sử trực tiếp trong bộ nhớ RAM theo tên game (không tạo thư mục)."""
    sk = _safe_key(key)
    lock = _get_lock(sk)
    with lock:
        _mem_store[sk] = list(data) if isinstance(data, list) else data


def list_all_keys():
    """Liệt kê tất cả game key đang có dữ liệu trong RAM."""
    with _locks_guard:
        return sorted(_mem_store.keys())


def load_all_raw():
    """Gộp toàn bộ dữ liệu raw của tất cả game theo tên key riêng biệt."""
    return {k: load(k) for k in list_all_keys()}
