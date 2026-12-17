import os
import sys
import logging
import shutil
import yaml
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"
ENV_PATH = ROOT / ".env"

load_dotenv(ENV_PATH)


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def setup_logging(config):
    level = getattr(logging, config.get("logging", {}).get("level", "INFO"))
    log_file = ROOT / config.get("logging", {}).get("file", "logs/agent.log")
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ]
    for h in handlers:
        if isinstance(h, logging.StreamHandler):
            try:
                h.stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    logging.basicConfig(level=level, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s", handlers=handlers)
    return logging.getLogger("shorts-agent")


def check_ffmpeg():
    if shutil.which("ffmpeg") is not None:
        return True
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        os.environ["FFMPEG_BINARY"] = exe
        os.environ["IMAGEIO_FFMPEG_EXE"] = exe
        # add to PATH
        os.environ["PATH"] = os.path.dirname(exe) + os.pathsep + os.environ.get("PATH", "")
        return True
    except Exception:
        print("ERROR: ffmpeg not found.")
        print("Install:")
        print("  Windows: winget install Gyan.FFmpeg  OR  choco install ffmpeg")
        print("  Mac: brew install ffmpeg")
        print("  Linux: sudo apt install ffmpeg")
        sys.exit(1)


def check_imagemagick():
    """Check if ImageMagick is available for TextClip."""
    if shutil.which("magick") is not None or shutil.which("convert") is not None:
        return True
    try:
        import imageio.plugins.imagemagick
        return True
    except Exception:
        pass
    print("WARNING: ImageMagick not found. TextClip may fail.")
    print("Install:")
    print("  Windows: winget install ImageMagick.ImageMagick  OR  choco install imagemagick")
    print("  Mac: brew install imagemagick")
    print("  Linux: sudo apt install imagemagick")
    return False


def ensure_dirs():
    for d in ["output", "logs", "data", "assets/music", "temp"]:
        (ROOT / d).mkdir(parents=True, exist_ok=True)


def get_env(key, default=None, required=False):
    val = os.getenv(key, default)
    if required and not val:
        raise RuntimeError(f"Missing required env var: {key}")
    return val
