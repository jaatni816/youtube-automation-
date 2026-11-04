import asyncio
import logging
import os
import time
from pathlib import Path

import edge_tts

from agent.utils import load_config, get_env, ROOT

log = logging.getLogger("shorts-agent.voice")


async def _edge_tts(text, voice, out_path):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(out_path))


def generate_voiceover(script_text, out_path):
    cfg = load_config()
    vcfg = cfg["voice"]
    provider = vcfg.get("provider", "edge")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if provider == "elevenlabs" and get_env("ELEVENLABS_API_KEY"):
        try:
            import requests
            api_key = get_env("ELEVENLABS_API_KEY")
            voice_id = vcfg.get("elevenlabs_voice_id") or "21m00Tcm4TlvDq8ikWAM"
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
            headers = {"xi-api-key": api_key, "Content-Type": "application/json"}
            payload = {"text": script_text, "model_id": "eleven_multilingual_v2"}
            r = requests.post(url, json=payload, headers=headers, timeout=120)
            r.raise_for_status()
            out_path.write_bytes(r.content)
            log.info("ElevenLabs voiceover generated")
            return str(out_path)
        except Exception as e:
            log.warning("ElevenLabs failed, falling back to edge-tts: %s", e)

    voice = vcfg.get("edge_voice", "hi-IN-MadhurNeural")
    voice = os.getenv("EDGE_VOICE", voice)
    asyncio.run(_edge_tts(script_text, voice, out_path))
    log.info("edge-tts voiceover generated with %s", voice)
    return str(out_path)


def get_duration(audio_path):
    try:
        from moviepy.editor import AudioFileClip
        clip = AudioFileClip(str(audio_path))
        dur = clip.duration
        clip.close()
        return dur
    except Exception:
        # fallback via ffprobe
        import subprocess, json
        out = subprocess.check_output(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(audio_path)],
            stderr=subprocess.DEVNULL,
        )
        info = json.loads(out)
        return float(info["format"]["duration"])
