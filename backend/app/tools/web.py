from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _clean_ddg_url(href: str) -> str:
    if "uddg=" in href:
        parsed = urlparse(href)
        qs = parse_qs(parsed.query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
    return href


async def web_search(args: dict[str, Any], _workspace_dir: str) -> str:
    query = str(args.get("query", "")).strip()
    if not query:
        return "Error: 'query' is required."
    max_results = max(1, min(int(args.get("max_results", 5)), 10))

    try:
        async with httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query},
            )
            resp.raise_for_status()
    except Exception as exc:
        return f"Error performing web search: {exc}"

    soup = BeautifulSoup(resp.text, "html.parser")
    results: list[str] = []
    for item in soup.select(".result"):
        link = item.select_one(".result__a")
        snippet = item.select_one(".result__snippet")
        if not link:
            continue
        title = link.get_text(" ", strip=True)
        url = _clean_ddg_url(str(link.get("href", "")))
        desc = snippet.get_text(" ", strip=True) if snippet else ""
        results.append(f"{len(results) + 1}. {title}\n   URL: {url}\n   {desc}")
        if len(results) >= max_results:
            break

    if not results:
        return f"No web search results found for '{query}'."
    return "\n\n".join(results)


async def fetch_url(args: dict[str, Any], _workspace_dir: str) -> str:
    url = str(args.get("url", "")).strip()
    if not url:
        return "Error: 'url' is required."
    if not url.startswith(("http://", "https://")):
        return "Error: URL must start with http:// or https://"
    max_chars = max(500, min(int(args.get("max_chars", 12000)), 30000))

    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as exc:
        return f"Error fetching URL: {exc}"

    content_type = resp.headers.get("content-type", "")
    if "html" in content_type.lower():
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else url
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()
        lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
        body = "\n".join(lines)
        text = f"Title: {title}\nURL: {url}\n\n{body}"
    else:
        text = f"URL: {url}\n\n{resp.text}"

    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n... [truncated {len(text) - max_chars} chars]"
    return text
