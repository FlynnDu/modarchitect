# -*- coding: utf-8 -*-
# @Time    : 2026/11/12 21:47
# @Author  : Codex
# @File    : transport.py
"""限制第三方网络端点、响应预算与重试，并保留准确原文证据。"""

import base64
from collections import OrderedDict
from collections.abc import Callable
import gzip
from hashlib import sha256
from importlib.resources import files
import json
import re
import zlib
from threading import Lock
from time import monotonic, sleep
from urllib.parse import urlsplit

import httpx


SOIL_FILE_BASE = "https://files.isric.org/soilgrids/latest/data"
SOIL_INDEX_LIMIT = 8_000_000
_INDEX_PATH = re.compile(r"https://files\.isric\.org/soilgrids/latest/data/([a-z0-9]+)/\1_(0-5|5-15|15-30|30-60|60-100|100-200)cm_mean\.vrt")
_FILE_CACHE: OrderedDict = OrderedDict()
_FILE_CACHE_LOCK = Lock()


def evidence_body(evidence: dict) -> bytes:
    """还原有界原文，压缩仅用于固定官方索引，保持旧快照证据兼容。"""
    encoded = evidence["body_base64"]
    if not isinstance(encoded, str) or len(encoded) > 2_666_668:
        raise ValueError("Source evidence exceeds its storage budget")
    stored = base64.b64decode(encoded, validate=True)
    if len(stored) > 2_000_000:
        raise ValueError("Source evidence exceeds its storage budget")
    encoding = evidence.get("storage_encoding")
    if encoding == "gzip" and _INDEX_PATH.fullmatch(evidence.get("url", "")):
        import io

        try:
            with gzip.GzipFile(fileobj=io.BytesIO(stored)) as stream:
                raw = stream.read(SOIL_INDEX_LIMIT + 1)
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError("Source evidence compression is invalid") from exc
        if len(raw) > SOIL_INDEX_LIMIT or len(raw) != evidence.get("raw_size"):
            raise ValueError("Source evidence exceeds its index budget")
    elif encoding is None:
        raw = stored
    else:
        raise ValueError("Source evidence encoding is not registered")
    if sha256(raw).hexdigest() != evidence["sha256"]:
        raise ValueError("Source evidence checksum differs")
    return raw


class SourceUnavailable(RuntimeError):
    """固定提供方暂不可访问，错误不包含响应正文或调用凭据。"""


class ProviderSession:
    """一次采集共享有界连接和原文缓存，不能被研究请求修改目标端点。"""

    def __init__(self, transport: httpx.BaseTransport | None = None, *, heartbeat: Callable[[], None] | None = None):
        """允许工程验收替换传输，真实请求保留相同的端点与预算校验。"""
        self.client = httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(30, connect=10),
            follow_redirects=False,
            trust_env=False,
        )
        self.cache: dict[tuple, tuple[bytes, dict]] = {}
        self.deadline = monotonic() + 600
        self.heartbeat = heartbeat
        self.last_renewed = monotonic()
        self.shared_files = transport is None

    def checkpoint(self) -> None:
        """长单项下载定期续租及检查取消，不能等全部付费请求结束才发现失权。"""
        current = monotonic()
        if current >= self.deadline:
            raise SourceUnavailable("Provider acquisition exceeded its time budget")
        if self.heartbeat is not None and current-self.last_renewed >= 30:
            self.heartbeat()
            self.last_renewed = current

    def close(self) -> None:
        """释放客户端连接。"""
        self.client.close()

    def _index_remainder(self, url: str, first: bytes, headers: httpx.Headers) -> bytes:
        """逐段读取较大官方索引，用强ETag锁定同一版本，禁止拼接更新中的文件。"""
        match = re.fullmatch(r"bytes 0-(\d+)/(\d+)", headers.get("Content-Range", ""))
        tag = headers.get("ETag", "")
        if match is None or not tag.startswith('"') or not tag.endswith('"'):
            raise SourceUnavailable("Soil index ranges require a stable strong ETag")
        end, total = map(int, match.groups())
        if not 0 < total <= SOIL_INDEX_LIMIT or end != min(999_999, total-1) or len(first) != end+1:
            raise SourceUnavailable("Soil index range exceeds or differs from its budget")
        raw = bytearray(first)
        while len(raw) < total:
            self.checkpoint()
            start = len(raw)
            stop = min(start+999_999, total-1)
            with self.client.stream("GET", url, headers={"Range": "bytes=%s-%s" % (start, stop), "If-Match": tag, "Accept-Encoding": "identity"}) as response:
                if (response.status_code != 206 or response.headers.get("ETag") != tag
                        or response.headers.get("Content-Range") != "bytes %s-%s/%s" % (start, stop, total)):
                    raise SourceUnavailable("Soil index changed or returned an incorrect range")
                for chunk in response.iter_bytes():
                    self.checkpoint()
                    if len(raw)+len(chunk) > stop+1:
                        raise SourceUnavailable("Soil index response exceeds its range budget")
                    raw.extend(chunk)
                if len(raw) != stop+1:
                    raise SourceUnavailable("Soil index response is incomplete")
        return bytes(raw)

    def get(self, url: str, params: list[tuple[str, str]]) -> tuple[bytes, dict]:
        """仅固定公开 HTTPS 服务；限流/临时错误最多重试一次，保留原文摘要。"""
        parsed = urlsplit(url)
        configuration = json.loads(files("modarchitect.contracts").joinpath("source-provider-settings-v1.json").read_text(encoding="utf-8"))
        allowed = {urlsplit(endpoint).hostname for values in configuration["endpoints"].values() for endpoint in values}
        if (
            parsed.scheme != "https"
            or parsed.hostname not in allowed
            or parsed.query
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Provider endpoint is not registered")
        cache_key = (url, tuple(params))
        self.checkpoint()
        if cache_key in self.cache:
            return self.cache[cache_key]
        is_index = bool(_INDEX_PATH.fullmatch(url)) and not params
        public_file = self.shared_files and url.startswith(SOIL_FILE_BASE + "/") and not params
        if public_file:
            with _FILE_CACHE_LOCK:
                cached = _FILE_CACHE.get(cache_key)
                if cached and monotonic() - cached[0] < 300:
                    _FILE_CACHE.move_to_end(cache_key)
                    return cached[1], dict(cached[2])
        for attempt in range(2):
            self.checkpoint()
            try:
                headers = {"Range": "bytes=0-999999", "Accept-Encoding": "identity"} if is_index else {}
                with self.client.stream("GET", url, params=params, headers=headers) as response:
                    if response.status_code in {429, 502, 503, 504} and attempt == 0:
                        retry = response.headers.get("Retry-After", "1")
                        if not retry.isdigit() or int(retry) > 3:
                            raise SourceUnavailable(
                                "Provider retry delay exceeds the acquisition budget"
                            )
                        sleep(int(retry))
                        continue
                    if response.status_code != 200 and not (is_index and response.status_code == 206):
                        raise SourceUnavailable(
                            "Provider request failed with HTTP %s"
                            % response.status_code
                        )
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        self.checkpoint()
                        if len(raw) + len(chunk) > (SOIL_INDEX_LIMIT if is_index else 2_000_000):
                            raise SourceUnavailable(
                                "Provider response exceeds its resource budget"
                            )
                        raw.extend(chunk)
                    body = bytes(raw)
                    if is_index and response.status_code == 206:
                        body = self._index_remainder(url, body, response.headers)
                    stored = gzip.compress(body, mtime=0) if is_index else body
                    if len(stored) > 2_000_000:
                        raise SourceUnavailable("Provider evidence exceeds its storage budget")
                    evidence = {
                        "url": url,
                        "parameters": [[k, v] for k, v in params if k != "apikey"],
                        "sha256": sha256(body).hexdigest(),
                        "body_base64": base64.b64encode(stored).decode("ascii"),
                        "content_type": response.headers.get("Content-Type", ""),
                    }
                    if is_index:
                        evidence.update(storage_encoding="gzip", raw_size=len(body))
                    if public_file:
                        with _FILE_CACHE_LOCK:
                            _FILE_CACHE[cache_key] = (monotonic(), body, dict(evidence))
                            _FILE_CACHE.move_to_end(cache_key)
                            while len(_FILE_CACHE) > 8 or sum(len(v[1]) + len(v[2]["body_base64"]) for v in _FILE_CACHE.values()) > 32_000_000:
                                _FILE_CACHE.popitem(last=False)
                    self.cache[cache_key] = (body, evidence)
                    return body, evidence
            except httpx.HTTPError as exc:
                if attempt:
                    raise SourceUnavailable(
                        "Provider transport is unavailable"
                    ) from exc
        raise SourceUnavailable("Provider transport is unavailable")
