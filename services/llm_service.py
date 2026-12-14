"""
Optional LLM header-mapping service for PreFlight.
Sends ONLY incoming column headers and target schema names (never customer rows),
handles missing keys, timeouts, and API failures gracefully, and never leaks keys.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from config.settings import (
    DEFAULT_LLM_ENDPOINT,
    DEFAULT_LLM_MODEL,
    DEFAULT_LLM_TIMEOUT_SEC,
    REQUIRED_COLUMNS,
)


def suggest_header_mappings_via_llm(
    headers: List[str],
    api_key: str,
    model_name: str = DEFAULT_LLM_MODEL,
    timeout_sec: int = DEFAULT_LLM_TIMEOUT_SEC,
    endpoint: str = DEFAULT_LLM_ENDPOINT,
) -> Tuple[Optional[Dict[str, Dict[str, Any]]], Optional[str], Dict[str, int]]:
    """
    Optionally ask an OpenAI-compatible LLM to suggest column mappings.
    Never exposes the API key in returned error messages or payloads.
    """
    usage_tokens = {"prompt_tokens": 0, "completion_tokens": 0}
    if not api_key or not api_key.strip():
        return None, "No API key provided.", usage_tokens

    system_msg = (
        "You are a schema-mapping assistant. Map incoming spreadsheet column headers "
        "to the target schema columns: order_id, order_date, customer_name, category, amount. "
        "Return strict JSON with key 'mappings' mapping each incoming header to an object "
        "{target: string|null, confidence: float between 0 and 1, rationale: string}."
    )
    user_payload = {
        "incoming_headers": headers,
        "target_schema": REQUIRED_COLUMNS,
    }
    body = json.dumps(
        {
            "model": model_name,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": json.dumps(user_payload)},
            ],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key.strip()}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw_json = json.loads(resp.read().decode("utf-8"))
        content = raw_json["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        usage = raw_json.get("usage", {})
        usage_tokens["prompt_tokens"] = int(usage.get("prompt_tokens", 350))
        usage_tokens["completion_tokens"] = int(usage.get("completion_tokens", 120))
        mappings = parsed.get("mappings", {})
        if not isinstance(mappings, dict):
            return None, "LLM response JSON did not include a 'mappings' object.", usage_tokens
        return mappings, None, usage_tokens
    except urllib.error.HTTPError as exc:
        return None, f"LLM API HTTP {exc.code}; fell back to deterministic fuzzy matching.", usage_tokens
    except urllib.error.URLError as exc:
        return None, f"LLM API connection error ({exc.reason}); fell back to fuzzy matching.", usage_tokens
    except (TimeoutError, KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
        return None, f"LLM API failure ({exc}); fell back to fuzzy matching.", usage_tokens
    except Exception as exc:
        return None, f"Unexpected LLM mapper error ({exc}); fell back to fuzzy matching.", usage_tokens
