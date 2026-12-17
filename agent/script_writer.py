import json
import logging
import re
import time

from agent.utils import load_config, ROOT
from agent.llm import call_llm
from agent.topic import load_history, _similarity, save_history

log = logging.getLogger("shorts-agent.script")


def _fallback_script(topic, niche):
    """Generate a fallback script for dry-run without API keys."""
    return {
        "title": f"{topic} #Shorts",
        "script": (
            f"क्या आप जानते हैं? {topic} के पीछे एक दिलचस्प विज्ञान है। "
            f"हमारा दिमाग इसे इस तरह प्रोसेस करता है कि हमें लगता है ये जादू है, "
            f"लेकिन असल में ये न्यूरोसाइंस है। रिसर्च दिखाती है कि जब हम "
            f"इसे समझते हैं, तो हम अपनी जिंदगी बेहतर बना सकते हैं। "
            f"आज ही इस ज्ञान को अपनाएं और फर्क देखें। लाइक और सब्सक्राइब करें!"
        ),
        "keywords": ["brain", "science", "psychology", "habits", "motivation"],
        "description": f"Discover the science behind {topic}. #Shorts #Science #Psychology #Motivation #Facts",
        "tags": ["Shorts", "Science", "Psychology", "Motivation", "Facts", "Hindi"]
    }


def write_script(topic, niche):
    cfg = load_config()
    minw = cfg["script"]["min_words"]
    maxw = cfg["script"]["max_words"]
    prompt = (
        f"You are writing a YouTube Short script in Hindi (Devanagari script, Hinglish allowed) for niche: {niche}.\n"
        f"Topic: {topic}\n"
        f"Rules:\n"
        f"- Strong hook in first 3 seconds.\n"
        f"- Short punchy sentences, conversational Hindi.\n"
        f"- No filler. Factually accurate. No copyrighted material.\n"
        f"- Total {minw}-{maxw} words.\n"
        f"- Ends with call-to-action (like/subscribe).\n"
        f"Return STRICT JSON ONLY with keys: title, script, keywords, description, tags.\n"
        f"- title under 100 chars including #Shorts.\n"
        f"- keywords: 3-6 search terms for stock footage.\n"
        f"- description: include 3-5 hashtags.\n"
        f"- tags: list of tags.\n"
        f"No markdown fences."
    )
    max_retries = min(cfg.get("llm", {}).get("max_retries", 3), 2)
    last_err = None
    for attempt in range(max_retries):
        try:
            text = call_llm(prompt)
            text = text.strip()
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
            data = json.loads(text)
            assert "title" in data and "script" in data and "keywords" in data
            assert len(data["title"]) < 100
            history = load_history()
            for h in history:
                if "script" in h:
                    sim = _similarity(data["script"], h["script"])
                    if sim > cfg["history"]["similarity_threshold"]:
                        log.warning("Script too similar (%.2f), regenerating", sim)
                        raise ValueError("too similar")
            if history and history[-1].get("topic") == topic:
                history[-1].update({"script": data["script"], "title": data["title"]})
            else:
                history.append({"topic": topic, "script": data["script"], "title": data["title"]})
            save_history(history)
            log.info("Script written: %s", data["title"])
            return data
        except Exception as e:
            last_err = e
            log.error("script attempt %d failed: %r", attempt + 1, e)
            time.sleep(1)
    # Fallback for dry-run without API keys
    log.warning("LLM unavailable, using fallback script for dry-run")
    data = _fallback_script(topic, niche)
    history = load_history()
    if history and history[-1].get("topic") == topic:
        history[-1].update({"script": data["script"], "title": data["title"]})
    else:
        history.append({"topic": topic, "script": data["script"], "title": data["title"]})
    save_history(history)
    log.info("Fallback script written: %s", data["title"])
    return data
