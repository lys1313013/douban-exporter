from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from .errors import PageParseError
from .models import DoubanIdentity, MovieRecord


SUBJECT_ID_PATTERN = re.compile(r"/subject/(\d+)(?:/|$)")
PEOPLE_ID_PATTERN = re.compile(r"/people/([A-Za-z0-9._-]{1,128})(?:/|$)")
DATE_PATTERN = re.compile(r"\b(\d{4}-\d{1,2}-\d{1,2})\b")
RATING_CLASS_PATTERN = re.compile(r"^rating([1-5])-t$")
TOTAL_PATTERN = re.compile(r"/\s*([\d,]+)")


@dataclass(frozen=True)
class ParsedCollectionPage:
    records: List[MovieRecord]
    next_url: Optional[str]
    total: Optional[int]


def parse_identity(html: str, final_url: str) -> DoubanIdentity:
    user_id_match = PEOPLE_ID_PATTERN.search(final_url)
    soup = BeautifulSoup(html, "html.parser")

    if user_id_match is None:
        own_link = soup.select_one(
            "#db-global-nav .nav-user-account a[href*='/people/'], "
            ".nav-user-account a[href*='/people/'], "
            "#db-usr-profile a[href*='/people/']"
        )
        if own_link is not None:
            user_id_match = PEOPLE_ID_PATTERN.search(str(own_link.get("href") or ""))

    if user_id_match is None:
        raise PageParseError("无法从豆瓣个人主页识别账号 ID")

    nickname = ""
    heading = soup.select_one("#db-usr-profile h1, .info h1")
    if heading is not None:
        nickname = heading.get_text(" ", strip=True)

    if not nickname:
        open_graph_title = soup.select_one("meta[property='og:title']")
        if open_graph_title is not None:
            nickname = str(open_graph_title.get("content") or "").strip()

    if not nickname and soup.title is not None:
        nickname = soup.title.get_text(" ", strip=True)

    nickname = _normalize_nickname(nickname) or user_id_match.group(1)
    return DoubanIdentity(user_id=user_id_match.group(1), nickname=nickname)


def parse_collection_page(html: str, page_url: str) -> ParsedCollectionPage:
    soup = BeautifulSoup(html, "html.parser")
    records: List[MovieRecord] = []

    for item in soup.select(".item"):
        record = _parse_item(item)
        if record is not None:
            records.append(record)

    total = _parse_total(soup)
    next_url = _parse_next_url(soup, page_url)

    if not records and next_url is not None:
        raise PageParseError("收藏页面存在下一页，但当前页没有解析到任何观影记录")

    if not records and not _looks_like_empty_collection(soup):
        if _looks_like_private_collection(soup):
            raise PageParseError("当前账号的“看过”记录不可访问，请检查 Cookie 和隐私设置")
        if total not in (None, 0):
            raise PageParseError("豆瓣页面包含记录数量，但页面结构无法识别")
        raise PageParseError("页面中没有识别到观影记录，也没有识别到空列表提示")

    return ParsedCollectionPage(records=records, next_url=next_url, total=total)


def _parse_item(item: Tag) -> Optional[MovieRecord]:
    title_link = item.select_one(".title a[href*='/subject/'], a[href*='/subject/']")
    if title_link is None:
        return None

    raw_url = str(title_link.get("href") or "")
    subject_match = SUBJECT_ID_PATTERN.search(raw_url)
    if subject_match is None:
        return None

    subject_id = subject_match.group(1)
    # 豆瓣可能把原文片名放在链接的 em 中，而海报 alt 使用当前中文展示名。
    # 导出给中文用户阅读时优先采用海报名称。
    image = item.select_one("img[alt]")
    title = str(image.get("alt") or "").strip() if image is not None else ""
    if not title:
        title_node = title_link.select_one("em")
        title = title_node.get_text(" ", strip=True) if title_node is not None else ""
    if not title:
        title = _primary_title(title_link.get_text(" ", strip=True))

    intro_nodes = item.select(".intro")
    intro_text = " ".join(node.get_text(" ", strip=True) for node in intro_nodes)
    director = _extract_director(intro_nodes)
    item_text = item.get_text(" ", strip=True)

    rating = _extract_rating(item)
    marked_date = _extract_marked_date(item)
    remark_node = item.select_one(".comment")
    remark = remark_node.get_text(" ", strip=True) if remark_node is not None else ""

    record = MovieRecord(
        douban_subject_id=subject_id,
        title=title[:255].strip(),
        type=_infer_type(intro_text + " " + item_text),
        director=director[:100].strip(),
        url=f"https://movie.douban.com/subject/{subject_id}/",
        status="completed",
        marked_date=marked_date,
        rating=rating,
        remark=remark[:1000].strip(),
    )
    error = record.validation_error()
    if error is not None:
        raise PageParseError(f"豆瓣条目 {subject_id} 数据不合法：{error}")
    return record


def _extract_rating(item: Tag) -> Optional[int]:
    for node in item.select("span[class]"):
        for class_name in node.get("class") or []:
            match = RATING_CLASS_PATTERN.match(str(class_name))
            if match is not None:
                return int(match.group(1))
    return None


def _extract_marked_date(item: Tag) -> Optional[date]:
    date_node = item.select_one(".date")
    if date_node is None:
        return None
    match = DATE_PATTERN.search(date_node.get_text(" ", strip=True))
    if match is None:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _extract_director(intro_nodes: List[Tag]) -> str:
    if not intro_nodes:
        return ""

    raw = intro_nodes[0].get_text(" ", strip=True)
    raw = re.sub(r"^(导演|主演)\s*[:：]\s*", "", raw)
    first_value = raw.split("/", 1)[0].strip()
    if re.fullmatch(r"\d{4}(?:-\d{2}-\d{2})?", first_value):
        return ""
    return first_value


def _infer_type(text: str) -> str:
    if re.search(r"\bTV\b|电视剧|剧集|迷你剧|\d+\s*集", text, re.IGNORECASE):
        return "series"
    return "movie"


def _parse_total(soup: BeautifulSoup) -> Optional[int]:
    subject_num = soup.select_one(".subject-num")
    if subject_num is None:
        return None
    match = TOTAL_PATTERN.search(subject_num.get_text(" ", strip=True))
    if match is None:
        return None
    return int(match.group(1).replace(",", ""))


def _parse_next_url(soup: BeautifulSoup, page_url: str) -> Optional[str]:
    next_link = soup.select_one(".paginator .next a[href], span.next a[href]")
    if next_link is None:
        return None
    href = str(next_link.get("href") or "").strip()
    return urljoin(page_url, href) if href else None


def _looks_like_empty_collection(soup: BeautifulSoup) -> bool:
    text = soup.get_text(" ", strip=True)
    return any(marker in text for marker in ("还没有看过", "没有看过", "0部", "0 部"))


def _looks_like_private_collection(soup: BeautifulSoup) -> bool:
    text = soup.get_text(" ", strip=True)
    return any(marker in text for marker in ("仅自己可见", "没有权限访问", "隐私设置"))


def _primary_title(value: str) -> str:
    return value.split("/", 1)[0].strip()


def _normalize_nickname(value: str) -> str:
    result = value.strip()
    for suffix in (" - 豆瓣", "的个人主页", "看过的电影"):
        if result.endswith(suffix):
            result = result[: -len(suffix)].strip()
    return result
