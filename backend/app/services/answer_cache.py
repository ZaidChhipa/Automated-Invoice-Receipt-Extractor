import re
import threading
from collections import OrderedDict

from app.schemas import ReceiptAnswer

MAX_ENTRIES = 500
_lock = threading.Lock()
_versions: dict[str, int] = {}
_entries: OrderedDict[tuple[str, int, str], ReceiptAnswer] = OrderedDict()


def normalize_question(question: str) -> str:
    return " ".join(re.sub(r"[^\w\s-]", " ", question.casefold()).split())


def invalidate(owner_id: str | None) -> None:
    """Drop every cached answer for a user after their invoice data changes."""
    if not owner_id:
        return
    with _lock:
        _versions[owner_id] = _versions.get(owner_id, 0) + 1
        for key in [key for key in _entries if key[0] == owner_id]:
            del _entries[key]


def get(owner_id: str, key: str) -> ReceiptAnswer | None:
    with _lock:
        entry_key = (owner_id, _versions.get(owner_id, 0), key)
        answer = _entries.get(entry_key)
        if answer is None:
            return None
        _entries.move_to_end(entry_key)
        return answer.model_copy(update={"cached": True})


def put(owner_id: str, key: str, answer: ReceiptAnswer, version: int) -> None:
    with _lock:
        if _versions.get(owner_id, 0) != version:
            return  # Data changed while the answer was being computed.
        _entries[(owner_id, version, key)] = answer.model_copy(update={"cached": False})
        while len(_entries) > MAX_ENTRIES:
            _entries.popitem(last=False)


def version(owner_id: str) -> int:
    with _lock:
        return _versions.get(owner_id, 0)
