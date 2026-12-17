import logging
import shutil
import tempfile
from pathlib import Path

from agent.utils import load_config, ROOT, ensure_dirs
from agent.topic import pick_topic
from agent.script_writer import write_script
from agent.voice import generate_voiceover, get_duration
from agent.footage import fetch_footage
from agent.captions import transcribe
from agent.video import assemble

log = logging.getLogger("shorts-agent.pipeline")


def run_pipeline(upload=True, dry_run=False):
    ensure_dirs()
    cfg = load_config()
    niche = cfg["niche"]

    topic = pick_topic(niche)
    log.info("Topic: %s", topic)

    data = write_script(topic, niche)
    title = data["title"]
    script = data["script"]
    keywords = data["keywords"]
    description = data["description"]
    tags = data["tags"]

    tmp = Path(tempfile.mkdtemp(dir=ROOT / "temp" if (ROOT / "temp").exists() else ROOT))
    (ROOT / "temp").mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=ROOT / "temp"))
    audio_path = tmp / "voice.mp3"
    generate_voiceover(script, audio_path)
    dur = get_duration(audio_path)
    log.info("Voice duration: %.2f", dur)

    clips = fetch_footage(keywords, dur, tmp / "clips")
    captions, words = transcribe(audio_path)

    slug = "".join(c if c.isalnum() else "-" for c in title.lower())[:40].strip("-")
    stamp = __import__("datetime").datetime.now().strftime("%Y-%m-%d_%H%M")
    out_path = ROOT / "output" / f"{stamp}_{slug}.mp4"

    assemble(clips, str(audio_path), captions, out_path)

    # cleanup
    shutil.rmtree(tmp, ignore_errors=True)

    metadata = {"title": title, "description": description, "tags": tags}
    if dry_run or not upload:
        log.info("Dry run / no upload. Video at: %s", out_path)
        return str(out_path), metadata

    if cfg.get("review_mode", True) and not dry_run:
        # Only prompt in interactive mode (run-once), not in schedule
        import sys
        if sys.stdin.isatty():
            ans = input(f"Upload? (y/n/regenerate) video={out_path}: ").strip().lower()
            if ans != "y":
                log.info("Upload skipped by user.")
                return str(out_path), metadata
        else:
            log.info("Non-interactive mode, skipping review prompt.")

    from agent.uploader import upload_video
    vid = upload_video(str(out_path), metadata)
    log.info("Uploaded: %s", vid)
    return str(out_path), metadata
