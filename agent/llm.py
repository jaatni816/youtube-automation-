import logging
import os
import time

from agent.utils import load_config, get_env

log = logging.getLogger("shorts-agent.llm")


def _provider():
    cfg = load_config()
    return cfg.get("llm", {}).get("provider", "gemini")


def _model_name():
    cfg = load_config()
    lcfg = cfg.get("llm", {})
    env_var = lcfg.get("model_env", "GEMINI_MODEL")
    default = lcfg.get("default_model", "gemini-3.8-flash")
    return os.getenv(env_var, default)


def _groq_model_name():
    cfg = load_config()
    lcfg = cfg.get("groq", {})
    env_var = lcfg.get("model_env", "GROQ_MODEL")
    default = lcfg.get("default_model", "gemma2-9b-it")
    return os.getenv(env_var, default)


def _should_fallback(e):
    msg = str(e)
    return "503" in msg or "429" in msg or "rate" in msg.lower() or "unavailable" in msg.lower() or "timeout" in msg.lower() or "Timed out" in msg


def call_llm(prompt, max_tokens=1024):
    provider = _provider()
    model = _model_name()
    groq_model = _groq_model_name()
    cfg = load_config()
    max_retries = 2  # Never retry Gemini more than 2 times per call
    last_err = None

    # Try primary provider (Gemini first)
    for attempt in range(max_retries):
        try:
            if provider == "gemini":
                from google import genai
                client = genai.Client(api_key=get_env("GEMINI_API_KEY", required=True))
                resp = client.models.generate_content(model=model, contents=prompt)
                log.info("LLM provider: gemini (%s)", model)
                return resp.text
            elif provider == "anthropic":
                import anthropic
                client = anthropic.Anthropic(api_key=get_env("ANTHROPIC_API_KEY", required=True))
                msg = client.messages.create(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
                log.info("LLM provider: anthropic (%s)", model)
                return msg.content[0].text
            elif provider == "groq":
                from groq import Groq
                client = Groq(api_key=get_env("GROQ_API_KEY", required=True))
                resp = client.chat.completions.create(model=groq_model, messages=[{"role": "user", "content": prompt}], max_tokens=max_tokens)
                log.info("LLM provider: groq (%s)", groq_model)
                return resp.choices[0].message.content
            else:
                raise RuntimeError(f"Unknown LLM provider: {provider}")
        except Exception as e:
            last_err = e
            log.warning("llm attempt %d failed: %s", attempt + 1, repr(e))
            # Fallback to Groq on 503/429/timeout after 2 failed attempts
            if provider == "gemini" and attempt >= max_retries - 1 and _should_fallback(e):
                log.info("Falling back to Groq due to %s", repr(e))
                break
            time.sleep(1)

    # Fallback: try Groq immediately
    try:
        from groq import Groq
        client = Groq(api_key=get_env("GROQ_API_KEY", required=True))
        resp = client.chat.completions.create(model=groq_model, messages=[{"role": "user", "content": prompt}], max_tokens=max_tokens)
        log.info("LLM provider: groq (%s)", groq_model)
        return resp.choices[0].message.content
    except Exception as e:
        last_err = e
        log.warning("groq fallback failed: %s", repr(e))

    raise RuntimeError(f"LLM call failed: {last_err}")
