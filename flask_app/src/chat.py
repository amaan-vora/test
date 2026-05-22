"""
HR Chatbot — Azure OpenAI Chat Module
Supports two auth modes controlled by USE_MANAGED_IDENTITY env var:
  true  → DefaultAzureCredential (managed identity on Azure App Service, or az login locally)
  false → API key auth (local testing with explicit keys)
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from openai import AzureOpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

# Load .env once at module import time. On Azure App Service this is a no-op
# because variables are injected as real env vars via Application Settings.
_env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(_env_path)


class ChatError(RuntimeError):
    """Raised when the Azure OpenAI call fails."""


def _require(name: str) -> str:
    """Get an env var or raise immediately with the missing name."""
    val = os.environ.get(name)
    if not val:
        raise RuntimeError(
            f"Missing required environment variable: {name}. "
            "Check Application Settings on Azure or your .env file."
        )
    return val


# ── Read configuration once at import time ────────────────────────────────────
_ENDPOINT        = _require("CHATBOT_OPENAI_ENDPOINT")
_DEPLOYMENT      = _require("CHATBOT_OPENAI_DEPLOYMENT")
_API_VERSION     = os.environ.get("CHATBOT_OPENAI_API_VERSION", "2025-01-01-preview")
_SEARCH_ENDPOINT = _require("SEARCH_ENDPOINT")
_SEARCH_INDEX    = _require("SEARCH_INDEX")
_USE_MI          = os.environ.get("USE_MANAGED_IDENTITY", "true").lower() == "true"

# ── Build the Azure OpenAI client once ────────────────────────────────────────
if _USE_MI:
    _credential = DefaultAzureCredential()
    _token_provider = get_bearer_token_provider(
        _credential,
        "https://cognitiveservices.azure.com/.default",
    )
    _client = AzureOpenAI(
        azure_endpoint=_ENDPOINT,
        azure_ad_token_provider=_token_provider,
        api_version=_API_VERSION,
    )
    _search_auth = {"type": "system_assigned_managed_identity"}
else:
    _api_key = _require("CHATBOT_OPENAI_API_KEY")
    _search_key = _require("SEARCH_ADMIN_KEY")
    _client = AzureOpenAI(
        azure_endpoint=_ENDPOINT,
        api_key=_api_key,
        api_version=_API_VERSION,
    )
    _search_auth = {"type": "api_key", "key": _search_key}


# ── Public interface ──────────────────────────────────────────────────────────
def chat(messages: list) -> tuple[str, list]:
    """
    Send conversation history to Azure OpenAI with AI Search RAG.

    Args:
        messages: Full conversation history including system message.
                  Format: [{"role": "user"|"assistant"|"system", "content": str}, ...]

    Returns:
        (response_text, citations)
        citations is a list of dicts with keys: content, url, filepath

    Raises:
        ChatError: If the API call fails for any reason.
    """
    try:
        completion = _client.chat.completions.create(
            model=_DEPLOYMENT,
            messages=messages,
            max_tokens=800,
            temperature=0.7,
            top_p=0.95,
            frequency_penalty=0,
            presence_penalty=0,
            stop=None,
            extra_body={
                "data_sources": [
                    {
                        "type": "azure_search",
                        "parameters": {
                            "endpoint": _SEARCH_ENDPOINT,
                            "index_name": _SEARCH_INDEX,
                            "authentication": _search_auth,
                        },
                    }
                ]
            },
        )
    except Exception as exc:
        raise ChatError(str(exc)) from exc

    output = completion.to_dict()
    response = output["choices"][0]["message"]["content"]

    # Citations may not be present on every response
    context = output["choices"][0]["message"].get("context", {})
    citations = context.get("citations", [])

    return response, citations


def extract_citations(citations: list) -> tuple[list, list, list]:
    """
    Unpack citation dicts into parallel lists.

    Returns:
        (contents, urls, filepaths)
    """
    contents, urls, filepaths = [], [], []
    for c in citations:
        contents.append(c.get("content", ""))
        urls.append(c.get("url", ""))
        filepaths.append(c.get("filepath", ""))
    return contents, urls, filepaths
