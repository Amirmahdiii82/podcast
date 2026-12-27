"""Direct Google Gemini API client using the official google-genai Interactions API.

Supports:
- Frontier LLM text & structured JSON (`gemini-4-neon`, `gemini-helium`, `store=False`)
- Multimodal PDF page Vision OCR (`gemini-3.5-flash-lite`)
- Native single-speaker and multi-speaker TTS (`gemini-3.8-flash-tts` on `v1beta`)
"""

from __future__ import annotations

import base64
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from google import genai

from .openrouter import PCM_BYTES_PER_SEC, BudgetExceeded, _decode_to_pcm, parse_json

# Approximate published token rates ($ / token) for local budget-cap accounting
_MODEL_RATES: dict[str, tuple[float, float]] = {
    "gemini-4-neon": (2.0e-6, 12.0e-6),
    "gemini-4-carbon": (5.0e-6, 25.0e-6),
    "gemini-helium": (1.5e-6, 7.5e-6),
    "gemini-3.5-flash-lite": (0.3e-6, 2.5e-6),
    "gemini-3.1-flash-lite": (0.25e-6, 1.5e-6),
    "gemini-3.8-flash-tts": (0.5e-6, 9.0e-6),
    "gemini-3.8-flash-lite-tts": (0.5e-6, 6.0e-6),
}


def _strip_prefix(model: str) -> str:
    m = model.strip()
    if m.startswith("google/"):
        m = m[len("google/") :]
    if m.endswith(":batch"):
        m = m[:-6]
    return m


def _convert_messages(messages: list[dict]) -> tuple[str | None, list | str]:
    """Convert chat-style messages (including data-URI images) to Interactions API inputs."""
    sys_parts: list[str] = []
    content_blocks: list[dict] = []

    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            if isinstance(content, str) and content.strip():
                sys_parts.append(content.strip())
            continue

        if isinstance(content, str):
            content_blocks.append({"type": "text", "text": content})
        elif isinstance(content, list):
            for part in content:
                ptype = part.get("type")
                if ptype == "text":
                    content_blocks.append({"type": "text", "text": str(part.get("text", ""))})
                elif ptype == "image_url":
                    url = (part.get("image_url") or {}).get("url", "")
                    if url.startswith("data:") and ";base64," in url:
                        header, b64 = url.split(";base64,", 1)
                        mime = header[len("data:") :] or "image/jpeg"
                        content_blocks.append({"type": "image", "mime_type": mime, "data": b64})
                elif ptype == "image":
                    content_blocks.append(part)

    system_instruction = "\n\n".join(sys_parts) if sys_parts else None
    if len(content_blocks) == 1 and content_blocks[0].get("type") == "text":
        return system_instruction, content_blocks[0]["text"]
    return system_instruction, content_blocks


class GeminiClient:
    """Thread-safe Google GenAI Interactions API client with retries and budget cap."""

    def __init__(self, api_key: str, max_cost: float = 5.0):
        if not api_key:
            raise RuntimeError("GOOGLE_API_KEY is missing (add it to .env)")
        self._api_key = api_key
        self.max_cost = max_cost
        self.spent = 0.0
        self._lock = threading.Lock()
        self._local = threading.local()

    def _client(self, *, beta: bool = False) -> genai.Client:
        attr = "beta_client" if beta else "v1_client"
        c = getattr(self._local, attr, None)
        if c is None:
            if beta:
                c = genai.Client(api_key=self._api_key, http_options={"api_version": "v1beta"})
            else:
                c = genai.Client(api_key=self._api_key)
            setattr(self._local, attr, c)
        return c

    def charge(self, amount: float) -> None:
        with self._lock:
            self.spent += amount
            if self.spent > self.max_cost:
                raise BudgetExceeded(
                    f"spending cap reached: ~${self.spent:.3f} > ${self.max_cost:.2f}"
                )

    def check_remote(self) -> None:
        # Google Developer API does not expose a remote spend endpoint; local cap is enforced in charge().
        return None

    def key_info(self) -> dict:
        return {"provider": "google-genai", "spent_local": round(self.spent, 4), "max_cost": self.max_cost}

    def _estimate_usage_cost(self, model: str, usage, fallback_audio_secs: float = 0.0) -> float:
        pin, pout = _MODEL_RATES.get(model, (1.5e-6, 7.5e-6))
        if usage is None:
            return fallback_audio_secs * 25 * pout
        in_tok = int(getattr(usage, "total_input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "total_output_tokens", 0) or 0)
        thought_tok = int(getattr(usage, "total_thought_tokens", 0) or 0)
        if out_tok == 0 and fallback_audio_secs > 0:
            out_tok = int(fallback_audio_secs * 25)
        return in_tok * pin + (out_tok + thought_tok) * pout

    def _call_with_retry(self, fn):
        delay = 3.0
        for attempt in range(5):
            try:
                return fn()
            except Exception as e:
                msg = str(e)
                retryable = any(
                    code in msg
                    for code in ("429", "500", "502", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "Timeout", "timed out")
                )
                if not retryable or attempt == 4:
                    raise
                print(f"  ! Gemini API transient error ({e.__class__.__name__}), retrying in {delay:.0f}s")
                time.sleep(delay)
                delay = min(delay * 2, 45.0)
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
        m = _strip_prefix(model)
        sys_inst, inp = _convert_messages(messages)
        gen_cfg: dict = {"temperature": temperature}
        if max_tokens:
            gen_cfg["max_output_tokens"] = max_tokens
        if reasoning and reasoning in ("minimal", "low", "medium", "high"):
            gen_cfg["thinking_level"] = reasoning

        kwargs: dict = {
            "model": m,
            "input": inp,
            "generation_config": gen_cfg,
            "store": False,
        }
        if sys_inst:
            kwargs["system_instruction"] = sys_inst
        if json_mode:
            kwargs["response_format"] = {"type": "text", "mime_type": "application/json"}

        for _ in range(3):
            res = self._call_with_retry(lambda: self._client(beta=False).interactions.create(**kwargs))
            self.charge(self._estimate_usage_cost(m, getattr(res, "usage", None)))
            text = (res.output_text or "").strip()
            if text:
                return text
            print("  ! Gemini returned empty text response, retrying")
        raise RuntimeError(f"{m} returned empty responses")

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
        if not batch_messages:
            return []
        with ThreadPoolExecutor(min(4, len(batch_messages))) as ex:
            return list(ex.map(lambda m: self.chat_json(model, m, **kw), batch_messages))

    def tts(self, model: str, text: str, voice: str, style: str | None = None) -> bytes:
        """Synthesize single-speaker speech via Gemini TTS (`v1beta`), returned as 24kHz mono PCM."""
        m = _strip_prefix(model)
        item: dict = {"type": "text", "text": text}
        if style:
            item["annotations"] = [{"type": "speech_metadata", "style": style}]
        kwargs = {
            "model": m,
            "input": [{"type": "user_input", "content": [item]}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice}]},
            "store": False,
        }
        return self._run_tts(m, kwargs, text[:80])

    def tts_dialogue(self, model: str, turns: list[dict]) -> bytes:
        """Synthesize multi-speaker dialogue in ONE native Gemini TTS call (`v1beta`), returned as 24kHz PCM."""
        if not turns:
            return b""
        m = _strip_prefix(model)
        # Map each unique voice to a stable speaker name
        voice_to_spk: dict[str, str] = {}
        speakers_cfg: list[dict] = []
        content_items: list[dict] = []

        for t in turns:
            voice = str(t["voice"])
            if voice not in voice_to_spk:
                spk = f"Speaker{len(voice_to_spk) + 1}"
                voice_to_spk[voice] = spk
                speakers_cfg.append({"speaker": spk, "voice": voice})
            spk = voice_to_spk[voice]
            ann: dict = {"type": "speech_metadata", "speaker": spk}
            if t.get("instructions"):
                ann["style"] = t["instructions"]
            content_items.append({"type": "text", "text": t["text"], "annotations": [ann]})

        # Single-speaker fallback if all turns in this scene share one voice
        if len(speakers_cfg) == 1:
            single_voice = speakers_cfg[0]["voice"]
            for it in content_items:
                it["annotations"][0].pop("speaker", None)
            speech_cfg: dict | list = [{"voice": single_voice}]
        else:
            speech_cfg = {"speakers": speakers_cfg}

        kwargs = {
            "model": m,
            "input": [{"type": "user_input", "content": content_items}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": speech_cfg},
            "store": False,
        }
        return self._run_tts(m, kwargs, f"{len(turns)} multi-speaker turns")

    def _run_tts(self, model: str, kwargs: dict, label: str) -> bytes:
        for _ in range(3):
            res = self._call_with_retry(lambda: self._client(beta=True).interactions.create(**kwargs))
            aud = getattr(res, "output_audio", None)
            if not aud or not aud.data:
                print("  ! Gemini TTS returned no audio payload, retrying")
                continue
            raw = base64.b64decode(aud.data)
            pcm = _decode_to_pcm(raw)
            if len(pcm) % 2:
                pcm = pcm[:-1]
            secs = len(pcm) / PCM_BYTES_PER_SEC
            self.charge(self._estimate_usage_cost(model, getattr(res, "usage", None), fallback_audio_secs=secs))
            if len(pcm) > PCM_BYTES_PER_SEC * 0.3:
                return pcm
            print("  ! Gemini TTS returned near-empty audio, retrying")
        raise RuntimeError(f"Gemini TTS produced no audio for: {label}")
