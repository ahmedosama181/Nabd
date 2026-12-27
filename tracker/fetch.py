"""Tiny HTTP helper (stdlib only) with retries and a clear message for macOS certificate problems."""
import os
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class FetchError(Exception):
    pass


_CTX = None
_asked_windows, _windows_lock = set(), threading.Lock()


def _context():
    """TLS context: certifi if installed, else the system store. A portable Python on macOS may not
    know where the system certificates live, so fall back to macOS's own bundle at /etc/ssl/cert.pem."""
    global _CTX
    if _CTX is None:
        try:
            import certifi  # type: ignore

            _CTX = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            _CTX = ssl.create_default_context()
            if not _CTX.cert_store_stats().get("x509_ca") and os.path.exists("/etc/ssl/cert.pem"):
                _CTX.load_verify_locations("/etc/ssl/cert.pem")
    return _CTX


def _windows_root(url):
    """Windows installs many root certificates only when Windows itself first meets a site that needs one, and
    Python sees just the installed ones: on a new PC the check fails although the site is fine. So let Windows' own
    curl visit the site once (it checks certificates too), then look at the store again. Returns True to try again."""
    global _CTX
    host = urllib.parse.urlsplit(url).hostname
    curl = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
    with _windows_lock:  # others wait here, then use the refreshed store
        if host not in _asked_windows:
            _asked_windows.add(host)
            try:
                subprocess.run([curl, "-s", "-o", "NUL", "--max-time", "10", "https://%s/" % host], timeout=15,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)  # no window
            except (OSError, subprocess.SubprocessError):
                return False
            _CTX = None
    return True


def get(url, timeout=20, retries=2, accept="*/*"):
    """GET a URL and return the body as bytes. Raises FetchError after the last retry."""
    try:
        return _get(url, timeout, retries, accept)
    except ssl.SSLCertVerificationError:
        if os.name == "nt" and _windows_root(url):
            try:
                return _get(url, timeout, retries, accept)
            except ssl.SSLCertVerificationError:
                pass
    raise FetchError("TLS certificate check failed." + ("" if os.name == "nt" else (
        " On a Mac with python.org Python, run 'Install Certificates.command' (in /Applications/Python 3.x/) and try again.")))


def _get(url, timeout, retries, accept):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
            with urllib.request.urlopen(req, timeout=timeout, context=_context()) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last = "HTTP %s" % exc.code
            if exc.code in (400, 403, 404):  # retrying will not help
                break
            if exc.code == 429:  # rate limited: retrying right away only makes it worse
                break
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise reason
            last = str(reason)
        except Exception as exc:  # timeouts, resets, ...
            last = "%s: %s" % (type(exc).__name__, exc)
        if attempt + 1 < retries:
            time.sleep(1.5 * (attempt + 1))
    raise FetchError("%s (%s)" % (url.split("?")[0], last))
