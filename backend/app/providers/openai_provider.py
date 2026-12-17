from __future__ import annotations

from typing import Optional

from openai import OpenAI

from app.core.constants import STANDARD_CATEGORIES, VIBE_ATTRIBUTES
from app.core.logging import get_logger
from app.schemas.place import AIPlaceClassificationOutput, AIQueryStructuredOutput

logger = get_logger(__name__)

QUERY_SYSTEM_PROMPT = f"""You convert natural-language activity discovery requests into structured search filters.
Allowed standardized categories: {", ".join(STANDARD_CATEGORIES)}.
Allowed vibe attributes (0.0 to 1.0 targets, and optional importance weights > 0): {", ".join(VIBE_ATTRIBUTES)}.
Price levels: 0 = free, 1 = inexpensive ($), 2 = moderate ($$), 3 = upscale ($$$), 4 = luxury ($$$$).
Rules:
- Omit any field not explicitly or strongly implied by the user's query (leave it null).
- Never invent constraints the user didn't ask for.
- Return valid JSON matching the schema."""

CLASSIFY_SYSTEM_PROMPT = f"""You are a place vibe analyst for Spontaneous.
Given a place's name, category, summary, metadata, and up to 5 visitor reviews:
1. Write a concise, engaging 1-2 sentence description grounded strictly in the provided information.
2. Score each of the 12 vibe attributes between 0.0 and 1.0: {", ".join(VIBE_ATTRIBUTES)}.
CRITICAL: If the provided evidence does NOT support scoring an attribute, return null for that attribute rather than guessing or inventing information."""


def openai_parse_natural_query(
    query: str,
    *,
    api_key: str,
    model: str = "gpt-4o-mini",
    timeout_seconds: float = 20.0,
) -> AIQueryStructuredOutput:
    """Parse a natural-language query into structured filters using OpenAI structured outputs."""
    client = OpenAI(api_key=api_key, timeout=timeout_seconds)
    completion = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": QUERY_SYSTEM_PROMPT},
            {"role": "user", "content": query},
        ],
        response_format=AIQueryStructuredOutput,
        temperature=0.1,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI returned an empty structured query output")
    logger.info("openai_query_parsed", model=model)
    return parsed


def openai_classify_place(
    name: str,
    category: str,
    editorial_summary: Optional[str],
    reviews: list[str],
    price_level: Optional[int],
    rating: Optional[float],
    *,
    api_key: str,
    model: str = "gpt-4o-mini",
    timeout_seconds: float = 20.0,
) -> AIPlaceClassificationOutput:
    """Generate a grounded description and 12 vibe scores using OpenAI structured outputs."""
    client = OpenAI(api_key=api_key, timeout=timeout_seconds)
    reviews_block = "\n".join(f"- {r}" for r in reviews[:5]) if reviews else "No reviews available."
    user_prompt = (
        f"Place Name: {name}\n"
        f"Category: {category}\n"
        f"Rating: {rating if rating is not None else 'Unknown'}\n"
        f"Price Level (0-4): {price_level if price_level is not None else 'Unknown'}\n"
        f"Editorial Summary: {editorial_summary or 'None'}\n"
        f"Reviews:\n{reviews_block}"
    )
    completion = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": CLASSIFY_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format=AIPlaceClassificationOutput,
        temperature=0.1,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI returned an empty classification output")
    logger.info("openai_place_classified", place=name, model=model)
    return parsed
