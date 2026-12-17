import logging
from pathlib import Path

from agent.utils import load_config, ROOT

log = logging.getLogger("shorts-agent.captions")

_model_cache = {}


def _get_model():
    cfg = load_config()
    try:
        from faster_whisper import WhisperModel
    except Exception:
        import whisper
        return ("openai", whisper.load_model("base"))
    if "fw" not in _model_cache:
        _model_cache["fw"] = WhisperModel("base", device="cpu", compute_type="int8")
    return ("faster", _model_cache["fw"])


def _fallback_captions(audio_path):
    """Generate fallback captions for dry-run when transcription fails."""
    try:
        from moviepy.editor import AudioFileClip
        clip = AudioFileClip(str(audio_path))
        duration = clip.duration
        clip.close()
    except Exception:
        duration = 30
    # Create simple fallback captions every 3 seconds
    words = []
    for i in range(int(duration / 3) + 1):
        start = i * 3
        end = min(start + 3, duration)
        words.append({"word": f"word{i}", "start": start, "end": end})
    wpc = 4
    captions = []
    i = 0
    while i < len(words):
        chunk = words[i:i + wpc]
        if not chunk:
            break
        captions.append({
            "start": chunk[0]["start"],
            "end": chunk[-1]["end"],
            "words": chunk,
        })
        i += wpc
    log.warning("Using fallback captions for dry-run")
    return captions, words


def transcribe(audio_path):
    cfg = load_config()
    wpc = cfg["captions"].get("words_per_caption", 4)
    kind, model = _get_model()
    try:
        segments_out = []
        if kind == "faster":
            segments, info = model.transcribe(str(audio_path), word_timestamps=True)
            words = []
            for seg in segments:
                for w in (seg.words or []):
                    words.append({"word": w.word.strip(), "start": w.start, "end": w.end})
        else:
            res = model.transcribe(str(audio_path), word_timestamps=True)
            words = []
            for seg in res.get("segments", []):
                for w in seg.get("words", []):
                    words.append({"word": w["word"].strip(), "start": w["start"], "end": w["end"]})
    except Exception as e:
        log.warning("Transcription failed, using fallback: %s", e)
        return _fallback_captions(audio_path)
    # group into captions of wpc words
    captions = []
    i = 0
    while i < len(words):
        chunk = words[i:i + wpc]
        if not chunk:
            break
        captions.append({
            "start": chunk[0]["start"],
            "end": chunk[-1]["end"],
            "words": chunk,
        })
        i += wpc
    log.info("Transcribed %d words into %d captions", len(words), len(captions))
    return captions, words
