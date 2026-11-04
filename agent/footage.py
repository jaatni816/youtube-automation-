import logging
import os
import time
from pathlib import Path

import requests

from agent.utils import load_config, get_env, ROOT

log = logging.getLogger("shorts-agent.footage")


def search_pexels(keyword, per_page=5):
    cfg = load_config()
    api_key = get_env("PEXELS_API_KEY", required=True)
    url = "https://api.pexels.com/videos/search"
    params = {"query": keyword, "orientation": "portrait", "per_page": per_page, "size": "medium"}
    headers = {"Authorization": api_key}
    for attempt in range(cfg["pexels"]["max_retries"]):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=30)
            r.raise_for_status()
            return r.json().get("videos", [])
        except Exception as e:
            log.warning("pexels search attempt %d failed: %s", attempt + 1, e)
            time.sleep(2 ** attempt)
    return []


def download_clip(video_obj, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # pick portrait file with highest resolution under reasonable size
    files = video_obj.get("video_files", [])
    portrait = [f for f in files if f.get("width", 0) < f.get("height", 0) or f.get("height", 0) > f.get("width", 0)]
    if not portrait:
        portrait = files
    # choose highest height
    chosen = max(portrait, key=lambda f: f.get("height", 0))
    url = chosen["link"]
    dst = out_dir / f"clip_{video_obj['id']}.mp4"
    if dst.exists():
        return str(dst)
    r = requests.get(url, stream=True, timeout=120)
    r.raise_for_status()
    with open(dst, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)
    return str(dst)


def fetch_footage(keywords, total_duration, temp_dir):
    cfg = load_config()
    temp_dir = Path(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)
    buffer = cfg["pexels"].get("clips_needed_buffer", 1.5)
    needed = total_duration * buffer
    collected = []
    seen_ids = set()
    clip_len = 4
    for kw in keywords:
        if sum(c.get("duration", clip_len) for c in collected) >= needed:
            break
        videos = search_pexels(kw, per_page=cfg["footage"].get("clips_per_keyword", 2) * 2)
        for v in videos:
            if v["id"] in seen_ids:
                continue
            seen_ids.add(v["id"])
            try:
                path = download_clip(v, temp_dir)
                collected.append({"path": path, "duration": v.get("duration", clip_len), "id": v["id"]})
                if sum(c.get("duration", clip_len) for c in collected) >= needed:
                    break
            except Exception as e:
                log.warning("download failed: %s", e)
    if not collected:
        raise RuntimeError("No footage collected from Pexels")
    log.info("Collected %d clips", len(collected))
    return collected
