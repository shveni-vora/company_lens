
"""
Company Lens - AI Provider Layer
Version: 1.0.0

Purpose:
- Provide a consistent interface for AI-provider integration.
- Support offline development through a deterministic mock provider.
- Prevent accidental paid API calls during offline development.
- Prepare a clean interface for future live-provider integration.

IMPORTANT:
Mock mode does not generate genuine AI analysis. It returns
a deterministic diagnostic response for testing orchestration.
"""

from __future__ import annotations

import hashlib
import json
import os

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MODULE_VERSION = "1.0.0"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"


def load_project_environment() -> None:
    """Load project environment variables without displaying secrets."""

    try:
        from dotenv import load_dotenv

        load_dotenv(ENV_FILE, override=False)

    except ImportError:
        # Environment variables can still be supplied by the shell.
        pass


@dataclass
class AIProviderResponse:
    """Standard response structure returned by an AI provider."""

    provider: str
    model: str
    status: str
    output_text: str
    is_mock: bool
    generated_at: str
    input_fingerprint: str
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Convert the response into a serializable dictionary."""

        return asdict(self)


class BaseAIProvider:
    """Base interface for future AI provider implementations."""

    provider_name = "base"

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> AIProviderResponse:
        raise NotImplementedError(
            "AI providers must implement the generate() method."
        )


class MockAIProvider(BaseAIProvider):
    """
    Offline provider for development and integration testing.

    It does not call an external model or generate business conclusions.
    It only confirms that the orchestration layer supplied valid inputs.
    """

    provider_name = "mock"

    def __init__(self, model: str = "company-lens-mock-v1"):
        self.model = model

    @staticmethod
    def _validate_inputs(
        system_prompt: str,
        user_prompt: str,
    ) -> None:

        if not isinstance(system_prompt, str) or not system_prompt.strip():
            raise ValueError("system_prompt must be a non-empty string.")

        if not isinstance(user_prompt, str) or not user_prompt.strip():
            raise ValueError("user_prompt must be a non-empty string.")

    @staticmethod
    def _create_fingerprint(
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None,
    ) -> str:

        fingerprint_data = {
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "context": context or {},
        }

        serialized = json.dumps(
            fingerprint_data,
            sort_keys=True,
            default=str,
            ensure_ascii=False,
        )

        return hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any] | None = None,
    ) -> AIProviderResponse:

        self._validate_inputs(system_prompt, user_prompt)

        if context is not None and not isinstance(context, dict):
            raise ValueError("context must be a dictionary or None.")

        fingerprint = self._create_fingerprint(
            system_prompt,
            user_prompt,
            context,
        )

        context = context or {}

        output = (
            "COMPANY LENS MOCK PROVIDER RESPONSE\n\n"
            "Status: Successful offline orchestration test.\n"
            "No external AI model was called.\n"
            "No AI-generated business conclusions were produced.\n\n"
            f"System prompt characters: {len(system_prompt)}\n"
            f"User prompt characters: {len(user_prompt)}\n"
            f"Context fields supplied: {len(context)}\n\n"
            "The provider interface accepted the request successfully. "
            "Evidence retrieval, factual validation, and answer generation "
            "must be handled by their respective Company Lens modules."
        )

        return AIProviderResponse(
            provider=self.provider_name,
            model=self.model,
            status="mock_success",
            output_text=output,
            is_mock=True,
            generated_at=datetime.now(timezone.utc).isoformat(),
            input_fingerprint=fingerprint,
            metadata={
                "module_version": MODULE_VERSION,
                "external_api_called": False,
                "tokens_used": 0,
                "context_fields": list(context.keys()),
            },
        )


def create_ai_provider(
    provider: str | None = None,
) -> BaseAIProvider:
    """
    Create the configured AI provider.

    Offline mock mode is the only supported provider in this version.
    Live providers must be explicitly implemented and enabled later.
    """

    load_project_environment()

    selected_provider = (
        provider or os.getenv("AI_PROVIDER", "mock")
    ).strip().lower()

    if selected_provider == "mock":
        model = os.getenv(
            "AI_MOCK_MODEL",
            "company-lens-mock-v1",
        )

        return MockAIProvider(model=model)

    if selected_provider == "openai":
        raise RuntimeError(
            "OpenAI live integration is not enabled in this version. "
            "Offline development is configured to avoid paid API calls."
        )

    raise ValueError(
        f"Unsupported AI provider: {selected_provider}. "
        "Currently supported: mock."
    )


def run_provider_self_test() -> bool:
    """Run a basic offline provider test."""

    print("\n" + "=" * 65)
    print("COMPANY LENS - AI PROVIDER SELF TEST")
    print("=" * 65)

    provider = create_ai_provider()

    print(f"Provider: {provider.provider_name}")
    print(f"Model: {provider.model}")

    response = provider.generate(
        system_prompt=(
            "You are the Company Lens research assistant. "
            "Never invent evidence."
        ),
        user_prompt=(
            "Test whether the offline AI provider is operational."
        ),
        context={
            "project": "Company Lens",
            "test_type": "provider_integration",
        },
    )

    print(f"Status: {response.status}")
    print(f"Mock mode: {response.is_mock}")
    print(
        "External API called:",
        response.metadata["external_api_called"],
    )
    print(
        "Input fingerprint:",
        response.input_fingerprint[:16] + "...",
    )

    print("\nProvider output:")
    print(response.output_text)

    if (
        response.status != "mock_success"
        or not response.is_mock
        or response.metadata["external_api_called"]
    ):
        raise RuntimeError("AI provider self-test failed.")

    print("\nSELF TEST PASSED")
    print("=" * 65)

    return True


if __name__ == "__main__":
    run_provider_self_test()
