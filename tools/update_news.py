"""トップページの「お知らせ」を、note・X・pixivの最新の投稿に差し替える。

GitHub Actions（.github/workflows/update-news.yml）が定期的に実行する。
取得できなかったサービスのカードは、前回の内容のまま残す。
"""

import html
import io
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from PIL import Image

NOTE_ID = "adap_tar"
X_ID = "adap_tar"
PIXIV_ID = "73699160"

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
JST = timezone(timedelta(hours=9))
USER_AGENT = "Mozilla/5.0 (compatible; PortfolioNews/1.0)"


def fetch(url, tries=4):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for i in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read()
        except OSError as error:
            if i == tries - 1:
                raise
            wait = 5 * (i + 1)
            # Xは回数制限にかかると、解除される時刻を返す（最長15分）。その時刻まで待つ
            headers = getattr(error, "headers", None) or {}
            if getattr(error, "code", None) == 429 and headers.get("x-rate-limit-reset"):
                wait = min(max(int(headers["x-rate-limit-reset"]) - time.time() + 1, 1), 920)
                print(f"回数制限のため{wait:.0f}秒待ちます", flush=True)
            time.sleep(wait)


def latest_note():
    item = ET.fromstring(fetch(f"https://note.com/{NOTE_ID}/rss")).find("channel/item")
    thumbnail = item.findtext("{http://search.yahoo.com/mrss/}thumbnail")
    return {
        "url": item.findtext("link").strip(),
        "title": item.findtext("title").strip(),
        "date": parsedate_to_datetime(item.findtext("pubDate")),
        "image": thumbnail.strip() if thumbnail else None,
    }


def latest_x():
    page = fetch(f"https://syndication.twitter.com/srv/timeline-profile/screen-name/{X_ID}").decode()
    data = json.loads(
        re.search(r'id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)[1]
    )
    entries = data["props"]["pageProps"]["timeline"]["entries"]
    # 自分の画像付きの投稿だけを対象にする（リポスト、返信、センシティブな投稿は載せない）
    posts = [
        post
        for post in (entry["content"]["tweet"] for entry in entries if "tweet" in entry["content"])
        if post["user"]["screen_name"].lower() == X_ID.lower()
        and "retweeted_status" not in post
        and not post.get("in_reply_to_status_id_str")
        and not post.get("possibly_sensitive")
        and post.get("entities", {}).get("media")
    ]
    post = max(posts, key=lambda p: int(p["id_str"]))
    text = html.unescape(post.get("full_text") or post["text"])
    text = " ".join(re.sub(r"https://t\.co/\w+|[#＃]\S+", "", text).split())
    return {
        "url": f"https://x.com/{X_ID}/status/{post['id_str']}",
        "title": (text[:49] + "…" if len(text) > 50 else text) or "Xの投稿",
        "date": datetime.strptime(post["created_at"], "%a %b %d %H:%M:%S %z %Y"),
        "image": post["entities"]["media"][0]["media_url_https"],
    }


def latest_pixiv():
    body = json.loads(fetch(f"https://www.pixiv.net/ajax/user/{PIXIV_ID}/profile/top?lang=ja"))["body"]
    works = [
        work
        for group in (body["illusts"], body["manga"])
        if group
        for work in group.values()
        if work["xRestrict"] == 0
    ]
    work = max(works, key=lambda w: int(w["id"]))
    return {
        "url": f"https://www.pixiv.net/artworks/{work['id']}",
        "title": work["title"],
        "date": datetime.fromisoformat(work["createDate"]),
        "image": f"https://embed.pixiv.net/artwork.php?illust_id={work['id']}",
    }


def save_image(url, path):
    image = Image.open(io.BytesIO(fetch(url))).convert("RGBA")
    canvas = Image.new("RGBA", image.size, "white")
    canvas.alpha_composite(image)
    image = canvas.convert("RGB")
    image.thumbnail((800, 1200), Image.LANCZOS)
    image.save(path, quality=86, method=6)
    return image.size


def card(source, post, size):
    date = post["date"].astimezone(JST)
    if size:
        picture = (
            f'<img src="assets/img/news-{source.lower()}.webp" alt="" '
            f'width="{size[0]}" height="{size[1]}" loading="lazy" />'
        )
    else:
        picture = f'<span class="card__blank" aria-hidden="true">{source}</span>'
    return f"""
          <a class="card news-card" href="{html.escape(post["url"])}" target="_blank" rel="noopener">
            <span class="card__image">{picture}</span>
            <div class="news-card__body">
              <p class="news-card__meta">
                <span class="news-card__source">{source}</span
                ><time datetime="{date:%Y-%m-%d}">{date:%Y.%m.%d}</time>
              </p>
              <h3 class="news-card__title">{html.escape(post["title"])}</h3>
            </div>
          </a>
          """


def main():
    page = INDEX.read_text(encoding="utf-8")
    failed = []
    for source, latest in (("note", latest_note), ("X", latest_x), ("pixiv", latest_pixiv)):
        key = source.lower()
        pattern = re.compile(f"(<!-- news:{key} -->).*?(<!-- /news:{key} -->)", re.S)
        try:
            current = pattern.search(page)[0]
            post = latest()
            if f'href="{html.escape(post["url"])}"' in current:
                print(f"{source}: 変更なし")
                continue
            # 一覧に最新の投稿が入っていないことがあるため、今より古い投稿には戻さない
            shown = datetime.strptime(re.search(r'datetime="([\d-]+)"', current)[1], "%Y-%m-%d").date()
            if post["date"].astimezone(JST).date() < shown:
                print(f"{source}: 今より新しい投稿なし")
                continue
            size = None
            if post["image"]:
                size = save_image(post["image"], ROOT / f"assets/img/news-{key}.webp")
            new = card(source, post, size)
            page = pattern.sub(lambda m: m[1] + new + m[2], page)
            print(f"{source}: {post['url']} に更新")
        except Exception as error:  # 1つ失敗しても、ほかのサービスは更新する
            failed.append(source)
            print(f"::warning::{source}の最新の投稿を取得できませんでした（{error!r}）")
    INDEX.write_text(page, encoding="utf-8")
    return 1 if len(failed) == 3 else 0


if __name__ == "__main__":
    sys.exit(main())
