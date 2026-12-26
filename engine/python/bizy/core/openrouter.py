"""Minimal OpenRouter client with retries, JSON parsing, and hard spending cap."""

from __future__ import annotations

import json
import re
import threading
import time

import requests

API = "https://openrouter.ai/api/v1"
AUDIO_TOKENS_PER_SEC = 25
PCM_RATE = 24_000
PCM_BYTES_PER_SEC = PCM_RATE * 2
RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}


class BudgetExceeded(RuntimeError):
    """Raised when estimated or remote OpenRouter spending exceeds max_cost."""


class APIError(RuntimeError):
    def __init__(self, status: int, body: str):
        super().__init__(f"OpenRouter {status}: {body[:600]}")
        self.status = status


class OpenRouter:
    def __init__(self, api_key: str, max_cost: float):
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY is missing (add it to .env)")
        self.max_cost = max_cost
        self.spent = 0.0
        self._lock = threading.Lock()
        self.s = requests.Session()
        self.s.headers.update(
            {
                "Authorization": f"Bearer {api_key}",
                "HTTP-Referer": "https://github.com/Amirmahdiii82/podcast",
                "X-Title": "bizy-studio",
            }
        )
        self._prices: dict[str, dict[str, float]] = {}
        self.baseline_usage = self.key_usage()

    def key_info(self) -> dict | None:
        try:
            r = self.s.get(f"{API}/key", timeout=30)
            r.raise_for_status()
            return r.json().get("data")
        except Exception:
            return None

    def key_usage(self) -> float | None:
        info = self.key_info()
        try:
            return float(info["usage"]) if info else None
        except (KeyError, TypeError, ValueError):
            return None

    def remote_spent(self) -> float | None:
        if self.baseline_usage is None:
            return None
        now = self.key_usage()
        return None if now is None else now - self.baseline_usage

    def charge(self, amount: float) -> None:
        with self._lock:
            self.spent += amount
            if self.spent > self.max_cost:
                raise BudgetExceeded(
                    f"spending cap reached: ~${self.spent:.3f} > ${self.max_cost:.2f}"
                )

    def check_remote(self) -> None:
        remote = self.remote_spent()
        if remote is not None:
            with self._lock:
                self.spent = max(self.spent, remote)
            if remote > self.max_cost:
                raise BudgetExceeded(
                    f"spending cap reached on OpenRouter: ${remote:.3f} > ${self.max_cost:.2f}"
                )

    def prices(self, model: str) -> dict[str, float]:
        if not self._prices:
            for q in ("", "?output_modalities=speech"):
                try:
                    data = requests.get(f"{API}/models{q}", timeout=30).json()["data"]
                except Exception:
                    continue
                for m in data:
                    self._prices[m["id"]] = {
                        k: float(v) for k, v in (m.get("pricing") or {}).items() if _is_number(v)
                    }
        return self._prices.get(model, {})

    def _post(self, path: str, payload: dict, timeout: int = 300) -> requests.Response:
        delay = 4.0
        for attempt in range(6):
            try:
                r = self.s.post(f"{API}{path}", json=payload, timeout=timeout)
            except requests.RequestException as e:
                if attempt == 5:
                    raise
                print(f"  ! network error ({e.__class__.__name__}), retrying in {delay:.0f}s")
                time.sleep(delay)
                delay = min(delay * 2, 60)
                continue
            if r.status_code in RETRY_STATUS and attempt < 5:
                wait = _retry_after(r) or delay
                print(f"  ! HTTP {r.status_code}, retrying in {wait:.0f}s")
                time.sleep(wait)
                delay = min(delay * 2, 60)
                continue
            if r.status_code >= 400:
                raise APIError(r.status_code, r.text)
            return r
        raise RuntimeError("unreachable")

    def chat(
        self,
        model: str,
        messages: list,
        *,
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        reasoning: str | None = "low",
    ) -> str:
        payload: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "usage": {"include": True},
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if reasoning:
            payload["reasoning"] = {"effort": reasoning, "exclude": True}

        for _ in range(3):
            data = self._post("/chat/completions", payload).json()
            if "error" in data:
                raise APIError(data["error"].get("code", 0), json.dumps(data["error"]))
            usage = data.get("usage") or {}
            self.charge(float(usage.get("cost") or self._chat_cost(model, usage)))
            choice = data["choices"][0]
            content = (choice.get("message") or {}).get("content") or ""
            if content.strip():
                return content
            print(f"  ! empty response (finish_reason={choice.get('finish_reason')}), retrying")
        raise RuntimeError(f"{model} returned empty responses")

    def chat_json(self, model: str, messages: list, **kw) -> dict:
        last_err = None
        for _ in range(3):
            text = self.chat(model, messages, json_mode=True, **kw)
            try:
                return parse_json(text)
            except ValueError as e:
                last_err = e
                print("  ! model returned invalid JSON, retrying")
        raise RuntimeError(f"could not get valid JSON from {model}: {last_err}")

    def _chat_cost(self, model: str, usage: dict) -> float:
        p = self.prices(model)
        return usage.get("prompt_tokens", 0) * p.get("prompt", 0) + usage.get(
            "completion_tokens", 0
        ) * p.get("completion", 0)

    def tts(self, model: str, text: str, voice: str, style: str | None = None) -> bytes:
        payload: dict = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": "pcm",
        }
        if style:
            payload["provider"] = {
                "options": {"google-ai-studio": {"speech_metadata": {"style": style}}}
            }
        for _ in range(3):
            try:
                audio = self._post("/audio/speech", payload, timeout=180).content
            except APIError as e:
                if e.status == 400 and "provider" in payload:
                    payload.pop("provider")
                    continue
                raise
            if len(audio) % 2:
                audio = audio[:-1]
            self.charge(self.tts_cost(model, text, len(audio) / PCM_BYTES_PER_SEC))
            if len(audio) > PCM_BYTES_PER_SEC * 0.25:
                return audio
            print("  ! TTS returned near-empty audio, retrying")
        raise RuntimeError(f"TTS produced no audio for: {text[:80]}")

    def tts_cost(self, model: str, text: str, seconds: float) -> float:
        p = self.prices(model)
        if "gemini" in model:
            return (
                len(text) / 3 * p.get("prompt", 0.5e-6)
                + seconds * AUDIO_TOKENS_PER_SEC * p.get("completion", 9e-6)
            )
        if p.get("completion"):
            return seconds * p["completion"]
        return len(text) * p.get("prompt", 0)


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        a, b = text.find("{"), text.rfind("}")
        if a != -1 and b > a:
            try:
                return json.loads(text[a : b + 1])
            except json.JSONDecodeError:
                pass
    raise ValueError(f"invalid JSON: {text[:200]}")


def _is_number(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _retry_after(r: requests.Response) -> float | None:
    try:
        return min(float(r.headers.get("retry-after", "")), 90)
    except ValueError:
        return None
