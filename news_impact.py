# -*- coding: utf-8 -*-
"""news_impact.py - possible-impact rating of ONE headline that the user types or pastes. No network, no news feed.

Rating: strong positive, positive, neutral, negative, strong negative. Transparent keyword rules with weights (the list
below can be audited). The result is a reading of the WORDS of the headline. It is not a prediction of the price and not
advice; the real market reaction can be the opposite. Rules adapted from the Market Intelligence Terminal project
(MIT licence).
"""
import re

# (pattern, weight, plain reason). Patterns run on lower-cased "title + description".
RULES: list[tuple[str, int, str]] = [
    # ---- strong positive
    (r"\brecord (high|profit|revenue|sales|quarter|order)", 3, "record result"),
    (r"\b(net )?profit (jumps|surges|soars|zooms|doubles|triples)\b", 3, "profit jumped"),
    (r"\bbeats? (street )?(estimates|expectations)", 2, "beat expectations"),
    (r"\b(bags?|wins?|secures?|receives?|bagged|won|secured) .{0,40}\b(order|contract|deal|project)s?\b", 2, "new order / contract"),
    (r"\b(upgrades?|upgraded)\b(?!.*down)", 2, "broker upgrade"),
    (r"\btarget (price )?(raised|hiked|increased)", 2, "target price raised"),
    (r"\b(buyback|bonus issue|bonus shares)\b", 2, "buyback / bonus"),
    (r"\b(usfda|fda|dcgi) (nod|approval|approves)|\bapproval from (usfda|fda)", 2, "regulatory approval"),
    (r"\b(acquires?|acquisition of|to acquire|merger with)\b", 1, "acquisition / merger"),
    (r"\b(dividend|interim dividend|final dividend)\b", 1, "dividend"),
    (r"\b(expansion|new plant|capacity addition|capex plan|launch(es|ed)?)\b", 1, "expansion / launch"),
    (r"\b(partnership|partners with|ties? up|collaborat|mou with)\b", 1, "partnership"),
    (r"\b(growth|grows|growing) \d", 1, "growth"),
    # ---- negative
    (r"\b(fraud|scam|forgery|embezzle|money laundering)\b", -3, "fraud allegation"),
    (r"\b(raid|raids|searched|search operation|ed probe|cbi probe|enforcement directorate)\b", -3, "raid / probe"),
    (r"\b(default(s|ed)?|insolvency|bankrupt|nclt admits)\b", -3, "default / insolvency"),
    (r"\bsebi (bans?|order|penalty|show.?cause|notice)", -2, "SEBI action"),
    (r"\b(ceo|md|cfo|chairman|managing director|chief executive)\b.{0,30}\b(resigns?|quits|steps down|resignation)", -2, "top executive quits"),
    (r"\b(resigns?|quits|steps down)\b.{0,30}\b(ceo|md|cfo|chairman)\b", -2, "top executive quits"),
    (r"\b(downgrades?|downgraded)\b", -2, "broker downgrade"),
    (r"\btarget (price )?(cut|lowered|slashed|reduced)", -2, "target price cut"),
    (r"\b(net loss|loss widens|swings? to (a )?loss|reports? loss)\b", -2, "loss"),
    (r"\bprofit (falls|drops|declines|slumps|plunges|tanks|dips|down)\b", -2, "profit fell"),
    (r"\bmiss(es|ed)? (street )?(estimates|expectations)", -2, "missed expectations"),
    (r"\b(warning letter|import alert|form 483|observations from usfda)\b", -2, "regulator warning"),
    (r"\b(penalty|fined|fine of)\b", -1, "penalty"),
    (r"\b(pledge[sd]?|pledging)\b", -1, "shares pledged"),
    (r"\b(strike|lockout|shutdown|fire at|accident|blast)\b", -2, "operational disruption"),
    (r"\b(promoters? sells?|promoter stake sale|block deal.{0,20}promoter)\b", -1, "promoter selling"),
]
# movement wording is COUNTED (two down-words outweigh one up-word); weights per occurrence
MOVES = [
    (r"\b(surges?|soars?|zooms?|skyrockets?|jumps?|rall(y|ies|ied))\b", 2, "'surge/jump/rally' wording"),
    (r"\b(rises?|gains?|climbs?|advances?|higher|up \d|outperforms?|top gainers?)\b", 1, "'rises/gains/higher' wording"),
    (r"\b(plunges?|crash(es)?|tanks?|slumps?|tumbles?|nosedives?|sinks?|crumbles?)\b", -2, "'plunge/crash/tumble' wording"),
    (r"\b(falls?|slides?|slid|declines?|drops?|dips?|slips?|lower|down \d|underperforms?|top losers?)\b", -1, "'falls/slides/lower' wording"),
]
MARKET_WIDE = re.compile(r"\b(sensex|nifty|stock market today|market (live|update|wrap)|markets? (close|open)|top gainers|top losers)\b", re.I)
ROUTINE = re.compile(
    r"trading window|analyst.{0,15}(meet|call)|investor meet|change in (corporate office|registered office|rta)|postal ballot|"
    r"voting results|newspaper publication|copy of newspaper|loss of share certificate|duplicate share|esop|esos|"
    r"compliance certificate|regulation 74|certificate under|book closure|record date|intimation of|"
    r"schedule of analyst|closure of trading|updates? on|clarification sought|reg\.? ?30", re.I)
PCT = re.compile(r"(\d{1,2}(?:\.\d+)?)\s?%")

LABELS = {2: "strong positive", 1: "positive", 0: "neutral", -1: "negative", -2: "strong negative"}
HI = {"strong positive": "Bahut positive", "positive": "Positive", "neutral": "Neutral",
      "negative": "Negative", "strong negative": "Bahut negative"}


def _short(company: str | None) -> str:
    if not company:
        return ""
    return re.sub(r"\b(limited|ltd|india|industries|company|corporation|services|of)\b\.?", "", company.lower()).strip()


def rate(title: str, description: str = "", source_kind: str = "news", company: str | None = None) -> dict:
    text = f"{title} {description}".lower()
    hits: list[tuple[int, str]] = []
    seen_reasons = set()
    for pat, w, reason in RULES:
        if re.search(pat, text) and reason not in seen_reasons:
            hits.append((w, reason))
            seen_reasons.add(reason)
    move = 0
    derivatives = bool(re.search(r"open interest|\boi\b|futures|options data|f&o", text))
    market_wide = bool(MARKET_WIDE.search(text)) and source_kind != "exchange_filing"
    short = _short(company)
    near = None
    if short and market_wide:
        # round-ups ("Top gainers and losers, X down 3%"): read the words right after the company's name
        m = re.search(re.escape(short) + r"[^.;]{0,40}", text)
        if m:
            seg = m.group(0)
            if re.search(r"gainers and losers|losers and gainers", seg):
                near = 0
            else:  # the first movement word after the company's name is the one about it
                w = re.search(r"\b(up|gains?|rises?|jumps?|surges?|rall(?:y|ies)|top gainers?|down|falls?|slides?|drops?|declines?|slips?|plunges?|top losers?)\b", seg)
                if w:
                    near = -1 if re.match(r"down|fall|slide|drop|decline|slip|plunge|top loser", w.group(1)) else 1
    if near is not None:
        move = near
        hits.append((0, {1: "named among gainers", -1: "named among fallers", 0: "mixed round-up"}[near]))
    elif not derivatives:  # price words about open interest / F&O data say nothing about the business
        lead = re.split(r"[;:|]| - ", title.lower(), maxsplit=1)[0]  # the headline's main clause carries the story
        for pat, w, reason in MOVES:
            n = len(re.findall(pat, text)) + len(re.findall(pat, lead))  # lead-clause words count double
            if n:
                move += w * n
                hits.append((0, reason + (f" x{n}" if n > 1 else "")))
    if re.search(r"\bweak(ness|er)?\b", text):
        move -= 1
        hits.append((0, "'weak' wording"))
    event = sum(w for w, _ in hits)
    # price wording alone is never "strong": that needs a real event (results, order, raid, resignation and so on)
    move = max(-2, min(2, move)) if event == 0 else max(-3, min(3, move))
    score = event + move
    if market_wide:  # index round-ups that merely mention the stock: never "strong"
        score = max(-1, min(1, score))
        hits.append((0, "market-wide headline"))
    m = PCT.search(text)
    if m and hits and abs(score) >= 1 and float(m.group(1)) >= 5:  # big moves strengthen the signal
        score += 1 if score > 0 else -1
        hits.append((0, f"big move ({m.group(1)}%)"))
    routine = bool(ROUTINE.search(text)) and abs(score) <= 1
    if routine:
        score = 0
    level = 2 if score >= 3 else 1 if score >= 1 else -2 if score <= -3 else -1 if score <= -1 else 0
    label = LABELS[level]
    return {
        "impact": label, "impact_hi": HI[label], "impact_score": score,
        "reasons": ["routine filing"] if routine else [r for _, r in hits] or ["no clear positive or negative signal"],
        "routine": routine, "market_wide": market_wide,
        "method": "keyword rules (interpretation, not a price prediction)",
    }


def mood(items: list[dict], now_ts: float) -> dict:
    """Overall news mood for a stock: recency-weighted average of item scores (last 14 days)."""
    num = den = 0.0
    counts = {k: 0 for k in LABELS.values()}
    for it in items:
        if it.get("routine") or it.get("repeated"):
            continue
        age_days = max(0.0, (now_ts - (it.get("published_ts") or now_ts)) / 86400)
        if age_days > 14:
            continue
        w = 1.0 / (1.0 + age_days / 3)  # last few days matter most
        num += w * max(-3, min(3, it["impact_score"]))
        den += w
        counts[it["impact"]] += 1
    if den == 0:
        return {"mood": "neutral", "mood_hi": HI["neutral"], "score": 0.0, "counts": counts, "considered": 0}
    avg = num / den
    lvl = 2 if avg >= 1.8 else 1 if avg >= 0.5 else -2 if avg <= -1.8 else -1 if avg <= -0.5 else 0
    return {"mood": LABELS[lvl], "mood_hi": HI[LABELS[lvl]], "score": round(avg, 2), "counts": counts,
            "considered": sum(counts.values())}
