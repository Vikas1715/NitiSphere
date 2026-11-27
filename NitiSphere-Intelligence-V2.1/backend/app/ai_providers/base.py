from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


class ProviderError(Exception):
    """Base error. `retryable` = worth retrying the same provider once."""
    retryable = False


class RateLimitError(ProviderError):
    def __init__(self, msg="Rate limit reached", retry_after: float = 60.0):
        super().__init__(msg)
        self.retry_after = retry_after


class ModelUnavailableError(ProviderError):
    pass


class ProviderAuthError(ProviderError):
    pass


class TransientProviderError(ProviderError):
    retryable = True


class AllProvidersUnavailable(Exception):
    """Raised when every configured provider failed or is out of quota."""


class InvalidModelOutput(Exception):
    pass


@dataclass
class LLMRequest:
    system: str
    prompt: str
    task: str = "generic"
    tier: str = "light"  # "heavy" for appraisal/evaluation/consolidation, "light" for extraction/classification
    json_mode: bool = True
    max_tokens: int = 4096
    temperature: float = 0.2
    meta: dict = field(default_factory=dict)  # only used by the Mock provider
    project_id: Optional[str] = None
    user_id: Optional[str] = None


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    is_mock: bool = False


class AIProvider(ABC):
    name: str = "base"
    is_mock: bool = False

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def generate(self, req: LLMRequest, model: str) -> LLMResponse: ...

    def default_models(self) -> dict:
        return {"heavy": "", "light": ""}
