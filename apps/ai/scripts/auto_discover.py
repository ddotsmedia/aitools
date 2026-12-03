#!/usr/bin/env python3
"""Daily AI tools discovery: HN Algolia + GitHub → dedupe → reachability → enrich → insert."""

import json
import os
import sys
import time
import uuid
from datetime import datetime, timedelta
from urllib.parse import urlparse

import httpx
import psycopg


def unix_2_days_ago() -> int:
    """Unix timestamp from 2 days ago."""
    return int((datetime.now() - timedelta(days=2)).timestamp())


def date_2_days_ago() -> str:
    """ISO date string from 2 days ago."""
    return (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")


def fetch_hn_candidates() -> list[dict]:
    """Fetch from HN Algolia (last 2 days, max 40)."""
    candidates = []
    try:
        url = f"https://hn.algolia.com/api/v1/search_by_date?tags=show_hn&query=AI&numericFilters=created_at_i>{unix_2_days_ago()}"
        r = httpx.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            for hit in data.get("hits", [])[:20]:  # max 20 from HN
                candidates.append({
                    "name": hit.get("title", "").strip(),
                    "websiteUrl": hit.get("url", "").strip(),
                    "source": "HACKERNEWS",
                })
    except Exception:
        pass
    return candidates


def fetch_github_candidates() -> list[dict]:
    """Fetch from GitHub trending (last 2 days, stars>5, max 40)."""
    candidates = []
    try:
        token = os.getenv("GITHUB_TOKEN", "")
        headers = {"Authorization": f"token {token}"} if token else {}
        url = f'https://api.github.com/search/repositories?q=topic:ai-tools+created:>{date_2_days_ago()}+stars:>5&sort=stars&per_page=20'
        r = httpx.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            for repo in data.get("items", [])[:20]:  # max 20 from GitHub
                candidates.append({
                    "name": repo.get("name", "").strip(),
                    "websiteUrl": repo.get("homepage", "").strip() or repo.get("html_url", "").strip(),
                    "source": "GITHUB_TRENDING",
                })
    except Exception:
        pass
    return candidates


def get_existing_tools() -> set[str]:
    """Query DB for existing slug+host pairs to dedupe."""
    existing = set()
    try:
        db_url = os.getenv("DATABASE_URL", "")
        with psycopg.connect(db_url) as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT slug, "websiteUrl" FROM "Tool"')
                for row in cur.fetchall():
                    slug, url = row
                    host = urlparse(url).netloc.lower() if url else ""
                    existing.add(f"{slug}|{host}")
    except Exception:
        pass
    return existing


def is_reachable(url: str) -> bool:
    """Check if URL returns 200–399."""
    try:
        r = httpx.get(url, follow_redirects=True, timeout=10)
        return 200 <= r.status_code <= 399
    except Exception:
        return False


def enrich_with_gemini(name: str, website_url: str) -> dict:
    """Enrich via Gemini API (gemini-2.0-flash or fallback)."""
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        return None

    prompt = (
        f"Tool: {name}\nURL: {website_url}\n\n"
        "Return ONLY valid JSON (no markdown, no prose) with: "
        "tagline (<=120 chars), description (2-3 sentences), "
        "pricingModel (FREE|FREEMIUM|PAID|OPEN_SOURCE|CONTACT), "
        "hasApi (bool), isOpenSource (bool), platforms (list: web/ios/android/mac/windows), "
        "categorySlugs (1-2 from: writing, image, audio, video, code, productivity, data, agents, search, transcription, translation, chatbots, marketing, design, research, support, security, education, healthcare, developer-tools). "
        "If unsure, omit field or be conservative."
    )

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": 500,
                "temperature": 0.3,
            },
        }
        r = httpx.post(url, json=payload, timeout=15)
        if r.status_code == 200:
            resp = r.json()
            text = resp.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            if text:
                try:
                    data = json.loads(text)
                    return {
                        "tagline": str(data.get("tagline", ""))[:120],
                        "description": str(data.get("description", ""))[:300],
                        "pricingModel": data.get("pricingModel", "FREEMIUM"),
                        "hasApi": bool(data.get("hasApi", False)),
                        "isOpenSource": bool(data.get("isOpenSource", False)),
                        "platforms": data.get("platforms", ["web"]),
                        "categorySlugs": data.get("categorySlugs", ["productivity"]),
                    }
                except json.JSONDecodeError:
                    pass
    except Exception:
        pass
    return None


def insert_via_sql(tool: dict, category_slugs: list[str]) -> bool:
    """Insert tool directly to DB with PUBLISHED status."""
    db_url = os.getenv("DATABASE_URL", "")
    if not db_url:
        return False
    try:
        tool_id = str(uuid.uuid4())
        slug = tool["name"].lower().replace(" ", "-")[:50]

        with psycopg.connect(db_url) as conn:
            with conn.cursor() as cur:
                # Insert tool
                cur.execute('''
                    INSERT INTO "Tool" (id, slug, name, tagline, description, "websiteUrl",
                        "pricingModel", status, source, "freshnessScore", "lastVerifiedAt")
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ''', (
                    tool_id, slug, tool["name"],
                    tool.get("tagline", ""),
                    tool.get("description", ""),
                    tool["websiteUrl"],
                    tool.get("pricingModel", "FREEMIUM"),
                    "PUBLISHED",
                    "GITHUB_TRENDING" if tool.get("source") == "GITHUB_TRENDING" else "HACKERNEWS",
                    100,
                    datetime.now(),
                ))

                # Link categories
                for cat_slug in category_slugs:
                    cur.execute('''
                        SELECT id FROM "Category" WHERE slug = %s LIMIT 1
                    ''', (cat_slug,))
                    row = cur.fetchone()
                    if row:
                        cat_id = row[0]
                        cur.execute('''
                            INSERT INTO "_ToolCategories" ("A", "B") VALUES (%s, %s)
                        ''', (cat_id, tool_id))

            conn.commit()
            return True
    except Exception as e:
        print(f"SQL insert failed: {e}", file=sys.stderr)
        return False


def run():
    """Main discovery loop."""
    print(f"[{datetime.now().isoformat()}] Starting discovery...", file=sys.stderr)

    candidates = fetch_hn_candidates() + fetch_github_candidates()
    if not candidates:
        print("found=0 new=0 skipped_dup=0 unreachable=0 enrich_failed=0")
        return

    existing = get_existing_tools()
    found = len(candidates)
    new = 0
    skipped_dup = 0
    unreachable = 0
    enrich_failed = 0

    for i, candidate in enumerate(candidates[:40]):  # max 40 total
        name = candidate.get("name", "").strip()
        url = candidate.get("websiteUrl", "").strip()

        if not name or not url:
            enrich_failed += 1
            continue

        slug_candidate = name.lower().replace(" ", "-")[:50]
        host = urlparse(url).netloc.lower()
        dup_key = f"{slug_candidate}|{host}"

        if dup_key in existing:
            skipped_dup += 1
            continue

        if not is_reachable(url):
            unreachable += 1
            continue

        enriched = enrich_with_gemini(name, url)
        if not enriched:
            enrich_failed += 1
            continue

        tool_data = {
            "name": name,
            "websiteUrl": url,
            "tagline": enriched.get("tagline", ""),
            "description": enriched.get("description", ""),
            "pricingModel": enriched.get("pricingModel", "FREEMIUM"),
            "source": candidate.get("source", "HACKERNEWS"),
        }
        category_slugs = enriched.get("categorySlugs", ["productivity"])

        if insert_via_sql(tool_data, category_slugs):
            new += 1
        else:
            enrich_failed += 1

        time.sleep(2)  # rate limit
        if new >= 20:  # cap at 20 inserts
            break

    print(f"found={found} new={new} skipped_dup={skipped_dup} unreachable={unreachable} enrich_failed={enrich_failed}")


if __name__ == "__main__":
    run()
