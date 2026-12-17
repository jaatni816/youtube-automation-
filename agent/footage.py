import logging
import os
import time
from pathlib import Path

import requests

from agent.utils import load_config, get_env, ROOT

log = logging.getLogger("shorts-agent.footage")


def _create_test_clip(out_dir, idx, duration=4):
    """Create a simple test clip for dry-run when no Pixabay API key."""
    try:
        from moviepy.editor import ColorClip
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / f"test_clip_{idx}.mp4"
        colors = [(255, 100, 100), (100, 255, 100), (100, 100, 255), (255, 255, 100), (255, 100, 255)]
        color = colors[idx % len(colors)]
        clip = ColorClip(size=(1080, 1920), color=color, duration=duration)
        clip.write_videofile(str(dst), fps=30, codec="libx264", audio_codec="aac", logger=None)
        clip.close()
        return str(dst)
    except Exception as e:
        log.warning("Failed to create test clip: %s", e)
        return None


def search_pixabay(keyword, per_page=5):
    cfg = load_config()
    api_key = get_env("PIXABAY_API_KEY", required=False)
    if not api_key:
        log.info("No PIXABAY_API_KEY, skipping Pixabay search")
        return []
    url = "https://pixabay.com/api/videos/"
    params = {"key": api_key, "q": keyword, "per_page": per_page, "orientation": "portrait", "safesearch": "true"}
    max_retries = min(cfg.get("pixabay", {}).get("max_retries", 3), 2)
    for attempt in range(max_retries):
        try:
            r = requests.get(url, params=params, timeout=15)
            r.raise_for_status()
            return r.json().get("hits", [])
        except Exception as e:
            log.warning("pixabay search attempt %d failed: %s", attempt + 1, e)
            if attempt < max_retries - 1:
                time.sleep(1)
    return []


def download_clip(video_obj, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Pixabay video_obj has 'videos' dict with quality options (tiny, small, medium, large)
    videos = video_obj.get("videos", {})
    # Prefer medium, then small, then large, then tiny for portrait mobile-friendly size
    quality_order = ["medium", "small", "large", "tiny"]
    chosen = None
    for q in quality_order:
        if q in videos:
            v = videos[q]
            if v.get("width", 0) < v.get("height", 0) or v.get("height", 0) > v.get("width", 0):
                chosen = v
                break
    if not chosen:
        # fallback: any available quality
        for q in quality_order:
            if q in videos:
                chosen = videos[q]
                break
    if not chosen:
        raise RuntimeError("No video files available in Pixabay result")
    url = chosen["url"]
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
    buffer = cfg.get("pixabay", {}).get("clips_needed_buffer", 1.5)
    needed = total_duration * buffer
    collected = []
    seen_ids = set()
    clip_len = 4
    for kw in keywords:
        if sum(c.get("duration", clip_len) for c in collected) >= needed:
            break
        videos = search_pixabay(kw, per_page=cfg["footage"].get("clips_per_keyword", 2) * 2)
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
        log.info("No footage from Pixabay, creating test clips for dry-run")
        test_clip_dur = 10  # longer clips = fewer to encode
        for i in range(int(needed / test_clip_dur) + 2):
            path = _create_test_clip(temp_dir, i, test_clip_dur)
            if path:
                collected.append({"path": path, "duration": test_clip_dur, "id": f"test_{i}"})
    if not collected:
        raise RuntimeError("No footage collected from Pixabay and test clip creation failed")
    log.info("Collected %d clips", len(collected))
    return collected
