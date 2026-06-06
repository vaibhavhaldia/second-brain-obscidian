"""
Keyword-first classifier. Zero cost for 90%+ of conversations.
Haiku fallback only when confidence is below threshold.
"""

import re
import os
from typing import Optional

DOMAINS = {
    "career-tech": [
        r"\b(python|javascript|typescript|rust|golang|sql|api|backend|frontend|docker|kubernetes|"
        r"llm|model|deploy|debug|code|function|class|algorithm|data.?struct|machine.?learn|"
        r"neural|transformer|embedding|vector|database|git|linux|bash|terminal|server|cloud|"
        r"aws|gcp|azure|microservice|devops|ci.?cd|regex|async|concurren|latency|throughput|"
        r"architecture|system.?design|leetcode|dsa|interview)\b",
    ],
    "career-stem": [
        r"\b(physics|chemistry|math|calculus|algebra|geometry|trigonometry|theorem|proof|"
        r"mechanics|thermodynamics|electro|quantum|optics|organic|inorganic|mole|reaction|"
        r"equation|formula|derivative|integral|matrix|vector\s+space|eigenvalue|topology|"
        r"statistics|probability|set.?theory|number.?theory|olympiad|jee|neet|stem|"
        r"biology|genetics|cell|evolution|periodic|element|compound)\b",
    ],
    "routine-lifestyle": [
        r"\b(habit|sleep|wake|morning|night|routine|schedule|workout|gym|meditation|journal|"
        r"productivity|focus|deep.?work|time.?block|pomodoro|goal|plan|week|daily|mental|"
        r"health|stress|anxiety|mindset|motivation|discipline|consistency|procrastinat)\b",
    ],
    "food": [
        r"\b(recipe|cook|ingredient|meal|breakfast|lunch|dinner|snack|diet|nutrition|calor|"
        r"protein|carb|fat|vitamin|restaurant|cuisine|spice|marinate|bake|fry|boil|"
        r"vegan|vegetarian|keto|intermittent|fast|supplement|macro|micro.?nutrient)\b",
    ],
}

MISC_SUBCLUSTER_PATTERNS = [
    (r"\b(travel|trip|flight|hotel|visa|country|city|map|itinerary)\b", "misc-travel"),
    (r"\b(book|novel|read|author|fiction|non.?fiction|philosophy|stoic|essay)\b", "misc-reading"),
    (r"\b(movie|series|anime|game|music|art|design|creative|film|watch)\b", "misc-entertainment"),
    (r"\b(finance|invest|stock|crypto|budget|tax|saving|wealth|portfolio)\b", "misc-finance"),
    (r"\b(relation|friend|family|social|communication|conflict|emotion|feel)\b", "misc-personal"),
]


def _score(text: str, patterns: list[str]) -> int:
    text = text.lower()
    return sum(len(re.findall(p, text, re.IGNORECASE)) for p in patterns)


def classify(title: str, summary: str, confidence_threshold: int = 3) -> tuple[str, float]:
    """
    Returns (domain_slug, confidence_0_to_1).
    confidence < 0.4 means LLM fallback is warranted.
    """
    combined = f"{title} {summary}"
    scores = {domain: _score(combined, pats) for domain, pats in DOMAINS.items()}
    best_domain = max(scores, key=scores.get)
    best_score = scores[best_domain]

    if best_score == 0:
        # Try misc sub-clusters
        for pattern, label in MISC_SUBCLUSTER_PATTERNS:
            if re.search(pattern, combined, re.IGNORECASE):
                return label, 0.5
        return "misc", 0.3

    total = sum(scores.values()) or 1
    confidence = min(best_score / confidence_threshold, 1.0) * (best_score / total)
    return best_domain, round(confidence, 2)


def classify_with_llm_fallback(title: str, summary: str) -> str:
    domain, conf = classify(title, summary)
    if conf >= 0.35:
        return domain

    # Haiku fallback — only called for ambiguous cases
    try:
        import anthropic
        client = anthropic.Anthropic()
        domains_list = ", ".join(list(DOMAINS.keys()) + ["misc-travel", "misc-reading",
                                  "misc-entertainment", "misc-finance", "misc-personal", "misc"])
        resp = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=20,
            messages=[{
                "role": "user",
                "content": (
                    f"Classify this conversation into exactly one domain.\n"
                    f"Title: {title}\nSummary: {summary[:300]}\n"
                    f"Domains: {domains_list}\n"
                    f"Reply with only the domain slug."
                )
            }]
        )
        return resp.content[0].text.strip().lower().replace(" ", "-")
    except Exception:
        return domain
