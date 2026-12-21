import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from openai import (
    APIConnectionError, APIError, APIStatusError, APITimeoutError, OpenAI, RateLimitError,
)
from pydantic import BaseModel, ValidationError

from app.llm_config import LlmConfig

Output = TypeVar("Output", bound=BaseModel)
QUOTA_CODES = {"insufficient_quota", "billing_hard_limit_reached", "organization_usage_limit_exceeded",
               "usage_limit_reached", "billing_not_active"}


class LlmProviderError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class UsageEvent:
    feature: str
    model: str
    prompt_version: str
    status: str
    attempts: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


def has_refusal(response) -> bool:
    return any(getattr(part, "type", None) == "refusal"
               for item in (getattr(response, "output", None) or [])
               for part in (getattr(item, "content", None) or []))


def retry_delay(error: APIStatusError, attempt: int) -> float:
    headers = error.response.headers
    try:
        if headers.get("retry-after-ms"):
            return max(0, float(headers["retry-after-ms"]) / 1000)
        if headers.get("retry-after"):
            return max(0, float(headers["retry-after"]))
    except ValueError:
        pass
    return float(2 ** attempt)


class OpenAIStructuredClient:
    def __init__(self, config: LlmConfig, record: Callable[[UsageEvent], None], client=None):
        self.config = config
        self.record = record
        self.client = client or OpenAI(api_key=config.api_key, base_url="https://api.openai.com/v1",
                                       max_retries=0, timeout=config.timeout_seconds)

    def close(self):
        self.client.close()

    def parse(self, feature: str, version: str, instructions: str, payload: dict,
              output_type: type[Output]) -> Output:
        deadline = time.monotonic() + self.config.timeout_seconds
        attempts = 0

        def record(status: str, response=None):
            usage = getattr(response, "usage", None)
            self.record(UsageEvent(feature=feature, model=self.config.model, prompt_version=version,
                                   status=status, attempts=attempts,
                                   input_tokens=getattr(usage, "input_tokens", None),
                                   output_tokens=getattr(usage, "output_tokens", None),
                                   total_tokens=getattr(usage, "total_tokens", None)))

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                record("timeout")
                raise LlmProviderError(503, "OpenAI request timed out.")
            attempts += 1
            try:
                response = self.client.responses.parse(model=self.config.model, instructions=instructions,
                    input=json.dumps(payload, ensure_ascii=False), text_format=output_type,
                    max_output_tokens=self.config.max_output_tokens, store=False, timeout=remaining)
                break
            except (ValidationError, ValueError, TypeError) as exc:
                record("invalid")
                raise LlmProviderError(502, "OpenAI returned an invalid structured response.") from exc
            except (APITimeoutError, APIConnectionError, APIStatusError) as exc:
                status = getattr(exc, "status_code", None)
                code = getattr(exc, "code", None)
                quota = code in QUOTA_CODES
                retry = (isinstance(exc, APIConnectionError) or status in {408, 409, 429, 500, 502, 503, 504})
                if isinstance(exc, APIStatusError) and exc.response.headers.get("x-should-retry") == "false":
                    retry = False
                if quota:
                    retry = False
                delay = retry_delay(exc, attempts - 1) if isinstance(exc, APIStatusError) else float(2 ** (attempts - 1))
                if retry and attempts <= self.config.max_retries and delay < deadline - time.monotonic():
                    time.sleep(delay)
                    continue
                if quota:
                    record("quota")
                    raise LlmProviderError(503, "OpenAI quota is unavailable. Check the API account limits.") from exc
                if isinstance(exc, RateLimitError):
                    record("rate_limit")
                    raise LlmProviderError(429, "OpenAI rate limit reached. Try again later.") from exc
                if isinstance(exc, APITimeoutError):
                    record("timeout")
                    raise LlmProviderError(503, "OpenAI request timed out.") from exc
                record("unavailable")
                raise LlmProviderError(503, "OpenAI request failed. Check the provider configuration or try later.") from exc
            except APIError as exc:
                record("error")
                raise LlmProviderError(502, "OpenAI request failed.") from exc

        if has_refusal(response):
            record("refused", response)
            raise LlmProviderError(422, "OpenAI declined to produce this analysis.")
        if getattr(response, "status", None) != "completed":
            record("incomplete", response)
            raise LlmProviderError(502, "OpenAI returned an incomplete response.")
        try:
            parsed = output_type.model_validate(response.output_parsed)
        except (ValidationError, ValueError, TypeError) as exc:
            record("invalid", response)
            raise LlmProviderError(502, "OpenAI returned an invalid structured response.") from exc
        record("completed", response)
        return parsed
