import logging
import os
import random
import shutil
from datetime import datetime
from pathlib import Path

from moviepy.editor import (
    VideoFileClip, AudioFileClip, TextClip, CompositeVideoClip,
    concatenate_videoclips, ColorClip, afx,
)
from PIL import Image

from agent.utils import load_config, ROOT
from agent.captions import transcribe

log = logging.getLogger("shorts-agent.video")

FONT_CANDIDATES = [
    str(ROOT / "assets" / "fonts" / "NotoSansDevanagari-Bold.ttf"),
    "Noto Sans Devanagari",
    "NotoSansDevanagari",
]


def _find_font():
    for c in FONT_CANDIDATES:
        if os.path.exists(c):
            return c
    # try system
    return "Arial"


def _resize_crop(clip, w, h):
    # scale to cover then crop center
    clip = clip.resize(height=h) if clip.h / clip.w < h / w else clip.resize(width=w)
    # crop
    x_center = clip.w / 2
    y_center = clip.h / 2
    x1 = x_center - w / 2
    y1 = y_center - h / 2
    return clip.crop(x1=x1, y1=y1, x2=x1 + w, y2=y1 + h)


def assemble(fottage_clips, audio_path, captions, out_path):
    cfg = load_config()
    vcfg = cfg["video"]
    W, H, FPS = vcfg["width"], vcfg["height"], vcfg["fps"]
    voice_dur = __import__("agent.voice", fromlist=["get_duration"]).get_duration(audio_path)
    target = voice_dur + vcfg["trailing_seconds"]
    if target > vcfg["max_seconds"]:
        target = vcfg["max_seconds"]

    # build footage sequence
    clips = []
    total = 0
    used = set()
    clip_len_target = 4
    idx = 0
    pool = list(fottage_clips)
    random.shuffle(pool)
    while total < target and pool:
        c = pool[idx % len(pool)]
        idx += 1
        if c["path"] in used:
            continue
        used.add(c["path"])
        try:
            vc = VideoFileClip(c["path"])
        except Exception as e:
            log.warning("bad clip %s: %s", c["path"], e)
            continue
        vc = _resize_crop(vc, W, H)
        # trim clip to 3-5 sec
        dur = min(max(3, c.get("duration", 4)), 5)
        if vc.duration < dur:
            dur = vc.duration
        vc = vc.subclip(0, dur).set_fps(FPS)
        clips.append(vc)
        total += dur
        if len(used) >= len(pool):
            break

    if not clips:
        raise RuntimeError("No usable video clips")
    video = concatenate_videoclips(clips, method="compose")
    if video.duration > target:
        video = video.subclip(0, target)
    elif video.duration < target:
        # loop last frame via color? pad with last clip freeze
        pass

    # audio
    voice = AudioFileClip(audio_path)
    voice = voice.subclip(0, min(voice.duration, target))
    video = video.set_audio(voice)

    # music
    music_dir = ROOT / "assets" / "music"
    tracks = list(music_dir.glob("*.mp3")) + list(music_dir.glob("*.wav"))
    if tracks:
        track = random.choice(tracks)
        try:
            music = AudioFileClip(str(track)).volumex(cfg["music"]["volume"])
            if music.duration < target:
                # loop
                loops = int(target / music.duration) + 1
                from moviepy.editor import concatenate_audioclips
                music = concatenate_audioclips([music] * loops).subclip(0, target)
            else:
                music = music.subclip(0, target)
            from moviepy.editor import CompositeAudioClip
            video = video.set_audio(CompositeAudioClip([voice, music]))
        except Exception as e:
            log.warning("music failed: %s", e)
    else:
        log.warning("No music tracks in assets/music/; skipping music.")

    # captions
    font = _find_font()
    txt_clips = []
    for cap in captions:
        phrase = " ".join(w["word"] for w in cap["words"])
        try:
            tc = TextClip(
                phrase, fontsize=62, font=font, color="white", stroke_color="black",
                stroke_width=3, method="caption", size=(W - 120, None),
            ).set_position(("center", H * 0.72)).set_start(cap["start"]).set_end(min(cap["end"], target))
            txt_clips.append(tc)
        except Exception as e:
            log.warning("text clip failed: %s", e)
    if txt_clips:
        video = CompositeVideoClip([video] + txt_clips)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    video.write_videofile(str(out_path), fps=FPS, codec="libx264", audio_codec="aac",
                          preset="medium", threads=2, logger=None)
    # cleanup
    video.close()
    voice.close()
    for c in clips:
        c.close()
    log.info("Video written: %s", out_path)
    return str(out_path)
