"""Minimal OpenRouter client with retries, JSON parsing, and hard spending cap."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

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
        self._local = threading.local()
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/Amirmahdiii82/podcast",
            "X-Title": "bizy-studio",
        }
        self._prices: dict[str, dict[str, float]] = {}
        self._prices_loaded = False
        self.baseline_usage = self.key_usage()

    @property
    def s(self) -> requests.Session:
        sess = getattr(self._local, "session", None)
        if sess is None:
            sess = requests.Session()
            sess.headers.update(self._headers)
            self._local.session = sess
        return sess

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
        if not self._prices_loaded:
            with self._lock:
                if not self._prices_loaded:
                    for q in ("", "?output_modalities=speech"):
                        try:
                            data = self.s.get(f"{API}/models{q}", timeout=30).json()["data"]
                        except Exception:
                            continue
                        for m in data:
                            self._prices[m["id"]] = {
                                k: float(v)
                                for k, v in (m.get("pricing") or {}).items()
                                if _is_number(v)
                            }
                    self._prices_loaded = True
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

    def _get(self, path: str, timeout: int = 60) -> requests.Response:
        delay = 4.0
        for attempt in range(6):
            try:
                r = self.s.get(f"{API}{path}", timeout=timeout)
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

    def _build_chat_body(
        self,
        model: str,
        messages: list,
        *,
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        reasoning: str | None = "low",
        include_model: bool = True,
        include_provider: bool = True,
    ) -> dict:
        payload: dict = {
            "messages": messages,
            "temperature": temperature,
            "usage": {"include": True},
        }
        if include_provider:
            payload["provider"] = {"data_collection": "deny"}
        if include_model:
            payload["model"] = model
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if reasoning:
            payload["reasoning"] = {"effort": reasoning, "exclude": True}
        return payload

    def chat_batch(
        self,
        model: str,
        batch_messages: list[list],
        *,
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        reasoning: str | None = "low",
        poll_interval: float = 5.0,
    ) -> list[str]:
        """Submit one or more chat requests via OpenRouter Batch API (/api/v1/batches) for 50% off."""
        base_model = model[:-6] if model.endswith(":batch") else model
        reqs = [
            {
                "custom_id": f"req-{i}",
                "body": self._build_chat_body(
                    base_model,
                    msgs,
                    json_mode=json_mode,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    reasoning=reasoning,
                    include_model=False,
                    include_provider=False,
                ),
            }
            for i, msgs in enumerate(batch_messages)
        ]
        submit_payload = {
            "endpoint": "/v1/chat/completions",
            "model": base_model,
            "requests": reqs,
        }
        res = self._post("/batches", submit_payload, timeout=180).json()
        job = res.get("data") if isinstance(res.get("data"), dict) else res
        batch_id = job.get("id")
        if not batch_id:
            raise RuntimeError(f"OpenRouter /batches did not return a batch id: {str(res)[:300]}")

        print(f"  ⏳ batch {batch_id} submitted ({len(reqs)} req(s) on {base_model}, 50% batch rate)...")
        wait = poll_interval
        while True:
            st_res = self._get(f"/batches/{batch_id}", timeout=60).json()
            st_obj = st_res.get("data") if isinstance(st_res.get("data"), dict) else st_res
            status = str(st_obj.get("status") or "").lower()
            if status == "completed":
                break
            if status in ("failed", "expired", "cancelled", "canceled"):
                raise RuntimeError(f"OpenRouter batch {batch_id} ended with status={status}: {str(st_obj)[:300]}")
            time.sleep(wait)
            wait = min(wait * 1.35, 15.0)

        raw_results = st_obj.get("results") or st_obj.get("output")
        if raw_results is None:
            r_res = self._get(f"/batches/{batch_id}/results", timeout=120).json()
            raw_results = r_res.get("results") or r_res.get("data") or []

        by_id: dict[str, str] = {}
        for item in raw_results:
            cid = item.get("custom_id")
            if item.get("error"):
                raise APIError(0, f"batch item {cid} failed: {json.dumps(item['error'])}")
            body = (item.get("response") or {}).get("body") or item.get("body") or item
            if "error" in body and body["error"]:
                raise APIError(body["error"].get("code", 0), json.dumps(body["error"]))
            usage = body.get("usage") or {}
            self.charge(float(usage.get("cost") or self._chat_cost(model, usage)))
            choices = body.get("choices") or []
            content = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
            if cid is not None:
                by_id[cid] = content

        out: list[str] = []
        for i in range(len(batch_messages)):
            txt = by_id.get(f"req-{i}", "")
            if not txt.strip():
                raise RuntimeError(f"OpenRouter batch {batch_id} returned empty response for req-{i}")
            out.append(txt)
        return out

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
        if model.endswith(":batch"):
            return self.chat_batch(
                model,
                [messages],
                json_mode=json_mode,
                temperature=temperature,
                max_tokens=max_tokens,
                reasoning=reasoning,
            )[0]

        payload = self._build_chat_body(
            model,
            messages,
            json_mode=json_mode,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning=reasoning,
            include_model=True,
        )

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

    def chat_json_batch(self, model: str, batch_messages: list[list], **kw) -> list[dict]:
        """Run many JSON chat requests in one Batch API job (if :batch) or concurrently."""
        if not batch_messages:
            return []
        if model.endswith(":batch"):
            texts = self.chat_batch(model, batch_messages, json_mode=True, **kw)
            parsed: list[dict] = []
            for i, txt in enumerate(texts):
                try:
                    parsed.append(parse_json(txt))
                except ValueError:
                    print(f"  ! batch item {i} returned invalid JSON, retrying individually")
                    parsed.append(self.chat_json(model, batch_messages[i], **kw))
            return parsed
        with ThreadPoolExecutor(min(4, len(batch_messages))) as ex:
            return list(ex.map(lambda m: self.chat_json(model, m, **kw), batch_messages))

    def _chat_cost(self, model: str, usage: dict) -> float:
        p = self.prices(model)
        return usage.get("prompt_tokens", 0) * p.get("prompt", 0) + usage.get(
            "completion_tokens", 0
        ) * p.get("completion", 0)

    def tts(self, model: str, text: str, voice: str, style: str | None = None) -> bytes:
        is_gemini = model.startswith("google/gemini")
        fmt = "pcm" if is_gemini else "mp3"
        payload: dict = {
            "model": model,
            "input": text,
            "response_format": fmt,
            "provider": {"data_collection": "deny"},
        }
        if voice and voice != "default":
            payload["voice"] = voice
        if is_gemini and style:
            payload["provider"]["options"] = {
                "google-ai-studio": {"speech_metadata": {"style": style}}
            }
        for _ in range(3):
            try:
                resp = self._post("/audio/speech", payload, timeout=180)
            except APIError as e:
                if e.status == 400 and "options" in payload.get("provider", {}):
                    payload["provider"].pop("options", None)
                    continue
                raise
            raw = resp.content
            ct = (resp.headers.get("Content-Type") or "").lower()
            if not is_gemini or any(k in ct for k in ("mpeg", "mp3", "wav", "ogg", "aac", "mp4")):
                audio = _decode_to_pcm(raw)
            else:
                audio = raw
            if len(audio) % 2:
                audio = audio[:-1]
            self.charge(self.tts_cost(model, text, len(audio) / PCM_BYTES_PER_SEC))
            if len(audio) > PCM_BYTES_PER_SEC * 0.25:
                return audio
            print("  ! TTS returned near-empty audio, retrying")
        raise RuntimeError(f"TTS produced no audio for: {text[:80]}")

    def tts_dialogue(self, model: str, turns: list[dict]) -> bytes:
        """Synthesize a multi-speaker dialogue scene in ONE native Gemini TTS call (24kHz PCM).

        Each turn dict: {"text": str, "voice": str, "instructions": str (optional)}.
        Keeping 4-6 turns together gives the model full conversational context, unified room
        tone, and natural Persian question/answer prosody.
        """
        if not turns:
            return b""
        items = []
        total_text = []
        for t in turns:
            item: dict = {"text": t["text"], "voice": t["voice"]}
            if t.get("instructions"):
                item["instructions"] = t["instructions"]
            items.append(item)
            total_text.append(t["text"])
        payload: dict = {
            "model": model,
            "input": items,
            "response_format": "pcm",
            "provider": {"data_collection": "deny"},
        }
        joined_text = " ".join(total_text)
        for _ in range(3):
            try:
                resp = self._post("/audio/speech", payload, timeout=240)
            except APIError as e:
                if e.status == 400 and any("instructions" in it for it in payload["input"]):
                    for it in payload["input"]:
                        it.pop("instructions", None)
                    continue
                raise
            raw = resp.content
            ct = (resp.headers.get("Content-Type") or "").lower()
            if any(k in ct for k in ("mpeg", "mp3", "wav", "ogg", "aac", "mp4")):
                audio = _decode_to_pcm(raw)
            else:
                audio = raw
            if len(audio) % 2:
                audio = audio[:-1]
            self.charge(self.tts_cost(model, joined_text, len(audio) / PCM_BYTES_PER_SEC))
            if len(audio) > PCM_BYTES_PER_SEC * 0.4:
                return audio
            print("  ! multi-speaker TTS returned near-empty audio, retrying")
        raise RuntimeError(f"Multi-speaker TTS produced no audio for {len(turns)} turns")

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


def _decode_to_pcm(raw: bytes) -> bytes:
    """Decode MP3/WAV/OGG audio bytes to 24kHz 16-bit mono PCM via FFmpeg."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required to decode non-PCM TTS audio (e.g. ElevenLabs MP3)")
    r = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-i", "pipe:0", "-ac", "1", "-ar", str(PCM_RATE), "-f", "s16le", "pipe:1",
        ],
        input=raw,
        capture_output=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed: {r.stderr.decode(errors='replace')[:300]}")
    return r.stdout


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
