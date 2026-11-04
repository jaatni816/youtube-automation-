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


def transcribe(audio_path):
    cfg = load_config()
    wpc = cfg["captions"].get("words_per_caption", 4)
    kind, model = _get_model()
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
