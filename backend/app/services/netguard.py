"""SSRF guard: outgoing requests to user-supplied URLs may only reach public internet addresses.

Used as an httpx request hook, so it also checks every redirect hop. Private, loopback, link-local (cloud
metadata 169.254.169.254), reserved and multicast addresses are refused unless ALLOW_PRIVATE_CRAWL=true
(for a site running on your own computer while testing).
"""
from __future__ import annotations

import ipaddress
import socket
import time

import httpx

from ..config import settings

_cache: dict[str, tuple[float, bool]] = {}


class BlockedAddress(httpx.HTTPError):
    def __init__(self, host: str):
        super().__init__(f"Blocked: {host} is a private or local network address.")


def is_public_host(host: str) -> bool:
    host = (host or "").strip("[]").lower()
    hit = _cache.get(host)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    try:
        ips = [ai[4][0] for ai in socket.getaddrinfo(host, None)]
    except OSError:
        return True  # unresolvable: the request itself will fail; nothing private can be reached
    ok = bool(ips)
    for ip in ips:
        a = ipaddress.ip_address(ip.split("%")[0])
        if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified:
            ok = False
    _cache[host] = (time.time(), ok)
    return ok


def guard_request(request: httpx.Request) -> None:
    if settings.allow_private_crawl:
        return
    if not is_public_host(request.url.host):
        raise BlockedAddress(request.url.host)
