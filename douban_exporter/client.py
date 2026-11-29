from __future__ import annotations

import re
import time
from typing import Optional
from urllib.parse import parse_qs, quote, urljoin, urlparse

import requests
from requests import Response

from .errors import AccessBlockedError, CookieInvalidError, ExporterError
from .models import DoubanIdentity
from .parser import ParsedCollectionPage, parse_collection_page, parse_identity


ACCOUNT_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
ALLOWED_HOSTS = {"www.douban.com", "movie.douban.com", "accounts.douban.com"}
BLOCK_PAGE_MARKERS = (
    "检测到有异常请求",
    "有异常请求从你的 IP 发出",
    "请输入验证码",
    "captcha",
)
LOGIN_PAGE_MARKERS = ("登录豆瓣", "账号登录", "手机验证码登录")


class DoubanClient:
    PROFILE_URL = "https://www.douban.com/mine/"

    def __init__(
        self,
        cookie: str,
        request_interval: float = 5.0,
        timeout: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        self._cookie = normalize_cookie(cookie)
        self._request_interval = max(5.0, request_interval)
        self._timeout = timeout
        self._max_retries = max_retries
        self._last_request_started: Optional[float] = None
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Cookie": self._cookie,
                "User-Agent": "douban-exporter/0.1 (personal data export)",
            }
        )

    def close(self) -> None:
        self._session.close()
        self._session.headers.pop("Cookie", None)
        self._cookie = ""

    def resolve_identity(self) -> DoubanIdentity:
        response = self._get(self.PROFILE_URL)
        self._ensure_not_login_page(response)
        return parse_identity(response.text, response.url)

    def collection_url(self, user_id: str) -> str:
        if ACCOUNT_ID_PATTERN.fullmatch(user_id) is None:
            raise ExporterError("豆瓣账号 ID 格式不正确")
        encoded_user_id = quote(user_id, safe="")
        return (
            f"https://movie.douban.com/people/{encoded_user_id}/collect"
            "?start=0&sort=time&rating=all&filter=all&mode=grid"
        )

    def fetch_collection_page(self, url: str, user_id: str) -> ParsedCollectionPage:
        self._validate_collection_url(url, user_id)
        response = self._get(url)
        self._ensure_not_login_page(response)
        page = parse_collection_page(response.text, response.url)
        if page.next_url is not None:
            self._validate_collection_url(page.next_url, user_id)
        return page

    def _get(self, url: str) -> Response:
        current_url = url
        redirects = 0

        while True:
            self._validate_url(current_url)
            response = self._request_with_retries(current_url)

            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    raise ExporterError("豆瓣返回了缺少 Location 的跳转响应")
                redirects += 1
                if redirects > 5:
                    raise ExporterError("豆瓣页面跳转次数过多")
                current_url = urljoin(current_url, location)
                continue

            response.url = current_url
            self._raise_for_status(response)
            self._ensure_not_block_page(response)
            return response

    def _request_with_retries(self, url: str) -> Response:
        for attempt in range(self._max_retries + 1):
            self._wait_for_request_slot()
            try:
                response = self._session.get(
                    url,
                    allow_redirects=False,
                    timeout=self._timeout,
                )
            except requests.RequestException as exc:
                if attempt >= self._max_retries:
                    raise ExporterError(f"请求豆瓣失败：{exc.__class__.__name__}") from exc
                self._backoff(attempt)
                continue

            if response.status_code >= 500 and attempt < self._max_retries:
                self._backoff(attempt)
                continue
            return response

        raise ExporterError("请求豆瓣失败")

    def _wait_for_request_slot(self) -> None:
        if self._last_request_started is not None:
            elapsed = time.monotonic() - self._last_request_started
            remaining = self._request_interval - elapsed
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_started = time.monotonic()

    @staticmethod
    def _backoff(attempt: int) -> None:
        time.sleep(5.0 * (2**attempt))

    @staticmethod
    def _raise_for_status(response: Response) -> None:
        if response.status_code in (403, 418, 429):
            raise AccessBlockedError(
                f"豆瓣拒绝了请求（HTTP {response.status_code}），已停止导出，请稍后再试"
            )
        if response.status_code == 404:
            raise ExporterError("豆瓣页面不存在，请确认账号仍然有效")
        if response.status_code >= 400:
            raise ExporterError(f"豆瓣请求失败（HTTP {response.status_code}）")

    @staticmethod
    def _ensure_not_block_page(response: Response) -> None:
        lowered = response.text.lower()
        if any(marker.lower() in lowered for marker in BLOCK_PAGE_MARKERS):
            raise AccessBlockedError("豆瓣返回了异常请求或验证码页面，已停止导出")

    @staticmethod
    def _ensure_not_login_page(response: Response) -> None:
        host = (urlparse(response.url).hostname or "").lower()
        text = response.text
        if host == "accounts.douban.com" or (
            any(marker in text for marker in LOGIN_PAGE_MARKERS)
            and "/people/" not in response.url
        ):
            raise CookieInvalidError("Cookie 已失效或未登录豆瓣，请重新获取 Cookie")

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in ALLOWED_HOSTS:
            raise ExporterError("拒绝访问非预期地址，Cookie 只允许发送给豆瓣指定域名")
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            raise ExporterError("豆瓣请求地址不能包含用户信息或自定义端口")

    @classmethod
    def _validate_collection_url(cls, url: str, user_id: str) -> None:
        cls._validate_url(url)
        parsed = urlparse(url)
        expected_path = f"/people/{user_id}/collect"
        if parsed.hostname != "movie.douban.com" or parsed.path.rstrip("/") != expected_path:
            raise ExporterError("豆瓣分页地址不符合预期，已停止导出")
        start_values = parse_qs(parsed.query).get("start", ["0"])
        if len(start_values) != 1 or not start_values[0].isdigit():
            raise ExporterError("豆瓣分页参数不符合预期，已停止导出")


def normalize_cookie(cookie: str) -> str:
    value = cookie.strip()
    if value.lower().startswith("cookie:"):
        value = value.split(":", 1)[1].strip()
    if not value or "=" not in value:
        raise CookieInvalidError("Cookie 不能为空，且必须是完整的请求 Cookie 值")
    if any(character in value for character in ("\r", "\n", "\x00")):
        raise CookieInvalidError("Cookie 不能包含换行符或控制字符")
    if len(value) > 65536:
        raise CookieInvalidError("Cookie 长度异常")
    return value
