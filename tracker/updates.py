"""Is there a newer Nabd? Asks GitHub once a day, in the background. Nothing about you or this computer is sent."""
import json
import re
import threading

from . import VERSION
from .fetch import get
from .live import Throttle

URL = "https://api.github.com/repos/ahmedosama181/Nabd/releases/latest"
enabled = True
_latest = Throttle(24 * 3600, base_backoff=3600, max_backoff=24 * 3600)
_busy = threading.Event()


def _parts(version):
    m = re.match(r"v?(\d+(?:\.\d+){1,3})$", version or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def _fetch():
    tag = json.loads(get(URL, timeout=10, retries=1, accept="application/vnd.github+json").decode("utf-8"))["tag_name"]
    if not _parts(tag):
        raise ValueError("unexpected version")
    return tag.lstrip("v")


def _refresh():
    try:
        _latest.get(_fetch)
    finally:
        _busy.clear()


def newer():
    """The newer version ("1.3.0"), or None. Never waits: the answer of a check shows up on the next call."""
    if not enabled:
        return None
    if _latest.due() and not _busy.is_set():
        _busy.set()
        threading.Thread(target=_refresh, daemon=True).start()
    found = _latest.value
    return found if found and _parts(found) > _parts(VERSION) else None
