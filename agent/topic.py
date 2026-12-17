import json
import logging
import re
import time
from pathlib import Path

from agent.utils import ROOT, load_config
from agent.llm import call_llm

log = logging.getLogger("shorts-agent.topic")


def _history_path():
    cfg = load_config()
    return ROOT / cfg["history"]["path"]


def load_history():
    p = _history_path()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_history(items):
    p = _history_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _similarity(a, b):
    a = set(a.lower().split())
    b = set(b.lower().split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def pick_topic(niche):
    cfg = load_config()
    history = load_history()
    past = [h.get("topic", "") for h in history]
    prompt = (
        f"Give me 10 fresh, engaging YouTube Shorts topic ideas for the niche: {niche}. "
        f"Return ONLY a JSON array of 10 short topic strings. No markdown, no explanation."
    )
    max_retries = min(cfg.get("llm", {}).get("max_retries", 3), 2)
    last_err = None
    ideas = None
    for attempt in range(max_retries):
        try:
            text = call_llm(prompt)
            text = text.strip()
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
            ideas = json.loads(text)
            break
        except Exception as e:
            last_err = e
            log.error("topic attempt %d failed: %r", attempt + 1, e)
            time.sleep(1)
    if ideas is None:
        # Fallback for dry-run without API keys
        log.warning("LLM unavailable, using fallback topic for dry-run")
        fallback_topics = [
            "The power of habit stacking",
            "Why your brain loves novelty",
            "The 2-minute rule for productivity",
            "How dopamine actually works",
            "Micro-habits that change everything",
            "The science of small wins",
            "Why multitasking fails",
            "The art of saying no",
            "Sleep cycles and performance",
            "Morning sunlight benefits"
        ]
        for idea in fallback_topics:
            if all(_similarity(idea, p) < cfg["history"]["similarity_threshold"] for p in past):
                history.append({"topic": idea, "timestamp": time.time()})
                save_history(history)
                log.info("Picked fallback topic: %s", idea)
                return idea
        best = fallback_topics[0]
        history.append({"topic": best, "timestamp": time.time()})
        save_history(history)
        return best
    threshold = cfg["history"]["similarity_threshold"]
    for idea in ideas:
        if all(_similarity(idea, p) < threshold for p in past):
            history.append({"topic": idea, "timestamp": time.time()})
            save_history(history)
            log.info("Picked topic: %s", idea)
            return idea
    best = min(ideas, key=lambda i: max((_similarity(i, p) for p in past), default=0))
    history.append({"topic": best, "timestamp": time.time()})
    save_history(history)
    return best
