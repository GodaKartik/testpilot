import os
from dataclasses import dataclass, field


class LlmConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class LlmConfig:
    provider: str
    allow_paid: bool
    model: str
    api_key: str = field(repr=False)
    timeout_seconds: float = 60
    max_retries: int = 2
    max_output_tokens: int = 4000

    @classmethod
    def from_environment(cls) -> "LlmConfig":
        provider = os.getenv("TESTPILOT_LLM_PROVIDER", "mock").strip().lower()
        if provider not in {"mock", "openai"}:
            raise LlmConfigurationError("TESTPILOT_LLM_PROVIDER must be mock or openai.")
        try:
            timeout = float(os.getenv("TESTPILOT_OPENAI_TIMEOUT_SECONDS", "60"))
            retries = int(os.getenv("TESTPILOT_OPENAI_MAX_RETRIES", "2"))
            tokens = int(os.getenv("TESTPILOT_OPENAI_MAX_OUTPUT_TOKENS", "4000"))
        except ValueError as exc:
            raise LlmConfigurationError("OpenAI limits must be valid numbers.") from exc
        if not 1 <= timeout <= 180 or not 0 <= retries <= 3 or not 256 <= tokens <= 16000:
            raise LlmConfigurationError("OpenAI limits are outside the supported ranges.")
        model = os.getenv("TESTPILOT_OPENAI_MODEL", "").strip()
        if len(model) > 100:
            raise LlmConfigurationError("The configured model name is too long.")
        return cls(provider=provider, allow_paid=os.getenv("TESTPILOT_ALLOW_PAID_LLM", "").lower() == "true",
                   model=model, api_key=os.getenv("OPENAI_API_KEY", "").strip(),
                   timeout_seconds=timeout, max_retries=retries, max_output_tokens=tokens)

    def readiness_error(self) -> str | None:
        if self.provider == "mock":
            return None
        if not self.allow_paid:
            return "OpenAI is disabled until TESTPILOT_ALLOW_PAID_LLM is set to true."
        if not self.model or not self.api_key:
            return "OpenAI requires TESTPILOT_OPENAI_MODEL and OPENAI_API_KEY."
        return None
