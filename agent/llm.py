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
    default = lcfg.get("default_model", "gemini-2.0-flash")
    return os.getenv(env_var, default)


def call_llm(prompt, max_tokens=1024):
    provider = _provider()
    model = _model_name()
    cfg = load_config()
    max_retries = cfg.get("claude", {}).get("max_retries", 3)
    last_err = None
    for attempt in range(max_retries):
        try:
            if provider == "gemini":
                from google import genai
                client = genai.Client(api_key=get_env("GEMINI_API_KEY", required=True))
                resp = client.models.generate_content(model=model, contents=prompt)
                return resp.text
            elif provider == "anthropic":
                import anthropic
                client = anthropic.Anthropic(api_key=get_env("ANTHROPIC_API_KEY", required=True))
                msg = client.messages.create(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
                return msg.content[0].text
            elif provider == "groq":
                from groq import Groq
                client = Groq(api_key=get_env("GROQ_API_KEY", required=True))
                resp = client.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}], max_tokens=max_tokens)
                return resp.choices[0].message.content
            else:
                raise RuntimeError(f"Unknown LLM provider: {provider}")
        except Exception as e:
            last_err = e
            log.warning("llm attempt %d failed: %s", attempt + 1, repr(e))
            # backoff for 429
            sleep = 2 ** attempt
            if "429" in str(e) or "rate" in str(e).lower():
                sleep = max(sleep, 10)
            time.sleep(sleep)
    raise RuntimeError(f"LLM call failed: {last_err}")
