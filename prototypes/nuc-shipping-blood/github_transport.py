"""Bounded HTTP transport for the unswitched Blood adapters."""
from http.client import HTTPException
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class HttpStatus(ValueError):
    def __init__(self, status, headers):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.headers = headers


class ResponseLimit(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def loopback_override(name, default):
    override = os.environ.get(name)
    if not override:
        return default
    parts = urlsplit(override)
    if (parts.scheme != "http" or parts.hostname not in {"127.0.0.1", "::1"} or not parts.port
            or parts.username or parts.password or parts.query or parts.fragment or parts.path not in {"", "/"}):
        raise ValueError("Test HTTP override must be a loopback origin")
    return override.rstrip("/")


def http_response(url, token, *, payload=None, timeout=30, limit=8_000_000, user_agent="dotfiles-nuc-blood/1.0"):
    """Keep credentials in HTTP headers; never emit response bodies in errors."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": user_agent, "Content-Type": "application/json"}
    if token is not None:
        if not token or "\r" in token or "\n" in token:
            raise ValueError("HTTP authorization unavailable")
        headers["Authorization"] = "Bearer " + token
    request = Request(url, data=payload, headers=headers)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    deadline = time.monotonic() + timeout
    try:
        with opener.open(request, timeout=timeout) as response:
            body = bytearray()
            while time.monotonic() < deadline:
                chunk = response.read1(min(65536, limit + 1 - len(body)))
                if time.monotonic() >= deadline:
                    break
                if not chunk:
                    declared = response.headers.get("Content-Length")
                    if declared is not None and (not declared.isdecimal() or int(declared) != len(body)):
                        raise ValueError("HTTP response incomplete")
                    return response.status, response.headers, bytes(body)
                body.extend(chunk)
                if len(body) > limit:
                    raise ResponseLimit("HTTP response exceeds evidence limit")
            raise ValueError("HTTP response timed out")
    except HTTPError as error:
        with error:
            raise HttpStatus(error.code, error.headers) from None
    except (URLError, OSError, HTTPException, UnicodeError):
        raise ValueError("HTTP response unavailable") from None


def decode_http_json(body):
    try:
        return json.loads(body)
    except (ValueError, UnicodeError):
        raise ValueError("Invalid HTTP JSON evidence") from None


class GitHubTransport:
    """Use the repository's token environment; test overrides are loopback only."""

    def __init__(self):
        self.base = loopback_override("NUC_TEST_GITHUB_API", "https://api.github.com")
        self.token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""

    def claim_time(self):
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def raw(self, endpoint, payload=None, *, limit=8_000_000, timeout=30):
        if endpoint.startswith(("/", "//")) or "#" in endpoint:
            raise ValueError("Invalid GitHub API endpoint")
        data = json.dumps(payload).encode() if payload is not None else None
        return http_response(f"{self.base}/{endpoint}", self.token, payload=data, limit=limit, timeout=timeout)

    def json(self, endpoint, payload=None, *, timeout=30):
        _, _, body = self.raw(endpoint, payload, timeout=timeout)
        return decode_http_json(body) if body.strip() else None

    def shipping_pages(self, endpoint):
        pages = []
        seen = set()
        for _ in range(100):
            if endpoint in seen:
                break
            seen.add(endpoint)
            _, headers, body = self.raw(endpoint)
            pages.append(decode_http_json(body))
            link = re.search(r'<([^>]+)>;\s*rel="next"', headers.get("Link", ""))
            if not link:
                return pages
            next_url = link[1]
            if not next_url.startswith(self.base + "/repos/edmundmiller/dotfiles/actions/workflows/deploy-nuc.yml/runs?"):
                break
            endpoint = next_url[len(self.base) + 1:]
        raise ValueError("Incomplete deployment run pagination")

    def call(self, method, endpoint, payload=None):
        if method == "POST":
            try:
                self.json(endpoint, payload)
            except ValueError:
                raise ValueError("Dispatch outcome unknown; do not replay or race recovery") from None
            return None
        if endpoint == "user":
            return self.json(endpoint)["login"]
        if endpoint.endswith("/git/ref/heads/main"):
            return self.json(endpoint)["object"]["sha"]
        return self.shipping_pages(endpoint)
