#!/usr/bin/env python3
"""
PC Game Investment Tracker — Data Engine
Fetches Steam data, computes investment scores, generates Bloomberg-style dashboard.
Usage: python data_engine.py
"""

import json
import math
import random
import sys
import time
import datetime
import urllib.request
import urllib.parse
import urllib.error
import os

# ============================================================================
# CONFIGURATION
# ============================================================================

GAMES = [
    {"app_id": 1903340, "name": "Clair Obscur: Expedition 33"},
    {"app_id": 2358720, "name": "Black Myth: Wukong"},
]

RATE_LIMIT_DELAY = 1.5  # seconds between API calls
REQUEST_TIMEOUT = 15     # seconds per request
REVENUE_MULTIPLIER = 30  # Boxleiter number (2025 consensus)
RECENT_REVIEW_DAYS = 14
MAX_RECENT_PAGES = 3     # paginate up to 3 pages (300 reviews)
NEWS_DAYS = 90

# Scoring weights
WEIGHT_TRACTION = 0.35
WEIGHT_QUALITY = 0.25
WEIGHT_MOMENTUM = 0.25
WEIGHT_TEAM = 0.15

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def sigmoid(z):
    """Standard sigmoid function, clamped to avoid overflow."""
    z = max(-10, min(10, z))
    return 1.0 / (1.0 + math.exp(-z))


def sigmoid_normalize(x, median, mad):
    """Normalize value to 0-100 using sigmoid around median."""
    if mad == 0:
        return 50.0
    z = (x - median) / mad
    return 100.0 * sigmoid(z)


def clamp(val, lo=0, hi=100):
    return max(lo, min(hi, val))


def wilson_score_lower(positive, total, z=1.96):
    """Lower bound of Wilson score confidence interval (95%)."""
    if total == 0:
        return 0.0
    p = positive / total
    denominator = 1 + z * z / total
    centre = p + z * z / (2 * total)
    spread = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
    return (centre - spread) / denominator


# ============================================================================
# STEAM API FETCHING
# ============================================================================

def _fetch_url(url, retries=1):
    """Fetch URL with retry logic for 429/5xx errors."""
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "GameInvestmentTracker/1.0",
                "Accept": "application/json",
            })
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:
                print(f"  [429] Rate limited, waiting 5s...")
                time.sleep(5)
                continue
            elif e.code >= 500 and attempt < retries:
                print(f"  [{e.code}] Server error, waiting 3s...")
                time.sleep(3)
                continue
            else:
                print(f"  HTTP Error {e.code} fetching {url}")
                return None
        except Exception as e:
            print(f"  Error fetching {url}: {e}")
            return None
    return None


def fetch_store_data(app_id):
    """Fetch game details from Steam Store API."""
    url = f"https://store.steampowered.com/api/appdetails?appids={app_id}&cc=us"
    print(f"  Fetching store data...")
    data = _fetch_url(url)
    time.sleep(RATE_LIMIT_DELAY)

    if not data or str(app_id) not in data:
        return None
    entry = data[str(app_id)]
    if not entry.get("success"):
        return None
    return entry.get("data", {})


def fetch_review_summary(app_id):
    """Fetch all-time review summary."""
    url = (f"https://store.steampowered.com/appreviews/{app_id}"
           f"?json=1&cursor=*&purchase_type=all&num_per_page=0")
    print(f"  Fetching review summary...")
    data = _fetch_url(url)
    time.sleep(RATE_LIMIT_DELAY)

    if not data or data.get("success") != 1:
        return None
    return data.get("query_summary", {})


def fetch_recent_review_count(app_id, days=RECENT_REVIEW_DAYS):
    """Count reviews from last N days by paginating recent reviews."""
    cutoff = time.time() - (days * 86400)
    cursor = "*"
    count = 0

    for page in range(MAX_RECENT_PAGES):
        encoded_cursor = urllib.parse.quote(cursor, safe="")
        url = (f"https://store.steampowered.com/appreviews/{app_id}"
               f"?json=1&cursor={encoded_cursor}&filter=recent"
               f"&num_per_page=100&purchase_type=all")
        print(f"  Fetching recent reviews (page {page + 1})...")
        data = _fetch_url(url)
        time.sleep(RATE_LIMIT_DELAY)

        if not data or data.get("success") != 1:
            break

        reviews = data.get("reviews", [])
        if not reviews:
            break

        oldest_on_page = None
        for review in reviews:
            ts = review.get("timestamp_created", 0)
            if ts >= cutoff:
                count += 1
            if oldest_on_page is None or ts < oldest_on_page:
                oldest_on_page = ts

        # Stop early if oldest review on page is before cutoff
        if oldest_on_page is not None and oldest_on_page < cutoff:
            break

        new_cursor = data.get("cursor", "")
        if not new_cursor or new_cursor == cursor:
            break
        cursor = new_cursor

    return count


def fetch_news(app_id, days=NEWS_DAYS):
    """Fetch news items from last N days."""
    url = (f"http://api.steampowered.com/ISteamNews/GetNewsForApp/v0002/"
           f"?appid={app_id}&count=100&maxlength=300&format=json")
    print(f"  Fetching news...")
    data = _fetch_url(url)
    time.sleep(RATE_LIMIT_DELAY)

    if not data:
        return []

    items = data.get("appnews", {}).get("newsitems", [])
    cutoff = time.time() - (days * 86400)
    recent = [item for item in items if item.get("date", 0) >= cutoff]
    return recent


# ============================================================================
# MOCK DATA GENERATORS
# ============================================================================

def mock_peak_ccu(app_id):
    """Deterministic mock Peak CCU: 5K-500K, seeded by app_id."""
    rng = random.Random(app_id)
    return rng.randint(5000, 500000)


def mock_youtube_buzz(app_id):
    """Deterministic mock YouTube Buzz: 0.30-0.95, seeded by app_id+1."""
    rng = random.Random(app_id + 1)
    return round(rng.uniform(0.30, 0.95), 2)


def mock_sparkline(total_reviews, days=30):
    """Simulated daily review sparkline data."""
    base = total_reviews / 180 if total_reviews > 0 else 10
    rng = random.Random(total_reviews)
    data = []
    for _ in range(days):
        noise = rng.gauss(0, base * 0.3)
        val = max(0, base + noise)
        data.append(round(val, 1))
    return data


# ============================================================================
# SCORING ENGINE
# ============================================================================

def compute_scores(game_data):
    """Compute all dimension scores and total investment score."""
    scores = {}

    # --- Extract raw values ---
    total_reviews = game_data.get("total_reviews", 0)
    total_positive = game_data.get("total_positive", 0)
    total_negative = game_data.get("total_negative", 0)
    price_usd = game_data.get("price_usd", 0)
    discount_pct = game_data.get("discount_percent", 0)
    peak_ccu = game_data.get("peak_ccu", 0)
    review_score_desc = game_data.get("review_score_desc", "")
    reviews_14d = game_data.get("reviews_14d", 0)
    youtube_buzz = game_data.get("youtube_buzz", 0)
    news_count = game_data.get("news_count_90d", 0)
    newest_news_age_days = game_data.get("newest_news_age_days", 999)

    # --- Dimension 1: Traction (35%) ---
    revenue_est = total_reviews * REVENUE_MULTIPLIER * price_usd
    revenue_score = sigmoid_normalize(revenue_est, 50_000_000, 30_000_000)
    ccu_score = sigmoid_normalize(peak_ccu, 50_000, 40_000)
    discount_score = 50 + min(5, discount_pct / 10) if discount_pct > 0 else 50
    traction = 0.50 * revenue_score + 0.40 * ccu_score + 0.10 * discount_score
    traction = clamp(traction)

    scores["revenue_est"] = revenue_est
    scores["revenue_score"] = round(revenue_score, 1)
    scores["ccu_score"] = round(ccu_score, 1)
    scores["discount_score"] = round(discount_score, 1)
    scores["traction"] = round(traction, 1)

    # --- Dimension 2: Quality (25%) ---
    wilson = wilson_score_lower(total_positive, total_reviews)
    wilson_score = sigmoid_normalize(wilson, 0.85, 0.10)

    sentiment_map = {
        "Overwhelmingly Positive": 10,
        "Very Positive": 5,
        "Positive": 0,
        "Mostly Positive": 0,
        "Mixed": -10,
    }
    sentiment_bonus = sentiment_map.get(review_score_desc, -15)
    quality = clamp(wilson_score + sentiment_bonus)

    scores["wilson"] = round(wilson, 4)
    scores["wilson_score"] = round(wilson_score, 1)
    scores["sentiment_bonus"] = sentiment_bonus
    scores["quality"] = round(quality, 1)

    # --- Dimension 3: Momentum (25%) ---
    velocity = reviews_14d / total_reviews if total_reviews > 0 else 0
    velocity_score = sigmoid_normalize(velocity, 0.02, 0.015)
    buzz_score = youtube_buzz * 100

    momentum = 0.60 * velocity_score + 0.40 * buzz_score
    momentum = clamp(momentum)

    scores["velocity"] = round(velocity, 4)
    scores["velocity_score"] = round(velocity_score, 1)
    scores["buzz_score"] = round(buzz_score, 1)
    scores["momentum"] = round(momentum, 1)

    # --- Dimension 4: Team/Execution (15%) ---
    news_score = sigmoid_normalize(news_count, 10, 8)
    recency_bonus = 5 if newest_news_age_days <= 7 else 0
    team = clamp(news_score + recency_bonus)

    scores["news_score"] = round(news_score, 1)
    scores["recency_bonus"] = recency_bonus
    scores["team"] = round(team, 1)

    # --- Total Score ---
    total = (WEIGHT_TRACTION * traction +
             WEIGHT_QUALITY * quality +
             WEIGHT_MOMENTUM * momentum +
             WEIGHT_TEAM * team)
    total = clamp(total)

    scores["total"] = round(total, 1)

    if total >= 70:
        scores["signal"] = "BUY"
    elif total >= 40:
        scores["signal"] = "HOLD"
    else:
        scores["signal"] = "SELL"

    return scores


# ============================================================================
# DATA PIPELINE
# ============================================================================

def fetch_game_data(game):
    """Fetch all data for a single game and compute scores."""
    app_id = game["app_id"]
    name = game["name"]
    print(f"\n{'='*60}")
    print(f"Fetching: {name} (AppID: {app_id})")
    print(f"{'='*60}")

    result = {
        "app_id": app_id,
        "name": name,
    }

    # Store data
    store = fetch_store_data(app_id)
    if store:
        result["full_name"] = store.get("name", name)
        price_overview = store.get("price_overview", {})
        if price_overview:
            result["price_usd"] = price_overview.get("final", 0) / 100.0
            result["discount_percent"] = price_overview.get("discount_percent", 0)
            result["price_formatted"] = price_overview.get("final_formatted", "N/A")
        else:
            result["price_usd"] = 0.0
            result["discount_percent"] = 0
            result["price_formatted"] = "Free to Play"

        result["developers"] = store.get("developers", ["Unknown"])
        result["publishers"] = store.get("publishers", ["Unknown"])
        result["header_image"] = store.get("header_image", "")
        release = store.get("release_date", {})
        result["release_date"] = release.get("date", "TBD")
    else:
        print(f"  WARNING: Could not fetch store data for {name}")
        result["full_name"] = name
        result["price_usd"] = 0.0
        result["discount_percent"] = 0
        result["price_formatted"] = "N/A"
        result["developers"] = ["Unknown"]
        result["publishers"] = ["Unknown"]
        result["header_image"] = ""
        result["release_date"] = "Unknown"

    # Review summary
    review_summary = fetch_review_summary(app_id)
    if review_summary:
        result["total_positive"] = review_summary.get("total_positive", 0)
        result["total_negative"] = review_summary.get("total_negative", 0)
        result["total_reviews"] = review_summary.get("total_reviews", 0)
        result["review_score_desc"] = review_summary.get("review_score_desc", "Unknown")
    else:
        print(f"  WARNING: Could not fetch review summary for {name}")
        result["total_positive"] = 0
        result["total_negative"] = 0
        result["total_reviews"] = 0
        result["review_score_desc"] = "Unknown"

    # Recent reviews (14-day count)
    result["reviews_14d"] = fetch_recent_review_count(app_id)

    # News
    news_items = fetch_news(app_id)
    result["news_count_90d"] = len(news_items)
    result["news_items"] = [
        {
            "title": item.get("title", ""),
            "date": item.get("date", 0),
            "feedlabel": item.get("feedlabel", ""),
        }
        for item in news_items[:10]  # keep up to 10 for display
    ]
    if news_items:
        newest_ts = max(item.get("date", 0) for item in news_items)
        result["newest_news_age_days"] = (time.time() - newest_ts) / 86400
    else:
        result["newest_news_age_days"] = 999

    # Mock data
    result["peak_ccu"] = mock_peak_ccu(app_id)
    result["youtube_buzz"] = mock_youtube_buzz(app_id)
    result["sparkline"] = mock_sparkline(result["total_reviews"])

    # Compute scores
    scores = compute_scores(result)
    result["scores"] = scores

    print(f"\n  Score: {scores['total']} — Signal: {scores['signal']}")
    return result


# ============================================================================
# DASHBOARD HTML GENERATION
# ============================================================================

def generate_dashboard_html(all_game_data):
    """Generate self-contained Bloomberg-terminal-style HTML dashboard."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    json_data = json.dumps(all_game_data, indent=2)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Game Investment Dashboard</title>
<script src="https://cdn.tailwindcss.com"></script>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<style>
  * {{ font-family: 'JetBrains Mono', monospace; }}
  body {{ background: #0d1117; color: #e6edf3; }}
  .card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; }}
  .muted {{ color: #8b949e; }}
  .green {{ color: #00ff41; }}
  .red {{ color: #ff4444; }}
  .amber {{ color: #ffaa00; }}

  .score-glow {{
    text-shadow: 0 0 20px currentColor, 0 0 40px currentColor;
  }}

  @keyframes pulse-buy {{
    0%, 100% {{ opacity: 1; }}
    50% {{ opacity: 0.7; }}
  }}
  .pulse-buy {{
    animation: pulse-buy 2s ease-in-out infinite;
  }}

  .signal-badge {{
    padding: 4px 16px;
    border-radius: 4px;
    font-weight: 700;
    font-size: 14px;
    letter-spacing: 2px;
  }}
  .signal-BUY {{ background: rgba(0,255,65,0.15); color: #00ff41; border: 1px solid #00ff41; }}
  .signal-HOLD {{ background: rgba(255,170,0,0.15); color: #ffaa00; border: 1px solid #ffaa00; }}
  .signal-SELL {{ background: rgba(255,68,68,0.15); color: #ff4444; border: 1px solid #ff4444; }}

  .breakdown-table th {{ color: #8b949e; font-weight: 500; text-align: left; padding: 6px 12px; border-bottom: 1px solid #30363d; }}
  .breakdown-table td {{ padding: 6px 12px; border-bottom: 1px solid #21262d; }}

  .news-item {{ border-left: 2px solid #30363d; padding-left: 12px; margin-bottom: 8px; }}
  .news-item:hover {{ border-left-color: #00ff41; }}

  canvas {{ max-height: 200px; }}
</style>
</head>
<body class="min-h-screen p-4 md:p-8">

<div class="max-w-7xl mx-auto">
  <!-- Header -->
  <div class="mb-8 text-center">
    <h1 class="text-2xl md:text-3xl font-bold green score-glow mb-2">GAME INVESTMENT DASHBOARD</h1>
    <p class="muted text-sm">Bloomberg Terminal Style &middot; Updated: {timestamp}</p>
    <p class="muted text-xs mt-1">Data from Steam Public APIs &middot; Scores are algorithmic estimates</p>
  </div>

  <!-- Game Cards -->
  <div id="game-cards" class="space-y-8"></div>

  <!-- Footer -->
  <div class="mt-8 text-center muted text-xs">
    <p>[MOCK] = Simulated data (Peak CCU, YouTube Buzz, Sparkline)</p>
    <p>Revenue estimates use {REVENUE_MULTIPLIER}x Boxleiter multiplier</p>
  </div>
</div>

<script>
const GAME_DATA = /*__DATA_PLACEHOLDER__*/{json_data};

function formatNumber(n) {{
  if (n >= 1e9) return (n / 1e9).toFixed(1) + 'B';
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
  return n.toString();
}}

function signalColor(signal) {{
  if (signal === 'BUY') return '#00ff41';
  if (signal === 'HOLD') return '#ffaa00';
  return '#ff4444';
}}

function formatDate(unix) {{
  const d = new Date(unix * 1000);
  return d.toLocaleDateString('en-US', {{ month: 'short', day: 'numeric', year: 'numeric' }});
}}

function createGameCard(game, index) {{
  const s = game.scores;
  const sigClass = 'signal-' + s.signal;
  const pulseClass = s.signal === 'BUY' ? 'pulse-buy' : '';
  const sigColor = signalColor(s.signal);

  const revPercent = game.total_reviews > 0
    ? ((game.total_positive / game.total_reviews) * 100).toFixed(1)
    : '0.0';

  let newsHtml = '';
  if (game.news_items && game.news_items.length > 0) {{
    newsHtml = game.news_items.map(n =>
      `<div class="news-item">
        <span class="muted text-xs">${{formatDate(n.date)}} &middot; ${{n.feedlabel}}</span>
        <p class="text-sm mt-1">${{n.title}}</p>
      </div>`
    ).join('');
  }} else {{
    newsHtml = '<p class="muted text-sm">No recent news</p>';
  }}

  const card = document.createElement('div');
  card.className = 'card p-6';
  card.innerHTML = `
    <!-- Header -->
    <div class="flex flex-col md:flex-row items-start md:items-center gap-4 mb-6">
      ${{game.header_image ? `<img src="${{game.header_image}}" class="w-full md:w-64 rounded" alt="${{game.full_name || game.name}}">` : ''}}
      <div class="flex-1">
        <h2 class="text-xl font-bold">${{game.full_name || game.name}}</h2>
        <p class="muted text-sm">${{(game.developers || []).join(', ')}} &middot; ${{game.release_date || 'TBD'}}</p>
        <p class="muted text-xs mt-1">${{(game.publishers || []).join(', ')}}</p>
      </div>
      <div class="text-right">
        <div class="text-4xl font-bold ${{pulseClass}}" style="color: ${{sigColor}}">
          <span class="score-glow">${{s.total}}</span>
        </div>
        <div class="mt-2"><span class="signal-badge ${{sigClass}}">${{s.signal}}</span></div>
      </div>
    </div>

    <!-- Three Column Layout -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
      <!-- Left: Key Metrics -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold muted uppercase tracking-wider">Key Metrics</h3>
        <div class="grid grid-cols-2 gap-2 text-sm">
          <span class="muted">Price:</span><span>${{game.price_formatted}}${{game.discount_percent > 0 ? ' (-' + game.discount_percent + '%)' : ''}}</span>
          <span class="muted">Reviews:</span><span>${{formatNumber(game.total_reviews)}} (${{revPercent}}% pos)</span>
          <span class="muted">Sentiment:</span><span>${{game.review_score_desc}}</span>
          <span class="muted">Rev Est:</span><span>${{formatNumber(s.revenue_est)}}</span>
          <span class="muted">Peak CCU:</span><span>${{formatNumber(game.peak_ccu)}} <span class="text-xs muted">[MOCK]</span></span>
          <span class="muted">14d Reviews:</span><span>${{game.reviews_14d}}</span>
          <span class="muted">YT Buzz:</span><span>${{(game.youtube_buzz * 100).toFixed(0)}}% <span class="text-xs muted">[MOCK]</span></span>
          <span class="muted">News (90d):</span><span>${{game.news_count_90d}} items</span>
        </div>
      </div>

      <!-- Center: Radar Chart -->
      <div>
        <h3 class="text-sm font-semibold muted uppercase tracking-wider mb-2">Score Breakdown</h3>
        <canvas id="radar-${{index}}"></canvas>
      </div>

      <!-- Right: Sparkline -->
      <div>
        <h3 class="text-sm font-semibold muted uppercase tracking-wider mb-2">Review Trend (30d) <span class="text-xs">[MOCK]</span></h3>
        <canvas id="spark-${{index}}"></canvas>
      </div>
    </div>

    <!-- Score Breakdown Table -->
    <div class="mb-6 overflow-x-auto">
      <table class="breakdown-table w-full text-sm">
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Raw Value</th>
            <th>Score</th>
            <th>Weight</th>
            <th>Weighted</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Traction</td>
            <td>Rev: ${{formatNumber(s.revenue_est)}} / CCU: ${{formatNumber(game.peak_ccu)}}</td>
            <td style="color: ${{s.traction >= 50 ? '#00ff41' : '#ff4444'}}">${{s.traction}}</td>
            <td class="muted">35%</td>
            <td>${{(s.traction * 0.35).toFixed(1)}}</td>
          </tr>
          <tr>
            <td>Quality</td>
            <td>Wilson: ${{s.wilson}} / ${{game.review_score_desc}}</td>
            <td style="color: ${{s.quality >= 50 ? '#00ff41' : '#ff4444'}}">${{s.quality}}</td>
            <td class="muted">25%</td>
            <td>${{(s.quality * 0.25).toFixed(1)}}</td>
          </tr>
          <tr>
            <td>Momentum</td>
            <td>Vel: ${{s.velocity}} / Buzz: ${{s.buzz_score.toFixed(0)}}%</td>
            <td style="color: ${{s.momentum >= 50 ? '#00ff41' : '#ff4444'}}">${{s.momentum}}</td>
            <td class="muted">25%</td>
            <td>${{(s.momentum * 0.25).toFixed(1)}}</td>
          </tr>
          <tr>
            <td>Team/Exec</td>
            <td>News: ${{game.news_count_90d}} (90d) / Recency: ${{s.recency_bonus > 0 ? '+5' : '0'}}</td>
            <td style="color: ${{s.team >= 50 ? '#00ff41' : '#ff4444'}}">${{s.team}}</td>
            <td class="muted">15%</td>
            <td>${{(s.team * 0.15).toFixed(1)}}</td>
          </tr>
          <tr style="border-top: 2px solid #30363d; font-weight: 700;">
            <td>TOTAL</td>
            <td></td>
            <td style="color: ${{sigColor}}">${{s.total}}</td>
            <td class="muted">100%</td>
            <td style="color: ${{sigColor}}">${{s.total}}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- News Feed -->
    <div>
      <h3 class="text-sm font-semibold muted uppercase tracking-wider mb-3">Recent News (90 days)</h3>
      ${{newsHtml}}
    </div>
  `;

  return card;
}}

function createRadarChart(canvasId, scores) {{
  const ctx = document.getElementById(canvasId).getContext('2d');
  new Chart(ctx, {{
    type: 'radar',
    data: {{
      labels: ['Traction', 'Quality', 'Momentum', 'Team/Exec'],
      datasets: [{{
        data: [scores.traction, scores.quality, scores.momentum, scores.team],
        backgroundColor: 'rgba(0, 255, 65, 0.1)',
        borderColor: '#00ff41',
        borderWidth: 2,
        pointBackgroundColor: '#00ff41',
        pointRadius: 4,
      }}]
    }},
    options: {{
      responsive: true,
      plugins: {{ legend: {{ display: false }} }},
      scales: {{
        r: {{
          min: 0, max: 100,
          ticks: {{ stepSize: 25, color: '#8b949e', font: {{ size: 10 }} }},
          grid: {{ color: '#30363d' }},
          angleLines: {{ color: '#30363d' }},
          pointLabels: {{ color: '#e6edf3', font: {{ size: 11 }} }},
        }}
      }}
    }}
  }});
}}

function createSparkline(canvasId, data) {{
  const ctx = document.getElementById(canvasId).getContext('2d');
  const labels = data.map((_, i) => i + 1);
  new Chart(ctx, {{
    type: 'bar',
    data: {{
      labels: labels,
      datasets: [{{
        data: data,
        backgroundColor: 'rgba(0, 255, 65, 0.4)',
        borderColor: '#00ff41',
        borderWidth: 1,
        borderRadius: 2,
      }}]
    }},
    options: {{
      responsive: true,
      plugins: {{ legend: {{ display: false }} }},
      scales: {{
        x: {{ display: false }},
        y: {{
          beginAtZero: true,
          ticks: {{ color: '#8b949e', font: {{ size: 10 }} }},
          grid: {{ color: '#21262d' }},
        }}
      }}
    }}
  }});
}}

// --- Render ---
const container = document.getElementById('game-cards');
GAME_DATA.forEach((game, i) => {{
  const card = createGameCard(game, i);
  container.appendChild(card);
  createRadarChart('radar-' + i, game.scores);
  createSparkline('spark-' + i, game.sparkline);
}});
</script>
</body>
</html>"""

    return html


# ============================================================================
# DEMO DATA (realistic sample data for offline/testing use)
# ============================================================================

def get_demo_data():
    """Return realistic sample data matching approximate real Steam values."""
    now_ts = int(time.time())
    day = 86400

    demo_games = [
        {
            "app_id": 1903340,
            "name": "Clair Obscur: Expedition 33",
            "full_name": "Clair Obscur: Expedition 33",
            "price_usd": 49.99,
            "discount_percent": 0,
            "price_formatted": "$49.99",
            "developers": ["Sandfall Interactive"],
            "publishers": ["Kepler Interactive"],
            "header_image": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/1903340/header.jpg",
            "release_date": "Apr 24, 2025",
            "total_positive": 120500,
            "total_negative": 5500,
            "total_reviews": 126000,
            "review_score_desc": "Overwhelmingly Positive",
            "reviews_14d": 4200,
            "news_count_90d": 18,
            "newest_news_age_days": 3,
            "news_items": [
                {"title": "Clair Obscur: Expedition 33 — Patch 1.4.0 Live Now", "date": now_ts - 3 * day, "feedlabel": "Community Announcements"},
                {"title": "Thank You for 5 Million Players!", "date": now_ts - 8 * day, "feedlabel": "Community Announcements"},
                {"title": "Expedition 33 Wins Best RPG at The Game Awards", "date": now_ts - 15 * day, "feedlabel": "Community Announcements"},
                {"title": "Photo Mode Update — Capture Your Journey", "date": now_ts - 22 * day, "feedlabel": "Community Announcements"},
                {"title": "Patch 1.3.2 — Performance & Bug Fixes", "date": now_ts - 30 * day, "feedlabel": "Community Announcements"},
                {"title": "New Game+ Mode Now Available", "date": now_ts - 38 * day, "feedlabel": "Community Announcements"},
                {"title": "Expedition 33 Soundtrack Available on Spotify", "date": now_ts - 45 * day, "feedlabel": "Community Announcements"},
                {"title": "Developer AMA Recap — What's Next", "date": now_ts - 55 * day, "feedlabel": "Community Announcements"},
            ],
        },
        {
            "app_id": 2358720,
            "name": "Black Myth: Wukong",
            "full_name": "Black Myth: Wukong",
            "price_usd": 59.99,
            "discount_percent": 10,
            "price_formatted": "$53.99",
            "developers": ["Game Science"],
            "publishers": ["Game Science"],
            "header_image": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/2358720/header.jpg",
            "release_date": "Aug 20, 2024",
            "total_positive": 73800,
            "total_negative": 8200,
            "total_reviews": 82000,
            "review_score_desc": "Very Positive",
            "reviews_14d": 850,
            "news_count_90d": 8,
            "newest_news_age_days": 12,
            "news_items": [
                {"title": "Black Myth: Wukong — Winter Sale Discount", "date": now_ts - 12 * day, "feedlabel": "Community Announcements"},
                {"title": "DLC Teaser: The Journey Continues", "date": now_ts - 25 * day, "feedlabel": "Community Announcements"},
                {"title": "Patch 2.1 — Ray Tracing Improvements", "date": now_ts - 35 * day, "feedlabel": "Community Announcements"},
                {"title": "50 Million Players Worldwide!", "date": now_ts - 48 * day, "feedlabel": "Community Announcements"},
                {"title": "Behind the Scenes: Art of Wukong Documentary", "date": now_ts - 60 * day, "feedlabel": "Community Announcements"},
                {"title": "Community Challenge Event Begins", "date": now_ts - 72 * day, "feedlabel": "Community Announcements"},
            ],
        },
    ]

    # Add mock data and compute scores
    for g in demo_games:
        g["peak_ccu"] = mock_peak_ccu(g["app_id"])
        g["youtube_buzz"] = mock_youtube_buzz(g["app_id"])
        g["sparkline"] = mock_sparkline(g["total_reviews"])
        g["scores"] = compute_scores(g)

    return demo_games


# ============================================================================
# MAIN
# ============================================================================

def main():
    demo_mode = "--demo" in sys.argv

    print("=" * 60)
    print("  GAME INVESTMENT TRACKER")
    if demo_mode:
        print("  *** DEMO MODE — using sample data ***")
    print(f"  {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    if demo_mode:
        all_data = get_demo_data()
    else:
        all_data = []
        for game in GAMES:
            try:
                data = fetch_game_data(game)
                all_data.append(data)
            except Exception as e:
                print(f"\nERROR processing {game['name']}: {e}")
                continue

    if not all_data:
        print("\nNo data fetched. Exiting.")
        return

    # Write JSON
    script_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(script_dir, "dashboard_data.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(all_data, f, indent=2)
    print(f"\nJSON data written to {json_path}")

    # Generate and write HTML
    html = generate_dashboard_html(all_data)
    html_path = os.path.join(script_dir, "dashboard.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Dashboard written to {html_path}")

    # Summary
    print("\n" + "=" * 60)
    print("  SUMMARY")
    print("=" * 60)
    for game in all_data:
        s = game["scores"]
        print(f"  {game['name']:<40} Score: {s['total']:>5} | {s['signal']}")
    print("=" * 60)
    print("  Open dashboard.html in your browser to view the dashboard.")
    print("=" * 60)


if __name__ == "__main__":
    main()
