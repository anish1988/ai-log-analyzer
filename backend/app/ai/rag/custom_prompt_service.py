
"""
AI Log Analyzer - Custom Prompt Service

Responsibilities:
    - Normalize and validate custom prompts.
    - Generate deterministic SHA-256 hashes.
    - Generate independent custom prompt embeddings.
    - Validate embedding dimensions and values.
    - Generate default prompt compatibility hashes.

This service does not modify the existing error embedding workflow.
"""

from __future__ import annotations

import hashlib
import json
import math
import os

from dataclasses import dataclass

from app.ai.rag.embedding_service import EmbeddingService


# ============================================================================
# CONSTANTS
# ============================================================================

MAX_CUSTOM_PROMPT_LENGTH = 5000

EXPECTED_EMBEDDING_DIMENSION = 1536

PROMPT_HASH_VERSION = "v1"


# ============================================================================
# CUSTOM PROMPT CONTEXT
# ============================================================================

@dataclass
class CustomPromptContext:
    """
    Prepared custom prompt information.

    This context can be generated once per analysis request
    and reused across all selected errors.
    """

    custom_prompt: str

    custom_prompt_hash: str

    custom_prompt_embedding: list[float]

    embedding_provider: str

    embedding_model: str

    embedding_dimension: int


# ============================================================================
# CUSTOM PROMPT SERVICE
# ============================================================================

class CustomPromptService:
    """
    Prepare custom prompts for semantic RAG retrieval.
    """

    def __init__(
        self,
        *,
        embedding_service: EmbeddingService | None = None,
    ) -> None:

        self._embedding_service = embedding_service

    # ========================================================================
    # PROMPT NORMALIZATION
    # ========================================================================

    @staticmethod
    def normalize_prompt(
        custom_prompt: str | None,
    ) -> str | None:
        """
        Normalize an optional custom prompt.

        Preserve case, punctuation and internal whitespace
        because they may affect the meaning of instructions.
        """

        if custom_prompt is None:
            return None

        if not isinstance(custom_prompt, str):
            raise TypeError(
                "Custom prompt must be a string."
            )

        normalized_prompt = (
            custom_prompt
            .replace("\r\n", "\n")
            .replace("\r", "\n")
            .strip()
        )

        if not normalized_prompt:
            return None

        if len(normalized_prompt) > MAX_CUSTOM_PROMPT_LENGTH:
            raise ValueError(
                f"Custom prompt cannot exceed "
                f"{MAX_CUSTOM_PROMPT_LENGTH} characters."
            )

        if "\x00" in normalized_prompt:
            raise ValueError(
                "Custom prompt contains an invalid null character."
            )

        return normalized_prompt

    # ========================================================================
    # CUSTOM PROMPT HASH
    # ========================================================================

    @classmethod
    def generate_prompt_hash(
        cls,
        custom_prompt: str,
    ) -> str:
        """
        Generate a deterministic SHA-256 hash.

        Used for exact custom prompt matching.
        """

        normalized_prompt = cls.normalize_prompt(
            custom_prompt
        )

        if normalized_prompt is None:
            raise ValueError(
                "Cannot generate a hash for an empty custom prompt."
            )

        return hashlib.sha256(
            normalized_prompt.encode("utf-8")
        ).hexdigest()

    # ========================================================================
    # DEFAULT PROMPT COMPATIBILITY HASH
    # ========================================================================

    @staticmethod
    def generate_default_prompt_hash(
        *,
        log_type: str,
        system_prompt: str,
        user_prompt_template: str,
        response_schema: dict,
    ) -> str:
        """
        Generate a compatibility hash for the analysis contract.

        Runtime error data and historical RAG results must not
        be included in this hash.
        """

        payload = {
            "hash_version": PROMPT_HASH_VERSION,
            "log_type": log_type.strip().lower(),
            "system_prompt": system_prompt,
            "user_prompt_template": user_prompt_template,
            "response_schema": response_schema,
        }

        serialized_payload = json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            serialized_payload.encode("utf-8")
        ).hexdigest()

    # ========================================================================
    # EMBEDDING CONFIGURATION
    # ========================================================================

    @staticmethod
    def get_embedding_configuration() -> tuple[str, str]:
        """
        Resolve the configured embedding provider and model.
        """

        provider = os.getenv(
            "AI_PROVIDER",
            "openai",
        ).lower()

        if provider == "gemini":

            model = os.getenv(
                "GEMINI_EMBEDDING_MODEL",
                "gemini-embedding-001",
            )

        elif provider == "openai":

            model = os.getenv(
                "OPENAI_EMBEDDING_MODEL",
                "text-embedding-3-small",
            )

        else:

            raise ValueError(
                f"Unsupported embedding provider: {provider}"
            )

        return provider, model

    # ========================================================================
    # EMBEDDING VALIDATION
    # ========================================================================

    @staticmethod
    def validate_embedding(
        embedding: list[float],
    ) -> None:
        """
        Validate compatibility with PostgreSQL VECTOR(1536).
        """

        if not embedding:
            raise ValueError(
                "Custom prompt embedding cannot be empty."
            )

        if len(embedding) != EXPECTED_EMBEDDING_DIMENSION:
            raise ValueError(
                "Invalid custom prompt embedding dimension. "
                f"Expected {EXPECTED_EMBEDDING_DIMENSION}, "
                f"received {len(embedding)}."
            )

        if not all(
            math.isfinite(value)
            for value in embedding
        ):
            raise ValueError(
                "Custom prompt embedding contains invalid values."
            )

        if not any(
            value != 0.0
            for value in embedding
        ):
            raise ValueError(
                "Custom prompt embedding cannot be a zero vector."
            )

    # ========================================================================
    # PREPARE CUSTOM PROMPT CONTEXT
    # ========================================================================

    async def prepare_custom_prompt(
        self,
        custom_prompt: str | None,
    ) -> CustomPromptContext | None:
        """
        Prepare a custom prompt for semantic RAG retrieval.

        An empty or missing custom prompt does not trigger
        an embedding API call.
        """

        normalized_prompt = self.normalize_prompt(
            custom_prompt
        )

        if normalized_prompt is None:
            return None

        prompt_hash = self.generate_prompt_hash(
            normalized_prompt
        )

        provider, model = self.get_embedding_configuration()

        if self._embedding_service is None:

            self._embedding_service = EmbeddingService(
                model=model,
            )

        embedding = await self._embedding_service.embed_text(
            normalized_prompt
        )

        self.validate_embedding(
            embedding
        )

        return CustomPromptContext(
            custom_prompt=normalized_prompt,
            custom_prompt_hash=prompt_hash,
            custom_prompt_embedding=embedding,
            embedding_provider=provider,
            embedding_model=model,
            embedding_dimension=len(embedding),
        )
