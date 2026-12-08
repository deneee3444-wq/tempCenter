import math
import os
import random
import threading
import time
from collections import deque
from flask import Flask, jsonify, request

app = Flask(__name__)

COOLDOWN_MIN_SEC = int(os.environ.get("COOLDOWN_MIN_SEC", "200"))
COOLDOWN_MAX_SEC = int(os.environ.get("COOLDOWN_MAX_SEC", "300"))
TICKET_TTL_SEC = int(os.environ.get("TICKET_TTL_SEC", "40"))

_lock = threading.Lock()
_queue = deque()
_last_seen = {}
_busy_until = 0.0


def _purge_expired(now: float) -> None:
    expired = [t for t, ts in _last_seen.items() if now - ts > TICKET_TTL_SEC]
    if not expired:
        return
    expired_set = set(expired)
    for t in expired:
        _last_seen.pop(t, None)
        print(f"[CENTRAL] Süresi dolan bilet düşürüldü: {t[:8]}")
    kept = [t for t in _queue if t not in expired_set]
    _queue.clear()
    _queue.extend(kept)


@app.route("/", methods=["GET", "POST"])
def check_and_acquire():
    global _busy_until
    data = request.get_json(silent=True) if request.is_json else None
    raw_ticket = (data.get("ticket") if isinstance(data, dict) else None) or request.args.get("ticket")
    ticket = str(raw_ticket).strip() if raw_ticket else ""

    now = time.time()
    with _lock:
        _purge_expired(now)

        if not ticket:
            remaining = max(1, math.ceil(_busy_until - now)) if _busy_until > now else 0
            is_busy = now < _busy_until or bool(_queue)
            return jsonify({"busy": is_busy, "wait_sec": remaining, "queue_len": len(_queue)})

        if ticket not in _last_seen:
            _queue.append(ticket)
        _last_seen[ticket] = now

        head = _queue[0] if _queue else None
        if now >= _busy_until and head == ticket:
            _queue.popleft()
            _last_seen.pop(ticket, None)
            cooldown = random.randint(COOLDOWN_MIN_SEC, COOLDOWN_MAX_SEC)
            _busy_until = now + cooldown
            print(f"[CENTRAL] İzin verildi -> ticket={ticket[:8]} | cooldown={cooldown}s | bekleyen={len(_queue)}")
            return jsonify({"busy": False})

        remaining = max(1, math.ceil(_busy_until - now)) if _busy_until > now else 1
        try:
            position = list(_queue).index(ticket) + 1
        except ValueError:
            position = len(_queue)
        print(f"[CENTRAL] Meşgul -> ticket={ticket[:8]} | sira={position}/{len(_queue)} | kalan={remaining}s")
        return jsonify({"busy": True, "wait_sec": remaining, "position": position})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
