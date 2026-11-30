import base64
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone


def resolve_article_url(rss_link: str, clean_title: str) -> str:
    """Google News RSS 링크에서 실제 언론사 원문 URL을 추출하고, 실패 시 안전하게 네이버 해당 기사 검색으로 연결"""
    fallback_url = f"https://search.naver.com/search.naver?where=news&query={urllib.parse.quote(clean_title)}&sort=0"
    if not rss_link:
        return fallback_url

    # 1. Base64 토큰 디코딩으로 실제 언론사 URL 추출 시도
    match = re.search(r"/articles/([A-Za-z0-9\-_]+)", rss_link)
    if match:
        token = match.group(1)
        padded = token + "=" * ((4 - len(token) % 4) % 4)
        try:
            raw = base64.urlsafe_b64decode(padded.encode("ascii"))
            urls = re.findall(r"https?://[^\x00-\x1f\x7f\"'<>\\\s]+", raw.decode("latin1", errors="ignore"))
            for u in urls:
                if "news.google.com" not in u and "google.com" not in u and "gstatic.com" not in u:
                    return u
        except Exception:
            pass

    # 2. HTTP 리다이렉트 추적 시도
    try:
        req = urllib.request.Request(
            rss_link,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            final_url = resp.geturl()
            if final_url and "news.google.com" not in final_url:
                return final_url
    except Exception:
        pass

    # 3. Google News 중간 페이지 오류 방지를 위한 안전 링크 반환
    return fallback_url


def main():
    # '해군' 키워드 한국어 뉴스 RSS (관련도/이슈화 순 상위 4개)
    rss_url = "https://news.google.com/rss/search?q=%ED%95%B4%EA%B5%B0&hl=ko&gl=KR&ceid=KR:ko"
    req = urllib.request.Request(
        rss_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()

    root = ET.fromstring(xml_bytes)
    items = root.findall("./channel/item")[:4]

    kst = timezone(timedelta(hours=9))
    now_kst = datetime.now(kst)
    today_str = now_kst.strftime("%Y.%m.%d")

    result = []
    for item in items:
        raw_title = (item.findtext("title") or "해군 관련 주요 보도").strip()
        raw_link = (item.findtext("link") or "").strip()
        raw_pub_date = (item.findtext("pubDate") or "").strip()
        source = (item.findtext("source") or "주요 언론사").strip()

        # 제목 뒤 ' - 언론사명' 제거
        clean_title = re.sub(r"\s+-\s+[^-]+$", "", raw_title).strip()
        article_url = resolve_article_url(raw_link, clean_title)

        date_str = today_str
        if raw_pub_date:
            try:
                dt = datetime.strptime(raw_pub_date, "%a, %d %b %Y %H:%M:%S %Z").replace(
                    tzinfo=timezone.utc
                ).astimezone(kst)
                date_str = dt.strftime("%Y.%m.%d %H:%M")
            except ValueError:
                pass

        result.append(
            {
                "meta": f"{source} · {date_str}",
                "title": clean_title,
                "link": article_url,
                "summary": f"{source} 보도 기사입니다. 카드를 클릭하면 해당 기사 원문으로 이동합니다.",
            }
        )

    if result:
        with open("news.json", "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"[{now_kst.strftime('%Y-%m-%d %H:%M:%S')}] Updated {len(result)} items.")


if __name__ == "__main__":
    main()
