import logging
import os
import time
from pathlib import Path

import requests

from agent.utils import load_config, get_env, ROOT

log = logging.getLogger("shorts-agent.footage")


def _create_test_clip(out_dir, idx, duration=4):
    """Create a simple test clip for dry-run when no Pexels API key."""
    try:
        from moviepy.editor import ColorClip
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / f"test_clip_{idx}.mp4"
        # Create a simple color clip (vertical 1080x1920)
        colors = [(255, 100, 100), (100, 255, 100), (100, 100, 255), (255, 255, 100), (255, 100, 255)]
        color = colors[idx % len(colors)]
        clip = ColorClip(size=(1080, 1920), color=color, duration=duration)
        clip.write_videofile(str(dst), fps=30, codec="libx264", audio_codec="aac", logger=None)
        clip.close()
        return str(dst)
    except Exception as e:
        log.warning("Failed to create test clip: %s", e)
        return None


def search_pexels(keyword, per_page=5):
    cfg = load_config()
    api_key = get_env("PEXELS_API_KEY", required=False)
    if not api_key:
        log.info("No PEXELS_API_KEY, skipping Pexels search")
        return []
    url = "https://api.pexels.com/videos/search"
    params = {"query": keyword, "orientation": "portrait", "per_page": per_page, "size": "medium"}
    headers = {"Authorization": api_key}
    max_retries = min(cfg["pexels"].get("max_retries", 3), 2)
    for attempt in range(max_retries):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=15)
            r.raise_for_status()
            return r.json().get("videos", [])
        except Exception as e:
            log.warning("pexels search attempt %d failed: %s", attempt + 1, e)
            if attempt < max_retries - 1:
                time.sleep(1)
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
    r = requests.get(url, stream=True, timeout=30)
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
                clip_duration = min(v.get("duration", clip_len), 5)
                collected.append({"path": path, "duration": clip_duration, "id": v["id"]})
                if sum(c.get("duration", clip_len) for c in collected) >= needed:
                    break
            except Exception as e:
                log.warning("download failed: %s", e)
    if not collected:
        # Fallback: create test clips for dry-run
        log.info("No footage from Pexels, creating test clips for dry-run")
        for i in range(int(needed / clip_len) + 2):
            path = _create_test_clip(temp_dir, i, clip_len)
            if path:
                collected.append({"path": path, "duration": clip_len, "id": f"test_{i}"})
    if not collected:
        raise RuntimeError("No footage collected from Pexels and test clip creation failed")
    log.info("Collected %d clips", len(collected))
    return collected
