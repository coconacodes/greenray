"""Network guard tests (Module 6). The guard is installed and removed per test."""
from __future__ import annotations

import http.client
import socket
import socketserver
import threading
import urllib.request

import pytest

from greenray import config, network_guard


@pytest.fixture
def guard():
    network_guard.uninstall()
    network_guard.install()
    yield network_guard
    network_guard.uninstall()


@pytest.fixture
def local_server():
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nok")

    srv = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_network_guard_blocks_http(guard):
    with pytest.raises(RuntimeError, match="Network call blocked"):
        urllib.request.urlopen("https://example.com", timeout=2)
    with pytest.raises(RuntimeError, match="Network call blocked"):
        http.client.HTTPSConnection("example.com", timeout=2).request("GET", "/")


def test_network_guard_blocks_requests(guard):
    requests = pytest.importorskip("requests", reason="requests is not part of the pinned stack")
    with pytest.raises(RuntimeError, match="Network call blocked"):
        requests.get("https://example.com", timeout=2)


def test_network_guard_blocks_socket(guard):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(RuntimeError, match=r"8\.8\.8\.8:53"):
            s.connect(("8.8.8.8", 53))
        with pytest.raises(RuntimeError):
            s.sendto(b"x", ("8.8.8.8", 53))
    finally:
        s.close()
    t = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError):
            t.connect_ex(("1.1.1.1", 443))
    finally:
        t.close()


def test_network_guard_blocks_dns(guard):
    with pytest.raises(RuntimeError, match="example.org"):
        socket.getaddrinfo("example.org", 443)


def test_network_guard_allows_loopback(guard, local_server):
    with socket.create_connection(("127.0.0.1", local_server), timeout=2) as s:
        assert s.recv(64).startswith(b"HTTP/1.0 200")
    conn = http.client.HTTPConnection("localhost", local_server, timeout=2)
    conn.request("GET", "/")
    assert conn.getresponse().read() == b"ok"
    assert guard.blocked_count() == 0
    assert guard.summary_line() == "Network guard: 0 calls attempted."


def test_network_guard_logs(guard):
    s = socket.socket()
    try:
        with pytest.raises(RuntimeError):
            s.connect(("8.8.8.8", 53))
    finally:
        s.close()
    log = config.NET_LOG.read_text(encoding="utf-8")
    assert "BLOCKED socket.connect 8.8.8.8:53" in log
    assert guard.blocked_count() == 1
    assert "1 calls attempted, 1 blocked" in guard.summary_line()


def test_network_guard_verify(guard):
    assert guard.verify()
    network_guard.uninstall()
    assert not network_guard.verify()
    assert network_guard.summary_line() == "Network guard: NOT ACTIVE."


def test_full_scan_makes_no_network_call(guard, pipeline):
    """A complete OCR + rules scan with the guard on: nothing attempted, nothing logged."""
    from tests.conftest import load
    result = pipeline.scan(load("mock_04_coffee.png"))
    assert result.state == "FLAGGED"
    assert guard.blocked_count() == 0
    assert not config.NET_LOG.exists() or config.NET_LOG.read_text() == ""


# ---------------------------------------------------------------- brutal-test regressions
def test_network_guard_blocks_udp_sendmsg(guard):
    """sendmsg is not patched; the audit hook catches it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(RuntimeError, match="Network call blocked"):
            s.sendmsg([b"x"], [], 0, ("8.8.8.8", 53))
    finally:
        s.close()


def test_network_guard_blocks_every_dns_lookup(guard):
    for lookup in (lambda: socket.gethostbyname("example.org"),
                   lambda: socket.gethostbyname_ex("example.org"),
                   lambda: socket.gethostbyaddr("8.8.8.8"),
                   lambda: socket.getnameinfo(("8.8.8.8", 53), 0)):
        with pytest.raises(RuntimeError, match="Network call blocked"):
            lookup()


def test_network_guard_blocks_raw_c_socket(guard):
    """A socket made from the C module directly bypasses the patched class."""
    import _socket
    s = _socket.socket()
    try:
        with pytest.raises(RuntimeError, match=r"1\.1\.1\.1:80"):
            s.connect(("1.1.1.1", 80))
    finally:
        s.close()
    assert guard.blocked_count() == 1


def test_network_guard_hook_quiet_after_uninstall(guard):
    network_guard.uninstall()
    assert socket.gethostbyname("localhost")             # no error, nothing counted
    assert network_guard.blocked_count() == 0
