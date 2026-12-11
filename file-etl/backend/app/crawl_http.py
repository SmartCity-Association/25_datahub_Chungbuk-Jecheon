"""GET-only, DNS-pinned public HTTP transport for file collection.

No environment proxies, cookies, credentials, JavaScript, or remote content execution.
Every redirect receives a fresh public-IP validation; connections use that exact IP.
"""
import fnmatch
import hashlib
import http.client
import ipaddress
import os
import socket
import ssl
import threading
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from email.message import Message
from email.header import decode_header, make_header
from email.utils import collapse_rfc2231_value
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from protego import Protego

from .config import MAX_UPLOAD_BYTES

USER_AGENT = "ChungbukETL/1.0"
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 30
HEADER_TIMEOUT = 45
HTML_LIMIT = 2 * 1024 * 1024
ROBOTS_LIMIT = 512 * 1024
DOWNLOAD_SECONDS = int(os.getenv("CRAWL_DOWNLOAD_SECONDS", "1800"))
FILE_EXTENSIONS = {".csv", ".tsv", ".txt", ".xls", ".xlsx", ".zip", ".geojson", ".json"}


class FetchError(ValueError):
    pass


@dataclass(frozen=True)
class Target:
    url: str
    scheme: str
    host: str
    port: int
    path: str
    addresses: tuple


def validate_public_url(url: str) -> Target:
    if not isinstance(url, str) or len(url) > 8000 or any(ord(char) < 32 or ord(char) == 127 for char in url) or "\\" in url:
        raise FetchError("올바르지 않은 수집 URL입니다.")
    try:
        parsed = urlsplit(url.strip())
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError()
        host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        if not host or "%" in host:
            raise ValueError()
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        if port not in {80, 443}:
            raise FetchError("수집은 공개 HTTP/HTTPS 표준 포트(80, 443)만 지원합니다.")
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, FetchError):
            raise
        raise FetchError("사용자정보 없는 공개 http:// 또는 https:// URL을 입력하세요.") from exc
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise FetchError("수집 URL의 호스트를 확인할 수 없습니다.") from exc
    verified = []
    for family, socktype, protocol, canonical, address in addresses:
        ip = ipaddress.ip_address(address[0])
        nat64_private = isinstance(ip, ipaddress.IPv6Address) and ip in ipaddress.IPv6Network("64:ff9b::/96") and not ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF).is_global
        if not ip.is_global or ip.is_multicast or ip.is_unspecified or getattr(ip, "is_site_local", False) or nat64_private or (getattr(ip, "ipv4_mapped", None) and not ip.ipv4_mapped.is_global):
            raise FetchError("내부망·루프백·링크로컬·예약 주소는 수집할 수 없습니다.")
        if family not in {socket.AF_INET, socket.AF_INET6}:
            raise FetchError("지원하지 않는 네트워크 주소입니다.")
        if (family, address) not in verified:
            verified.append((family, address))
    if not verified:
        raise FetchError("사용 가능한 공개 IP가 없습니다.")
    scheme = parsed.scheme.lower()
    authority = f"[{host}]" if ":" in host else host
    if port != (443 if scheme == "https" else 80):
        authority += f":{port}"
    path = quote(parsed.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(parsed.query, safe="%:@!$&'()*+,;=/?-._~")
    canonical_url = urlunsplit((scheme, authority, path, query, ""))
    return Target(canonical_url, scheme, host, port, path + ("?" + query if query else ""), tuple(verified))


class PinnedConnection(http.client.HTTPConnection):
    def __init__(self, target: Target):
        super().__init__(target.host, target.port, timeout=READ_TIMEOUT)
        self.target = target
        self.transport_socket = None
        self.deadline_timer = None
        self.deadline_expired = threading.Event()

    def abort(self):
        self.deadline_expired.set()
        if self.transport_socket is not None:
            try:
                self.transport_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def arm_deadline(self, seconds):
        if self.deadline_timer:
            self.deadline_timer.cancel()
        if self.deadline_expired.is_set():
            raise FetchError("원격 서버 응답 제한 시간을 초과했습니다.")
        self.deadline_timer = threading.Timer(seconds, self.abort)
        self.deadline_timer.daemon = True
        self.deadline_timer.start()

    def finish(self):
        if self.deadline_timer:
            self.deadline_timer.cancel()
        self.close()

    def connect(self):
        last_error = None
        for family, address in self.target.addresses:
            sock = socket.socket(family, socket.SOCK_STREAM)
            self.transport_socket = sock
            sock.settimeout(CONNECT_TIMEOUT)
            try:
                if self.deadline_expired.is_set():
                    raise FetchError("원격 서버 연결 제한 시간을 초과했습니다.")
                # Do not call create_connection(host): that would resolve DNS again.
                sock.connect(address)
                sock.settimeout(READ_TIMEOUT)
                if self.target.scheme == "https":
                    sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.target.host, do_handshake_on_connect=False)
                    self.transport_socket = sock
                    sock.do_handshake()
                self.sock = sock
                return
            except OSError as exc:
                last_error = exc
                sock.close()
        raise FetchError("공개 파일 서버에 연결하지 못했습니다.") from last_error


def read_bounded(response, maximum):
    raw_length = response.getheader("Content-Length")
    if raw_length:
        try:
            if int(raw_length) < 0 or int(raw_length) > maximum:
                raise FetchError("응답 크기가 수집 한도를 초과했습니다.")
        except ValueError as exc:
            if isinstance(exc, FetchError):
                raise
            raise FetchError("응답 Content-Length가 올바르지 않습니다.") from exc
    chunks, size = [], 0
    deadline = time.monotonic() + 60
    while True:
        if time.monotonic() > deadline:
            raise FetchError("페이지 또는 robots.txt 응답 제한 시간을 초과했습니다.")
        content = response.read1(min(65536, maximum + 1 - size))
        if not content:
            break
        chunks.append(content)
        size += len(content)
        if size > maximum:
            raise FetchError("응답 크기가 수집 한도를 초과했습니다.")
    if raw_length is not None and size != int(raw_length):
        raise FetchError("페이지 또는 robots.txt가 전송 도중 잘렸습니다.")
    return b"".join(chunks)


class SafeFetcher:
    def __init__(self, stop_event=None):
        self.stop_event = stop_event
        self.robots = {}
        self.last_request = {}

    def check_stop(self):
        if self.stop_event and self.stop_event.is_set():
            raise FetchError("서버 종료로 수집이 중단되었습니다. 다시 실행하세요.")

    def _request(self, target, headers):
        connection = PinnedConnection(target)
        try:
            connection.arm_deadline(HEADER_TIMEOUT)
            request_headers = {"User-Agent": USER_AGENT, "Accept": "*/*", "Accept-Encoding": "identity", "Connection": "close"}
            # Only conditional cache validators generated from past responses are forwarded.
            request_headers.update({key: value for key, value in headers.items() if key in {"If-None-Match", "If-Modified-Since"} and value and "\r" not in value and "\n" not in value})
            connection.request("GET", target.path, headers=request_headers)
            response = connection.getresponse()
            if connection.deadline_expired.is_set():
                response.close()
                raise FetchError("원격 서버 응답 헤더 제한 시간을 초과했습니다.")
            return connection, response
        except (OSError, http.client.HTTPException, FetchError) as exc:
            connection.finish()
            raise FetchError("파일 서버 응답을 받지 못했습니다.") from exc

    @contextmanager
    def open(self, url, headers=None, *, respect_robots=True, body_timeout=DOWNLOAD_SECONDS, allowed_origin=None):
        headers = headers or {}
        current = url
        for redirect in range(6):
            self.check_stop()
            target = validate_public_url(current)
            if allowed_origin is not None and (target.scheme, target.host, target.port) != allowed_origin:
                raise FetchError("상세 페이지가 수집 목록과 다른 출처로 이동하여 접근하지 않았습니다.")
            if respect_robots:
                self.check_robots(target)
            connection, response = self._request(target, headers)
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                response.close()
                connection.finish()
                if not location or redirect == 5:
                    raise FetchError("리다이렉트가 너무 많거나 Location이 없습니다.")
                current = urljoin(target.url, location)
                # Do not disclose a validator to a different resource/origin.
                headers = {}
                continue
            try:
                connection.arm_deadline(body_timeout)
                encoding = (response.getheader("Content-Encoding") or "identity").lower()
                if encoding != "identity":
                    raise FetchError("압축 전송 응답은 지원하지 않습니다. identity 응답이 필요합니다.")
                yield response, target.url
            finally:
                response.close()
                connection.finish()
            return
        raise FetchError("리다이렉트 한도를 초과했습니다.")

    def check_robots(self, target):
        parsed = urlsplit(target.url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self.robots:
            robots_url = origin + "/robots.txt"
            with self.open(robots_url, respect_robots=False, body_timeout=60) as (response, final_url):
                if response.status in {404, 410}:
                    parser = None
                elif response.status in {401, 403}:
                    raise FetchError("robots.txt 접근 거부로 수집을 진행할 수 없습니다.")
                elif response.status != 200:
                    raise FetchError(f"robots.txt 확인 실패(HTTP {response.status}).")
                else:
                    content = read_bounded(response, ROBOTS_LIMIT)
                    parser = Protego.parse(content.decode("utf-8-sig", errors="replace"))
            self.robots[origin] = parser
        parser = self.robots[origin]
        if parser and not parser.can_fetch(target.url, USER_AGENT):
            raise FetchError("robots.txt에서 이 경로의 자동 수집을 허용하지 않습니다.")
        delay = parser.crawl_delay(USER_AGENT) if parser else None
        rate = parser.request_rate(USER_AGENT) if parser else None
        if rate and rate.requests:
            delay = max(delay or 0, rate.seconds / rate.requests)
        delay = max(0.25, delay or 0)
        if delay > 60:
            raise FetchError("robots.txt의 요청 간격이 60초를 초과합니다. 수동 파일 업로드를 사용하세요.")
        remaining = delay - (time.monotonic() - self.last_request.get(origin, 0))
        if remaining > 0:
            if self.stop_event:
                self.stop_event.wait(remaining)
                self.check_stop()
            else:
                time.sleep(remaining)
        self.last_request[origin] = time.monotonic()


def attachment_filename(disposition):
    provided = disposition.get_filename()
    # RFC 5987/2231 filename* takes precedence over its ASCII fallback.
    extended = [value for name, value in disposition.get_params(header="Content-Disposition", failobj=[])
                if name.lower() == "filename" and isinstance(value, tuple)]
    try:
        if extended:
            provided = collapse_rfc2231_value(extended[0], errors="strict")
        if provided:
            provided = str(make_header(decode_header(provided)))
    except (LookupError, UnicodeError) as exc:
        raise FetchError("다운로드 파일명을 해석할 수 없습니다.") from exc
    if provided:
        # http.client decodes HTTP header bytes as Latin-1. Some Korean sites
        # send a raw UTF-8 filename instead of filename*. Repair only a complete,
        # strict UTF-8 round-trip that restores Hangul, before C1 bytes are lost.
        try:
            decoded = provided.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
        else:
            if any("가" <= char <= "힣" for char in decoded):
                provided = decoded
    return provided


def download_filename(response, url):
    disposition = Message()
    disposition["Content-Disposition"] = response.getheader("Content-Disposition") or ""
    attachment = disposition.get_content_disposition() == "attachment"
    provided = attachment_filename(disposition) if attachment else None
    filename = provided or unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    filename = "".join(char for char in filename if unicodedata.category(char) not in {"Cc", "Cf"}).strip(" .")
    extension = Path(filename).suffix.lower()
    if extension not in FILE_EXTENSIONS:
        raise FetchError("파일 확장자 또는 attachment 파일명에서 지원 형식을 확인할 수 없습니다.")
    content_type = (response.getheader("Content-Type") or "").split(";", 1)[0].lower().strip()
    if content_type in {"text/html", "application/xhtml+xml"}:
        raise FetchError("파일 대신 HTML 페이지가 반환되었습니다. 페이지 링크 수집을 설정하세요.")
    if extension == ".json" and not (attachment and provided):
        raise FetchError("일반 JSON API 응답은 수집하지 않습니다. JSON은 attachment 파일만 지원합니다.")
    if content_type in {"application/json", "application/problem+json"} and extension not in {".json", ".geojson"}:
        raise FetchError("파일 대신 JSON API 응답이 반환되었습니다.")
    if len(filename) > 240:
        filename = filename[:240 - len(extension)] + extension
    return filename


def stream_download(fetcher, response, destination, maximum=MAX_UPLOAD_BYTES):
    length = response.getheader("Content-Length")
    try:
        expected = int(length) if length is not None else None
    except ValueError as exc:
        raise FetchError("응답 Content-Length가 올바르지 않습니다.") from exc
    if expected is not None and (expected < 0 or expected > maximum):
        raise FetchError("파일 크기가 업로드 한도를 초과했습니다.")
    digest, size = hashlib.sha256(), 0
    deadline = time.monotonic() + DOWNLOAD_SECONDS
    try:
        with destination.open("xb") as output:
            while True:
                fetcher.check_stop()
                if time.monotonic() > deadline:
                    raise FetchError("다운로드 제한 시간을 초과했습니다.")
                chunk = response.read1(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > maximum:
                    raise FetchError("파일 크기가 업로드 한도를 초과했습니다.")
                digest.update(chunk)
                output.write(chunk)
        if size == 0:
            raise FetchError("빈 파일은 수집하지 않습니다.")
        if expected is not None and size != expected:
            raise FetchError("파일 전송이 완료되기 전에 연결이 종료되었습니다.")
        return size, digest.hexdigest()
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def filename_matches(filename, pattern):
    return fnmatch.fnmatchcase(filename.lower(), pattern.lower())
