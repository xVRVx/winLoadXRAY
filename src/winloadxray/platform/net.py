"""Сетевые проверки: TCP-пинг, TLS-рукопожатие и «сквозной» пинг через локальный прокси."""
from __future__ import annotations

import socket
import ssl
import time


def tcp_ping(host: str, port: int, timeout: float = 2.5):
    """Замер установки TCP-соединения. Возвращает (мс, статус); при ошибке мс = -1."""
    if not host or not port:
        return -1, "No Host"
    try:
        started = time.perf_counter()
        with socket.create_connection((host, int(port)), timeout=timeout):
            pass
        return round((time.perf_counter() - started) * 1000), "OK"
    except socket.timeout:
        return -1, "Таймаут"
    except Exception:
        return -1, "Ошибка"


def tls_ping(host: str, port: int, sni: str = None, timeout: float = 3.5):
    """Полное TLS-рукопожатие с SNI и HTTP-запросом (проверка, что DPI не режет туннель)."""
    if not host or not port:
        return -1, "No Host"
    sock = None
    try:
        started = time.perf_counter()
        sock = socket.create_connection((host, int(port)), timeout=timeout)

        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

        server_hostname = sni if sni else host
        with context.wrap_socket(sock, server_hostname=server_hostname) as ssock:
            request = (
                "HEAD / HTTP/1.1\r\n"
                "Host: {}\r\n"
                "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36\r\n"
                "Accept: */*\r\n"
                "Connection: close\r\n\r\n"
            ).format(server_hostname).encode("utf-8")
            ssock.sendall(request)
            ssock.recv(256)

        return round((time.perf_counter() - started) * 1000), "OK"
    except socket.timeout:
        return -1, "Таймаут"
    except ssl.SSLError:
        return -1, "TLS Сброс"
    except Exception:
        return -1, "Ошибка"
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def smart_ping(host: str, port: int, sni: str = None, timeout: float = 3.5):
    """Если есть SNI — TLS+HTTP, иначе TCP."""
    if sni:
        ms, status = tls_ping(host, port, sni, timeout=timeout)
        if ms >= 0:
            return ms, status
    return tcp_ping(host, port, timeout=2.5)


def real_proxy_ping(host: str = "127.0.0.1", port: int = 2080, timeout: float = 4.0):
    """Сквозная проверка через локальный прокси Xray (SOCKS5 или HTTP) до generate_204."""
    started = time.perf_counter()
    try:
        # 1. SOCKS5 (RFC 1928)
        try:
            with socket.create_connection((host, int(port)), timeout=timeout) as sock:
                sock.settimeout(timeout)
                sock.sendall(b"\x05\x01\x00")
                auth_resp = sock.recv(2)
                if auth_resp == b"\x05\x00":
                    domain = b"cp.cloudflare.com"
                    connect_req = (
                        b"\x05\x01\x00\x03" + bytes([len(domain)]) + domain + (80).to_bytes(2, "big")
                    )
                    sock.sendall(connect_req)
                    conn_resp = sock.recv(512)
                    if conn_resp and len(conn_resp) >= 2 and conn_resp[1] == 0:
                        http_req = (
                            b"GET /generate_204 HTTP/1.1\r\n"
                            b"Host: cp.cloudflare.com\r\n"
                            b"User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n"
                            b"Accept: */*\r\n"
                            b"Connection: close\r\n\r\n"
                        )
                        sock.sendall(http_req)
                        data = sock.recv(512)
                        if b"204" in data or b"200" in data or b"301" in data:
                            return round((time.perf_counter() - started) * 1000), "OK"
                        return -1, "HTTP Err"
                    return -1, "SOCKS5 Err"
        except Exception:
            pass

        # 2. HTTP-прокси на том же порту
        with socket.create_connection((host, int(port)), timeout=timeout) as sock:
            sock.settimeout(timeout)
            http_proxy_req = (
                b"GET http://cp.cloudflare.com/generate_204 HTTP/1.1\r\n"
                b"Host: cp.cloudflare.com\r\n"
                b"User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n"
                b"Proxy-Connection: close\r\n\r\n"
            )
            sock.sendall(http_proxy_req)
            data = sock.recv(512)
            if b"204" in data or b"200" in data or b"301" in data:
                return round((time.perf_counter() - started) * 1000), "OK"
            return -1, "HTTP Err"
    except socket.timeout:
        return -1, "Таймаут"
    except Exception:
        return -1, "Ошибка"
