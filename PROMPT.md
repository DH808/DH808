# PC Game Investment Tracker — Project Prompt

> **Purpose**: This file contains all context about this project. Open it when starting a new Claude Code session to resume work with full context.

---

## Project Overview

A local, automated **Game Investment Dashboard** that:
1. Fetches live data from Steam public APIs (no auth needed)
2. Computes a proprietary **0-100 Investment Score** across 4 weighted dimensions
3. Generates a self-contained Bloomberg-terminal-style HTML dashboard

**Workflow**: `python data_engine.py` → open `dashboard.html` in browser. That's it.

---

## File Structure

```
DH808/
  data_engine.py          # Python backend (~500 lines). THE source of truth.
  dashboard.html          # GENERATED output (do NOT hand-edit — overwritten each run)
  dashboard_data.json     # Raw JSON data (also generated, for programmatic access)
  requirements.txt        # Empty — zero pip dependencies, Python stdlib only
  PROMPT.md               # This file
```

---

## Dependencies

**Zero external packages.** Uses only Python stdlib:
- `urllib.request` / `urllib.parse` — HTTP requests
- `json` — JSON parsing/serialization
- `math` — sigmoid, sqrt
- `random` — deterministic mock data (seeded by app_id)
- `time` — rate limiting
- `datetime` — timestamps

---

## Tracked Games

| Game | Steam AppID | Notes |
|------|-------------|-------|
| Clair Obscur: Expedition 33 | **1903340** | NOT 2156890 (commonly misidentified) |
| Black Myth: Wukong | **2358720** | |

To add a new game: edit the `GAMES` list at the top of `data_engine.py`:
```python
GAMES = [
    {"app_id": 1903340, "name": "Clair Obscur: Expedition 33"},
    {"app_id": 2358720, "name": "Black Myth: Wukong"},
    {"app_id": XXXXXX, "name": "New Game Here"},
]
```

---

## Steam API Endpoints (No Auth Required)

### 1. Store API
```
GET https://store.steampowered.com/api/appdetails?appids={APP_ID}&cc=us
```
- Returns: name, price (cents → /100 for USD), developers, publishers, release_date, header_image
- `&cc=us` forces USD pricing
- F2P games: no `price_overview` key → defaults to $0

### 2. Reviews API (All-Time Summary)
```
GET https://store.steampowered.com/appreviews/{APP_ID}?json=1&cursor=*&purchase_type=all&num_per_page=0
```
- Returns `query_summary`: total_positive, total_negative, total_reviews, review_score_desc
- **Note**: `query_summary` always returns all-time totals regardless of `day_range`

### 3. Reviews API (Recent — Paginated)
```
GET https://store.steampowered.com/appreviews/{APP_ID}?json=1&cursor={CURSOR}&filter=recent&num_per_page=100&purchase_type=all
```
- Must paginate individual reviews and check `timestamp_created` to count recent reviews
- Engine paginates up to 3 pages (300 reviews max) for 14-day count
- Stops early if oldest review on page is before cutoff

### 4. News API
```
GET http://api.steampowered.com/ISteamNews/GetNewsForApp/v0002/?appid={APP_ID}&count=100&maxlength=300&format=json
```
- Returns `appnews.newsitems[]`: title, date (Unix timestamp), feedlabel
- Engine filters to last 90 days

### Rate Limiting
- 1.5s delay between API calls (`RATE_LIMIT_DELAY`)
- On HTTP 429: wait 5s, retry once
- On 5xx: wait 3s, retry once
- Timeout: 15s per request

---

## Scoring Model

### Total Score (0-100)
```
Total = 0.35 * Traction + 0.25 * Quality + 0.25 * Momentum + 0.15 * Team/Exec
```

### Signal Thresholds
| Signal | Condition | Color |
|--------|-----------|-------|
| **BUY** | score >= 70 | Green `#00ff41` |
| **HOLD** | 40 <= score < 70 | Amber `#ffaa00` |
| **SELL** | score < 40 | Red `#ff4444` |

### Normalization Formula
```
sigmoid_normalize(x, median, mad) = 100 * sigmoid((x - median) / mad)
sigmoid(z) = 1 / (1 + exp(-z))
```
- Value at median → 50. Above median → >50. Below → <50.
- MAD controls curve steepness.

### Dimension 1: Traction (35%)
| Component | Weight | Formula |
|-----------|--------|---------|
| Revenue Proxy | 50% | `total_reviews * 30 * price_usd`, normalized vs $50M median / $30M MAD |
| Peak CCU | 40% | Normalized vs 50K median / 40K MAD. **[MOCK]** |
| Discount Bonus | 10% | `50 + min(5, discount_pct / 10)` |

**Revenue Multiplier**: 30x (Boxleiter number, 2025 industry consensus from VG Insights / Gamalytic / GameDiscoverCo). Previously was 40x — changed because modern Steam prompts increase review rates, lowering the silent-buyer ratio. Range in literature: 20-55x.

### Dimension 2: Quality (25%)
| Component | Formula |
|-----------|---------|
| Wilson Score | Lower bound of 95% CI for binomial proportion (z=1.96). Normalized vs 0.85 median / 0.10 MAD |
| Sentiment Bonus | Overwhelmingly Positive: +10, Very Positive: +5, Positive: 0, Mixed: -10, Other: -15 |

### Dimension 3: Momentum (25%)
| Component | Weight | Formula |
|-----------|--------|---------|
| Review Velocity | 60% | `reviews_14d / total_reviews`, normalized vs 0.02 median / 0.015 MAD |
| YouTube Buzz | 40% | `buzz * 100` (0-1 → 0-100). **[MOCK]** |

### Dimension 4: Team/Execution (15%)
| Component | Formula |
|-----------|---------|
| News Frequency | Count of news items in last 90 days, normalized vs 10 median / 8 MAD |
| Recency Bonus | +5 if most recent news within 7 days |

---

## Mock Data (Labeled [MOCK] in Dashboard)

Two data points are deterministic mocks (seeded by `app_id` for consistency across runs):

| Mock | Seed | Range | Why Mocked |
|------|------|-------|------------|
| Peak CCU | `Random(app_id)` | 5K-500K | SteamCharts/SteamDB scraping out of scope for MVP |
| YouTube Buzz | `Random(app_id + 1)` | 0.30-0.95 | YouTube Data API requires auth key |

**Sparkline data** is also simulated: 30 daily values based on `total_reviews / 180` with Gaussian noise, seeded by `total_reviews`.

---

## Dashboard Architecture

### Tech Stack (CDN-loaded, no local deps)
- **Tailwind CSS** via `cdn.tailwindcss.com`
- **Chart.js 4.4.7** via `cdn.jsdelivr.net`
- **JetBrains Mono** font via Google Fonts

### Data Injection
`data_engine.py` embeds JSON directly into the HTML:
```javascript
const GAME_DATA = /*__DATA_PLACEHOLDER__*/null;
// ↑ replaced with actual JSON at generation time
```
This means `dashboard.html` is fully self-contained — no CORS issues, no server needed.

### Visual Design — Bloomberg Terminal Aesthetic
```
Background: #0d1117 (primary), #161b22 (cards), #30363d (borders)
Text: #e6edf3 (primary), #8b949e (muted)
Accents: #00ff41 (green/BUY), #ff4444 (red/SELL), #ffaa00 (amber/HOLD)
Font: JetBrains Mono, monospace throughout
Effects: Neon glow on scores, pulse animation on BUY badge
```

### Layout Per Game Card
```
+----------------------------------------------------+
| [Header Image] Title / Dev / Date    SCORE  SIGNAL |
|----------------------------------------------------+
| Key Metrics    |  Radar Chart  | Sparkline + Bars  |
| (left panel)   |  (4 axes)     | (right panel)     |
|----------------------------------------------------+
| Score Breakdown Table (Dimension / Raw / Score / Weight / Weighted) |
|----------------------------------------------------+
| Recent News Feed (up to 10 items, last 90 days)    |
+----------------------------------------------------+
```

---

## Known Limitations & Future Improvements

### Current Limitations
1. **Peak CCU is mocked** — need SteamCharts scraping or SteamDB API
2. **YouTube Buzz is mocked** — need YouTube Data API key
3. **Sparkline is simulated** — no historical review data stored between runs
4. **Revenue is an estimate** — Steam does not expose real sales data
5. **Recent review count capped at 300** — only 3 pages paginated for rate-limit safety
6. **No historical tracking** — each run is a snapshot, no time-series database

### Potential Enhancements
- `--watch` mode: auto-regenerate every N minutes
- Historical tracking: append timestamped JSON snapshots, plot trends
- Real SteamCharts scraping for CCU data
- YouTube Data API integration (requires API key)
- ITAD (IsThereAnyDeal) API for price history
- Comparative analysis: percentile rankings across games
- Add more games via CLI args: `python data_engine.py --add 12345 "Game Name"`

---

## How to Run

```bash
python data_engine.py
# Then open dashboard.html in browser
```
