"""Provider-agnostic LLM wrapper (Gemini | Groq | OpenAI-compatible) using plain httpx."""
import json
import re
from typing import Optional
import httpx

from ..config import settings


def is_llm_configured() -> bool:
    return bool(settings.LLM_API_KEY and settings.LLM_PROVIDER)


def get_llm_status() -> dict:
    configured = is_llm_configured()
    return {
        "configured": configured,
        "mode": "llm" if configured else "retrieval_only",
        "provider": settings.LLM_PROVIDER if configured else "none",
        "model": settings.LLM_MODEL if configured else "none",
        "message": (
            f"Connected via {settings.LLM_PROVIDER} ({settings.LLM_MODEL})"
            if configured
            else "RETRIEVAL-ONLY MODE: No LLM_API_KEY configured. Excerpts and citations are returned without AI generation."
        ),
    }


def extract_json_object(raw_text: str) -> Optional[dict]:
    """Extract JSON object from raw LLM response (handles markdown code fences)."""
    if not raw_text:
        return None
    text = raw_text.strip()
    # Strip ```json ... ``` fences
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    # Fallback: find outermost { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def call_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    json_mode: bool = False,
    timeout: float = 45.0,
) -> str:
    """Call configured LLM provider and return raw assistant text."""
    if not is_llm_configured():
        raise RuntimeError("LLM_API_KEY is not configured (RETRIEVAL-ONLY MODE).")

    provider = settings.LLM_PROVIDER.lower()
    api_key = settings.LLM_API_KEY
    model = settings.LLM_MODEL

    if provider == "gemini":
        return _call_gemini(system_prompt, user_prompt, api_key, model, temperature, json_mode, timeout)
    if provider == "groq":
        return _call_openai_compat(
            base_url="https://api.groq.com/openai/v1",
            api_key=api_key,
            model=model or "llama-3.3-70b-versatile",
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=json_mode,
            timeout=timeout,
        )
    if provider == "openai-compatible":
        base_url = settings.LLM_BASE_URL.rstrip("/")
        if not base_url:
            raise RuntimeError("LLM_BASE_URL is required when LLM_PROVIDER=openai-compatible.")
        return _call_openai_compat(
            base_url=base_url,
            api_key=api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=json_mode,
            timeout=timeout,
        )

    raise RuntimeError(f"Unsupported LLM_PROVIDER: '{provider}'. Use gemini | groq | openai-compatible.")


def _call_gemini(
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    model: str,
    temperature: float,
    json_mode: bool,
    timeout: float,
) -> str:
    model_name = model or "gemini-2.0-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, params={"key": api_key}, json=payload)
    if resp.status_code >= 400:
        raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text[:400]}")
    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts).strip()


def _call_openai_compat(
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    json_mode: bool,
    timeout: float,
) -> str:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, headers=headers, json=payload)
    if resp.status_code >= 400:
        raise RuntimeError(f"LLM API error ({resp.status_code}): {resp.text[:400]}")
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("LLM returned no choices.")
    return (choices[0].get("message") or {}).get("content", "").strip()
