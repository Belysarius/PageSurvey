"""URL normalization and public-network admission."""
import asyncio
import ipaddress
import re
import socket
from urllib.parse import quote, urljoin, urlsplit, urlunsplit


class PolicyError(ValueError):
    """A fixed, safe reason for rejecting a crawl."""


def normalize_url(value: str, base: str | None = None) -> str:
    if not isinstance(value, str) or len(value) > 4096 or re.search(r"[\x00-\x20\x7f\\]", value):
        raise PolicyError("invalid_url")
    try:
        parts = urlsplit(urljoin(base, value) if base else value)
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname or parts.username is not None or parts.password is not None:
            raise ValueError
        host = parts.hostname.rstrip(".").encode("idna").decode("ascii").lower()
        if not re.fullmatch(r"[a-z0-9.:-]+", host) or host.startswith(".") or ".." in host:
            raise ValueError
        if parts.port not in {None, 80 if parts.scheme.lower() == "http" else 443}:
            raise ValueError
        if re.search(r"%(?![a-fA-F0-9]{2})", parts.path):
            raise ValueError
        netloc = f"[{host}]" if ":" in host else host
        clean_path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
        return urlunsplit((parts.scheme.lower(), netloc, clean_path, "", ""))
    except (ValueError, UnicodeError):
        raise PolicyError("invalid_url") from None


def origin(url: str) -> tuple[str, str]:
    parts = urlsplit(normalize_url(url))
    return parts.scheme, parts.netloc


def public_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
        mapped = getattr(address, "ipv4_mapped", None)
        return address.is_global and (mapped is None or mapped.is_global)
    except ValueError:
        return False


async def public_addresses(url: str) -> list[str]:
    parts = urlsplit(normalize_url(url))
    host = parts.hostname
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise PolicyError("non_public_destination")
    try:
        records = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(
            host, 443 if parts.scheme == "https" else 80, type=socket.SOCK_STREAM), 5)
    except (OSError, TimeoutError):
        raise PolicyError("destination_resolution_failed") from None
    addresses = sorted({record[4][0] for record in records})
    if not addresses or not all(public_ip(address) for address in addresses):
        raise PolicyError("non_public_destination")
    return addresses
