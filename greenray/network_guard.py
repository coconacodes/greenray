"""Network guard: GreenRay makes no network calls, and this module enforces it.

install() patches, for the whole Python process:
  socket.socket.connect / connect_ex / sendto   non-loopback address -> RuntimeError
  socket.getaddrinfo                            DNS lookup of a non-local name -> RuntimeError
  urllib.request.urlopen                        http/https/ftp to a non-loopback host -> RuntimeError
  http.client.HTTPConnection.connect            non-loopback host -> RuntimeError
  requests.Session.request (only if requests is installed)

and, as a backstop, a Python audit hook (sys.addaudithook) that sees every
socket operation inside Python's own socket module, so nothing that goes
through Python can slip past the patches above:
  socket.connect / sendto / sendmsg             (also raw _socket sockets and UDP sendmsg)
  socket.getaddrinfo / gethostbyname / gethostbyaddr / getnameinfo   (every DNS lookup)

Every blocked attempt is appended to logs/net.log with a timestamp. Loopback
(127.0.0.0/8, ::1, "localhost"), this machine's own name and local IPC
(AF_UNIX) stay allowed.

Limits (also in docs/DISCLOSURES.md): native code (ONNX Runtime, Qt) and
child processes do not go through Python sockets and are not hooked.
GreenRay never asks them to use the network; the full proof is running
with Wi-Fi off.
"""
from __future__ import annotations

import datetime as _dt
import ipaddress
import socket
import sys
import threading
import urllib.parse
from pathlib import Path

from . import config

_lock = threading.Lock()
_state = {"installed": False, "blocked": 0, "log_path": None, "originals": {}, "hooked": False}


# --------------------------------------------------------------------------- helpers
def _is_loopback_host(host) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    host = str(host).strip("[]").lower()
    if host in ("localhost", "localhost.localdomain", ""):
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _is_local_name(host) -> bool:
    """Loopback, or this machine's own host name (looking it up stays on the machine)."""
    if _is_loopback_host(host):
        return True
    try:
        own = socket.gethostname().lower()
    except OSError:
        return False
    name = host.decode("ascii", "ignore") if isinstance(host, bytes) else str(host)
    return name.strip("[]").lower() in (own, own.split(".")[0])


def _audit(event: str, args) -> None:
    """sys.addaudithook backstop: every Python socket operation passes through here."""
    if not _state["installed"] or not event.startswith("socket."):
        return
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        _check_address(args[1] if len(args) > 1 else None, f"{event} (audit)")
    elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        if not _is_local_name(args[0]):
            _block(str(args[0]), f"dns.{event.split('.', 1)[1]} (audit)")
    elif event == "socket.getnameinfo":
        sockaddr = args[0]
        host = sockaddr[0] if isinstance(sockaddr, tuple) and sockaddr else None
        if not _is_local_name(host):
            _block(str(host), "dns.getnameinfo (audit)")


def _log_path() -> Path:
    return Path(_state["log_path"] or config.NET_LOG)


def _block(target: str, via: str):
    with _lock:
        _state["blocked"] += 1
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().isoformat(timespec="seconds")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{stamp} BLOCKED {via} {target}\n")
    raise RuntimeError(f"Network call blocked: {target}")


def _check_address(address, via: str) -> None:
    if isinstance(address, (str, bytes)):  # AF_UNIX path: local IPC
        return
    if isinstance(address, tuple) and address:
        host = address[0]
        if not _is_loopback_host(host):
            port = address[1] if len(address) > 1 else "?"
            _block(f"{host}:{port}", via)


def _check_url(url, via: str) -> None:
    full = url.full_url if hasattr(url, "full_url") else str(url)
    parts = urllib.parse.urlsplit(full)
    if parts.scheme in ("http", "https", "ftp", "ws", "wss") and not _is_loopback_host(parts.hostname):
        _block(full, via)


# --------------------------------------------------------------------------- install
def install(log_path: Path | None = None) -> bool:
    """Patch every Python network entry point. Safe to call twice."""
    if _state["installed"]:
        return True
    _state["log_path"] = log_path
    if not _state["hooked"]:
        sys.addaudithook(_audit)    # cannot be removed; inactive while not installed
        _state["hooked"] = True
    orig = _state["originals"]
    orig["connect"] = socket.socket.connect
    orig["connect_ex"] = socket.socket.connect_ex
    orig["sendto"] = socket.socket.sendto
    orig["getaddrinfo"] = socket.getaddrinfo

    def connect(self, address):
        _check_address(address, "socket.connect")
        return orig["connect"](self, address)

    def connect_ex(self, address):
        _check_address(address, "socket.connect_ex")
        return orig["connect_ex"](self, address)

    def sendto(self, data, *args):
        _check_address(args[-1] if args else None, "socket.sendto")
        return orig["sendto"](self, data, *args)

    def getaddrinfo(host, *args, **kwargs):
        if not _is_local_name(host):
            _block(str(host), "dns.getaddrinfo")
        return orig["getaddrinfo"](host, *args, **kwargs)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.socket.sendto = sendto
    socket.getaddrinfo = getaddrinfo

    import http.client
    import urllib.request
    orig["urlopen"] = urllib.request.urlopen
    orig["http_connect"] = http.client.HTTPConnection.connect

    def urlopen(url, *args, **kwargs):
        _check_url(url, "urllib.urlopen")
        return orig["urlopen"](url, *args, **kwargs)

    def http_connect(self):
        if not _is_loopback_host(self.host):
            _block(f"{self.host}:{self.port}", "http.client")
        return orig["http_connect"](self)

    urllib.request.urlopen = urlopen
    http.client.HTTPConnection.connect = http_connect

    try:  # requests is not part of GreenRay, but block it if something imports it
        import requests
        orig["requests"] = requests.Session.request

        def request(self, method, url, *args, **kwargs):
            _check_url(url, f"requests.{str(method).lower()}")
            return orig["requests"](self, method, url, *args, **kwargs)

        requests.Session.request = request
    except ImportError:
        pass

    orig["patched"] = {"connect": connect, "getaddrinfo": getaddrinfo, "urlopen": urlopen}
    _state["installed"] = True
    return True


def uninstall() -> None:
    """Restore the originals (used by tests)."""
    if not _state["installed"]:
        return
    import http.client
    import urllib.request
    orig = _state["originals"]
    socket.socket.connect = orig["connect"]
    socket.socket.connect_ex = orig["connect_ex"]
    socket.socket.sendto = orig["sendto"]
    socket.getaddrinfo = orig["getaddrinfo"]
    urllib.request.urlopen = orig["urlopen"]
    http.client.HTTPConnection.connect = orig["http_connect"]
    if "requests" in orig:
        import requests
        requests.Session.request = orig["requests"]
    _state.update(installed=False, blocked=0, log_path=None, originals={})   # the audit hook goes quiet


def verify() -> bool:
    """True when the guard is installed and its patches are still in place.

    Every non-loopback call through a patched entry point is blocked, so with
    the patches intact no unblocked Python-level call can have happened.
    """
    if not _state["installed"] or not _state["hooked"]:
        return False
    import urllib.request
    p = _state["originals"]["patched"]
    return (socket.socket.connect is p["connect"] and socket.getaddrinfo is p["getaddrinfo"]
            and urllib.request.urlopen is p["urlopen"])


def blocked_count() -> int:
    return _state["blocked"]


def summary_line() -> str:
    if not verify():
        return "Network guard: NOT ACTIVE."
    n = _state["blocked"]
    if n == 0:
        return "Network guard: 0 calls attempted."
    return f"Network guard: {n} calls attempted, {n} blocked (see logs/net.log)."


def footer_status() -> tuple[bool, str]:
    if not verify():
        return False, "Network guard NOT active"
    if _state["blocked"]:
        return True, f"Offline — {_state['blocked']} call(s) blocked by network guard."
    return True, config.OFFLINE_TEXT
