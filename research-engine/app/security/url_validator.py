"""SSRF-safe URL validation, DNS resolution, and URL normalization."""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


class SSRFError(ValueError):
    """Raised when a URL fails SSRF or scheme validation."""


_ALLOWED_SCHEMES = frozenset({"http", "https"})

# Explicit cloud metadata hostnames and IPs to block even if DNS behaves unexpectedly.
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.goog",
        "169.254.169.254",
        "100.100.100.200",
        "fd00:ec2::254",
    }
)

_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
    }
)


def is_public_ip(ip_str: str) -> bool:
    """Return True only if the IP address is globally routable and not private/reserved."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False

    # Carrier-grade NAT (100.64.0.0/10) is not always covered by is_private in older stdlibs.
    if isinstance(ip, ipaddress.IPv4Address):
        cgnat = ipaddress.IPv4Network("100.64.0.0/10")
        if ip in cgnat:
            return False

    # IPv4-mapped IPv6 addresses must also pass IPv4 checks.
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return is_public_ip(str(ip.ipv4_mapped))

    return ip.is_global


def normalize_url(raw_url: str) -> str:
    """Normalize a URL for deduplication (strip fragments, tracking params, default ports)."""
    parsed = urlparse(raw_url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]

    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in _TRACKING_PARAMS
    ]
    query = urlencode(sorted(filtered_query))
    return urlunparse((scheme, netloc, path, "", query, ""))


@dataclass(frozen=True)
class ValidatedTarget:
    """Validated URL and resolved public IP addresses."""

    url: str
    hostname: str
    port: int
    resolved_ips: tuple[str, ...]


ResolverFn = Callable[[str, int], list[str]]


def _default_resolve(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ip = str(sockaddr[0]).split("%")[0]
            if ip not in ips:
                ips.append(ip)
    return ips


class URLValidator:
    """Validates URLs and resolved destination IPs to prevent SSRF."""

    def __init__(self, resolver: ResolverFn | None = None) -> None:
        self._resolver = resolver or _default_resolve

    def validate(self, url: str) -> ValidatedTarget:
        """Validate scheme, hostname, port, and resolved IPs. Raises SSRFError on violation."""
        if not isinstance(url, str) or not url.strip():
            raise SSRFError("URL must be a non-empty string.")

        parsed = urlparse(url.strip())
        scheme = parsed.scheme.lower()
        if scheme not in _ALLOWED_SCHEMES:
            raise SSRFError(f"Unsupported URL scheme: {scheme!r}. Only http and https are allowed.")

        if parsed.username or parsed.password:
            raise SSRFError("URLs containing embedded credentials are not allowed.")

        hostname = parsed.hostname
        if not hostname:
            raise SSRFError("URL must include a valid hostname.")

        if "%" in hostname:
            raise SSRFError("Percent-encoded characters or zone IDs in hostnames are not allowed.")

        lower_host = hostname.lower().rstrip(".")
        if lower_host in _BLOCKED_HOSTNAMES or lower_host.endswith(".local") or lower_host.endswith(".internal"):
            raise SSRFError(f"Access to internal or metadata host {hostname!r} is blocked.")

        port = parsed.port or (443 if scheme == "https" else 80)

        # If hostname is already an IP literal, validate directly without DNS.
        ip_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
        try:
            ip_literal = ipaddress.ip_address(lower_host)
        except ValueError:
            ip_literal = None

        if ip_literal is not None:
            if not is_public_ip(lower_host):
                raise SSRFError(f"Access to non-public IP address {lower_host} is blocked.")
            return ValidatedTarget(url=url.strip(), hostname=hostname, port=port, resolved_ips=(lower_host,))

        try:
            resolved_ips = self._resolver(hostname, port)
        except OSError as exc:
            raise SSRFError(f"DNS resolution failed for {hostname!r}: {exc}") from exc

        if not resolved_ips:
            raise SSRFError(f"No IP addresses resolved for {hostname!r}.")

        for ip in resolved_ips:
            if not is_public_ip(ip):
                raise SSRFError(f"Host {hostname!r} resolved to non-public IP {ip}, which is blocked.")

        return ValidatedTarget(
            url=url.strip(),
            hostname=hostname,
            port=port,
            resolved_ips=tuple(resolved_ips),
        )
