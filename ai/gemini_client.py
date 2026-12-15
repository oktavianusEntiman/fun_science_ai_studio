"""Rate-limited, cost-guarded Gemini API client wrapper."""

import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Type

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from config.model_config import is_model_allowed


class CostGuardError(RuntimeError):
    """Raised when an operation violates FREE_ONLY_MODE protections."""


class QuotaExhaustedError(RuntimeError):
    """Raised when daily or hard free-tier quota is exhausted and pipeline must pause."""


@dataclass
class UsageStats:
    """Tracks cumulative session API calls and token consumption."""

    total_requests: int = 0
    prompt_tokens: int = 0
    candidate_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    history: list[dict] = field(default_factory=list)

    def record(
        self,
        model: str,
        stage: str,
        prompt_tokens: int,
        candidate_tokens: int,
        free_only_mode: bool,
    ) -> None:
        self.total_requests += 1
        self.prompt_tokens += prompt_tokens
        self.candidate_tokens += candidate_tokens
        self.total_tokens += prompt_tokens + candidate_tokens
        if free_only_mode:
            self.estimated_cost_usd = 0.0
        self.history.append(
            {
                "model": model,
                "stage": stage,
                "prompt_tokens": prompt_tokens,
                "candidate_tokens": candidate_tokens,
            }
        )


class GeminiClient:
    """Wrapper around google-genai enforcing free-tier safety, retries, and usage logs."""

    def __init__(
        self,
        api_key: str,
        default_model: str = "gemini-4-hydrogen",
        free_only_mode: bool = True,
        thinking_level: str = "LOW",
        logger: Optional[logging.Logger] = None,
        usage_callback: Optional[Callable[[UsageStats], None]] = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.default_model = default_model
        self.free_only_mode = free_only_mode
        self.thinking_level = thinking_level.upper()
        self.logger = logger or logging.getLogger("fun_science_studio.ai")
        self.usage_callback = usage_callback
        self.usage = UsageStats()
        self._client: Optional[genai.Client] = None

        if self.api_key:
            self._client = self._build_genai_client(self.api_key)

    @staticmethod
    def _build_genai_client(api_key: str) -> genai.Client:
        """Create genai.Client bypassing broken local OS HTTP/HTTPS proxy variables."""
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                httpx_client=httpx.Client(trust_env=False, timeout=120.0)
            ),
        )

    def update_credentials(
        self,
        api_key: str,
        default_model: str,
        free_only_mode: bool,
        thinking_level: str = "LOW",
    ) -> None:
        """Reconfigure client credentials and guardrails at runtime."""
        self.api_key = api_key.strip()
        self.default_model = default_model
        self.free_only_mode = free_only_mode
        self.thinking_level = thinking_level.upper()
        self._client = self._build_genai_client(self.api_key) if self.api_key else None

    def _validate_request_safety(self, model: str, use_paid_tools: bool = False) -> None:
        """Block unauthorized models or paid-only features before any network call."""
        if not self.api_key or self._client is None:
            raise ValueError("Gemini API key is not configured. Add it in Settings or .env.")

        if not is_model_allowed(model, free_only_mode=self.free_only_mode):
            raise CostGuardError(
                f"Model '{model}' is blocked because FREE_ONLY_MODE is active "
                f"or the model is not in the verified free-tier allowlist."
            )

        if self.free_only_mode and use_paid_tools:
            raise CostGuardError(
                "Paid grounding/media tools are blocked while FREE_ONLY_MODE is enabled."
            )

    def test_connection(self, model: Optional[str] = None) -> tuple[bool, str]:
        """Verify API key validity and selected model access with a minimal prompt."""
        target_model = model or self.default_model
        try:
            self._validate_request_safety(target_model)
            response_text = self.generate_text(
                prompt="Reply with exactly: CONNECTION_OK",
                stage="connection_test",
                model=target_model,
                max_output_tokens=512,
                temperature=0.0,
            )
            if "CONNECTION_OK" in response_text.upper():
                return True, f"Connected successfully to {target_model} (Free-tier guard active)."
            return True, f"Connected to {target_model}. Response: {response_text.strip()[:60]}"
        except (CostGuardError, QuotaExhaustedError, ValueError) as exc:
            return False, str(exc)
        except Exception as exc:
            return False, f"Connection failed: {exc}"

    def generate_text(
        self,
        prompt: str,
        stage: str,
        system_instruction: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_output_tokens: int = 4096,
        response_mime_type: Optional[str] = None,
        response_schema: Optional[Any] = None,
        thinking_level: Optional[str] = None,
        max_retries: int = 3,
    ) -> str:
        """Generate text with resilient exponential backoff + jitter on 503 spikes and usage logging."""
        target_model = model or self.default_model
        self._validate_request_safety(target_model, use_paid_tools=False)

        config_kwargs: dict = {
            "temperature": temperature,
            "max_output_tokens": max_output_tokens,
        }
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if response_mime_type:
            config_kwargs["response_mime_type"] = response_mime_type
        if response_schema is not None:
            config_kwargs["response_schema"] = response_schema

        effective_thinking = (thinking_level or self.thinking_level).upper()
        if effective_thinking in ("LOW", "MEDIUM", "HIGH"):
            try:
                config_kwargs["thinking_config"] = types.ThinkingConfig(
                    thinking_level=effective_thinking
                )
            except Exception:
                budget_map = {"LOW": 512, "MEDIUM": 2048, "HIGH": 4096}
                config_kwargs["thinking_config"] = types.ThinkingConfig(
                    thinking_budget=budget_map[effective_thinking]
                )

        config = types.GenerateContentConfig(**config_kwargs)

        backoff = 5.0
        for attempt in range(1, max_retries + 1):
            try:
                assert self._client is not None
                self.logger.info(
                    f"[AI] Requesting '{target_model}' for stage '{stage}' (attempt {attempt}/{max_retries})"
                )
                response = self._client.models.generate_content(
                    model=target_model,
                    contents=prompt,
                    config=config,
                )

                prompt_tok = 0
                cand_tok = 0
                if getattr(response, "usage_metadata", None):
                    prompt_tok = getattr(response.usage_metadata, "prompt_token_count", 0) or 0
                    cand_tok = getattr(response.usage_metadata, "candidates_token_count", 0) or 0

                self.usage.record(
                    model=target_model,
                    stage=stage,
                    prompt_tokens=prompt_tok,
                    candidate_tokens=cand_tok,
                    free_only_mode=self.free_only_mode,
                )
                if self.usage_callback:
                    self.usage_callback(self.usage)

                text = getattr(response, "text", None) or ""
                if not text.strip() and getattr(response, "candidates", None):
                    parts_text = []
                    for candidate in response.candidates:
                        content = getattr(candidate, "content", None)
                        if content and getattr(content, "parts", None):
                            for part in content.parts:
                                if not getattr(part, "thought", False) and getattr(part, "text", None):
                                    parts_text.append(part.text)
                    text = "\n".join(parts_text)

                if not text.strip():
                    finish_reason = None
                    if getattr(response, "candidates", None):
                        finish_reason = getattr(response.candidates[0], "finish_reason", None)
                    raise RuntimeError(
                        f"Gemini API returned an empty text response (finish_reason={finish_reason}). "
                        "Try increasing max_output_tokens."
                    )
                return text

            except errors.APIError as api_err:
                status_code = getattr(api_err, "code", None)
                message = str(api_err)

                if status_code == 429:
                    lower_msg = message.lower()
                    if "per_day" in lower_msg or "daily" in lower_msg or ("quota" in lower_msg and "minute" not in lower_msg):
                        raise QuotaExhaustedError(
                            f"Free-tier daily quota reached for {target_model}. "
                            "Production paused safely; checkpoint saved. Resume later or switch to Flash-Lite."
                        ) from api_err

                    if attempt < max_retries:
                        wait_s = backoff + random.uniform(0.5, 2.5)
                        self.logger.warning(
                            f"[AI] Rate limit (429) hit. Waiting {wait_s:.1f}s before retry..."
                        )
                        time.sleep(wait_s)
                        backoff = min(45.0, backoff * 1.8)
                        continue
                    raise QuotaExhaustedError(
                        f"Rate limit persisted after {max_retries} retries on {target_model}. Pipeline paused."
                    ) from api_err

                if status_code in (500, 502, 503, 504) and attempt < max_retries:
                    wait_s = backoff + random.uniform(0.5, 3.0)
                    self.logger.warning(
                        f"[AI] Transient server error ({status_code}) on {target_model}. Retrying in {wait_s:.1f}s..."
                    )
                    time.sleep(wait_s)
                    backoff = min(45.0, backoff * 1.8)
                    continue

                raise RuntimeError(f"Gemini API error ({status_code}): {message}") from api_err

            except (httpx.TimeoutException, httpx.TransportError) as net_err:
                if attempt < max_retries:
                    wait_s = backoff + random.uniform(0.5, 2.5)
                    self.logger.warning(
                        f"[AI] Network/timeout spike ({type(net_err).__name__}). Retrying in {wait_s:.1f}s..."
                    )
                    time.sleep(wait_s)
                    backoff = min(45.0, backoff * 1.8)
                    continue
                raise RuntimeError(f"Network timeout after {max_retries} attempts: {net_err}") from net_err

        raise RuntimeError("Exceeded maximum retry attempts.")

    @staticmethod
    def _extract_json_block(raw_text: str) -> str:
        """Strip markdown code fences if present and isolate JSON payload."""
        cleaned = raw_text.strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
        if fence_match:
            return fence_match.group(1).strip()
        return cleaned

    def generate_json(
        self,
        prompt: str,
        stage: str,
        system_instruction: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.4,
        max_output_tokens: int = 8192,
        response_schema: Optional[Type[BaseModel]] = None,
    ) -> dict:
        """Request structured JSON output and parse it with a repair retry on syntax glitches."""
        last_error: Optional[Exception] = None
        for attempt in range(1, 3):
            raw = self.generate_text(
                prompt=prompt,
                stage=stage if attempt == 1 else f"{stage} (JSON repair)",
                system_instruction=system_instruction,
                model=model,
                temperature=temperature if attempt == 1 else 0.1,
                max_output_tokens=max_output_tokens,
                response_mime_type="application/json",
                response_schema=response_schema,
            )
            cleaned = self._extract_json_block(raw)
            try:
                parsed = json.loads(cleaned)
                if not isinstance(parsed, dict):
                    raise ValueError("Expected top-level JSON object.")
                return parsed
            except Exception as exc:
                last_error = exc
                self.logger.warning(
                    "[AI] JSON parse failed on stage '%s' (attempt %d/2): %s",
                    stage,
                    attempt,
                    exc,
                )
        raise RuntimeError(f"Failed to parse valid JSON for stage '{stage}': {last_error}")

    def generate_structured_json(
        self,
        prompt: str,
        stage_name: str,
        system_instruction: Optional[str] = None,
        response_schema: Optional[Type[BaseModel]] = None,
        model: Optional[str] = None,
        temperature: float = 0.4,
        max_output_tokens: int = 8192,
    ) -> dict:
        """Alias wrapper supporting Pydantic response_schema and stage_name parameter."""
        return self.generate_json(
            prompt=prompt,
            stage=stage_name,
            system_instruction=system_instruction,
            model=model,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            response_schema=response_schema,
        )