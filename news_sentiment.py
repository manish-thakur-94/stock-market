from typing import Dict, List
from urllib.parse import quote_plus

try:
    import feedparser
except ImportError:  # pragma: no cover
    feedparser = None

try:
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    _ANALYZER = SentimentIntensityAnalyzer()
except ImportError:  # pragma: no cover
    _ANALYZER = None


def _clean_symbol_name(symbol: str) -> str:
    return symbol.replace(".NS", "").replace(".BO", "")


def fetch_stock_news_sentiment(symbol: str, max_items: int = 5) -> Dict:
    """Fetch recent RSS headlines for an NSE stock and score them locally with VADER.

    Returns dict with:
      - score: float in [-1.0, 1.0]
      - label: 'POSITIVE' | 'NEGATIVE' | 'NEUTRAL'
      - headlines: list of headline strings
    """
    if feedparser is None:
        return {"score": 0.0, "label": "NEUTRAL", "headlines": []}

    query = quote_plus(f"{_clean_symbol_name(symbol)} NSE stock India")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"

    try:
        feed = feedparser.parse(url)
        entries = feed.entries[:max_items]
    except Exception:
        return {"score": 0.0, "label": "NEUTRAL", "headlines": []}

    headlines: List[str] = [e.title for e in entries if getattr(e, "title", None)]
    if not headlines or _ANALYZER is None:
        return {"score": 0.0, "label": "NEUTRAL", "headlines": headlines}

    scores = [_ANALYZER.polarity_scores(h)["compound"] for h in headlines]
    avg_score = sum(scores) / len(scores)
    if avg_score >= 0.10:
        label = "POSITIVE"
    elif avg_score <= -0.10:
        label = "NEGATIVE"
    else:
        label = "NEUTRAL"

    return {
        "score": round(avg_score, 3),
        "label": label,
        "headlines": headlines[:3],
    }

