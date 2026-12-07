"""LLM provider registry and unified client helpers.

Supports multiple providers:
  - Anthropic Claude (anthropic SDK)
  - OpenAI (openai SDK)
  - Google Gemini (REST API via requests)
  - OpenAI-compatible endpoints: Groq, OpenRouter, DeepSeek, Mistral, xAI
    (openai SDK with a custom base_url)

Every provider is configured through two environment variables:
  <PROVIDER>_API_KEY  e.g. GROQ_API_KEY
  <PROVIDER>_MODEL    e.g. GROQ_MODEL (optional — falls back to default_model)

Keys can be set in .env or from the web UI (API Keys modal -> POST /api/config).
"""

import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

PROVIDERS = {
    'claude': {
        'label': 'Claude (Anthropic)',
        'protocol': 'anthropic',
        'key_env': 'CLAUDE_API_KEY',
        'model_env': 'CLAUDE_MODEL',
        'default_model': 'claude-sonnet-4-5',
        'base_url': None,
        'max_output': 4000,
    },
    'openai': {
        'label': 'OpenAI (ChatGPT)',
        'protocol': 'openai',
        'key_env': 'OPENAI_API_KEY',
        'model_env': 'OPENAI_MODEL',
        'default_model': 'gpt-5-nano',
        'base_url': None,
        'max_output': 16000,  # reasoning models spend tokens before output
    },
    'gemini': {
        'label': 'Google Gemini',
        'protocol': 'gemini',
        'key_env': 'GEMINI_API_KEY',
        'model_env': 'GEMINI_MODEL',
        'default_model': 'gemini-2.5-flash',
        'base_url': GEMINI_BASE_URL,
        'max_output': 16000,
    },
    'groq': {
        'label': 'Groq (Llama)',
        'protocol': 'openai',
        'key_env': 'GROQ_API_KEY',
        'model_env': 'GROQ_MODEL',
        'default_model': 'llama-3.3-70b-versatile',
        'base_url': 'https://api.groq.com/openai/v1',
        'max_output': 8000,
    },
    'openrouter': {
        'label': 'OpenRouter (any model)',
        'protocol': 'openai',
        'key_env': 'OPENROUTER_API_KEY',
        'model_env': 'OPENROUTER_MODEL',
        'default_model': 'openai/gpt-4o-mini',
        'base_url': 'https://openrouter.ai/api/v1',
        'max_output': 8000,
    },
    'deepseek': {
        'label': 'DeepSeek',
        'protocol': 'openai',
        'key_env': 'DEEPSEEK_API_KEY',
        'model_env': 'DEEPSEEK_MODEL',
        'default_model': 'deepseek-chat',
        'base_url': 'https://api.deepseek.com/v1',
        'max_output': 8000,
    },
    'mistral': {
        'label': 'Mistral AI',
        'protocol': 'openai',
        'key_env': 'MISTRAL_API_KEY',
        'model_env': 'MISTRAL_MODEL',
        'default_model': 'mistral-large-latest',
        'base_url': 'https://api.mistral.ai/v1',
        'max_output': 8000,
    },
    'xai': {
        'label': 'xAI (Grok)',
        'protocol': 'openai',
        'key_env': 'XAI_API_KEY',
        'model_env': 'XAI_MODEL',
        'default_model': 'grok-4',
        'base_url': 'https://api.x.ai/v1',
        'max_output': 8000,
    },
    # Offline template-based demo: no network, no API key. Generates a
    # templated educational video so the full pipeline can be tried in
    # environments where all LLM API hosts are unreachable (e.g. this preview).
    'demo': {
        'label': 'Demo (offline · no API key)',
        'protocol': 'demo',
        'key_env': None,
        'model_env': None,
        'default_model': 'builtin-templates',
        'base_url': None,
        'max_output': 0,
    },
}

# Priority used when llm_provider == 'auto' (first configured provider wins).
# 'demo' comes last: it always "configures", so it must never shadow a real
# provider's key — it is only picked when nothing else is set.
AUTO_PRIORITY = ['claude', 'openai', 'gemini', 'groq', 'openrouter', 'deepseek', 'mistral', 'xai', 'demo']

KEY_ENVS = {cfg['key_env'] for cfg in PROVIDERS.values() if cfg['key_env']}
MODEL_ENVS = {cfg['model_env'] for cfg in PROVIDERS.values() if cfg['model_env']}
TTS_ENVS = {'TTS_MODEL', 'VOICE'}  # empty value clears the override


class GeminiClient:
    """Minimal Google Gemini client (REST). Used only as a marker object —
    the actual call happens in call_llm()."""

    def __init__(self, api_key, base_url=GEMINI_BASE_URL):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')


class ProviderNetworkError(Exception):
    """The LLM API host could not be reached (DNS/firewall/egress blocked).

    This is not retryable: the host is unreachable from this machine, so
    retrying the same request will fail the same way. The message tells the
    user which host is blocked and what to do about it.
    """

    def __init__(self, provider, host, cause):
        self.provider = provider
        self.host = host
        super().__init__(
            f"Cannot reach {host} ({PROVIDERS[provider]['label']}) from this "
            f"environment — outbound connections to it are blocked. The app "
            f"itself is fine; run it on a machine with normal internet access "
            f"(e.g. `docker compose up` or `python src/main.py` locally) to "
            f"use this provider. Original error: {cause}"
        )


def _wrap_network_error(provider, host, error):
    """Convert SDK/network exceptions into a non-retryable ProviderNetworkError"""
    import requests.exceptions as _rex
    if isinstance(error, _rex.RequestException):
        return ProviderNetworkError(provider, host, error.__class__.__name__)
    # openai / anthropic SDK connection errors
    name = error.__class__.__name__
    if name in ('APIConnectionError', 'APIConnectError', 'ConnectError',
                'ConnectTimeout', 'ReadTimeout', 'APITimeoutError'):
        return ProviderNetworkError(provider, host, name)
    return None


def _provider_configured(pid):
    cfg = PROVIDERS[pid]
    if cfg['key_env'] is None:
        return True  # demo provider needs no key
    return bool(os.getenv(cfg['key_env']))


def _build_client(pid):
    cfg = PROVIDERS[pid]
    if cfg['protocol'] == 'demo':
        return None  # handled by demo_provider.py at the call sites
    api_key = os.getenv(cfg['key_env'])
    if cfg['protocol'] == 'anthropic':
        import anthropic
        return anthropic.Anthropic(api_key=api_key)
    if cfg['protocol'] == 'gemini':
        return GeminiClient(api_key, cfg['base_url'])
    # openai protocol (OpenAI itself + all OpenAI-compatible endpoints)
    import openai
    kwargs = {'api_key': api_key}
    if cfg['base_url']:
        kwargs['base_url'] = cfg['base_url']
    return openai.OpenAI(**kwargs)


def setup_llm_client(provider_preference='auto'):
    """Sets up the LLM client based on preference and available API keys.

    Returns {'client', 'provider', 'model'} or raises ValueError when no key
    is configured.
    """
    preference = (provider_preference or 'auto').lower()

    if preference != 'auto':
        if preference not in PROVIDERS:
            raise ValueError(
                f"Unknown provider '{preference}'. Available: {', '.join(PROVIDERS)}"
            )
        if not _provider_configured(preference):
            cfg = PROVIDERS[preference]
            raise ValueError(
                f"{cfg['key_env']} is not set — add it in the API Keys settings "
                f"or your .env file to use {cfg['label']}"
            )
        cfg = PROVIDERS[preference]
        model = (os.getenv(cfg['model_env']) if cfg['model_env'] else None) or cfg['default_model']
        return {
            'client': _build_client(preference),
            'provider': preference,
            'model': model,
        }

    # Auto mode: first configured provider by priority
    for pid in AUTO_PRIORITY:
        if _provider_configured(pid):
            cfg = PROVIDERS[pid]
            model = (os.getenv(cfg['model_env']) if cfg['model_env'] else None) or cfg['default_model']
            return {
                'client': _build_client(pid),
                'provider': pid,
                'model': model,
            }

    key_list = ', '.join(PROVIDERS[pid]['key_env'] for pid in AUTO_PRIORITY)
    raise ValueError(
        f"No API key found! Configure at least one of: {key_list} — "
        f"use the API Keys settings in the web UI or your .env file"
    )


def call_llm(client, provider, model, system_prompt, user_prompt):
    """Send one chat request to any supported provider and return the text.

    Keeps the per-provider quirks that were previously duplicated at every
    call site (max tokens, system prompt placement, response extraction).
    """
    cfg = PROVIDERS[provider]
    protocol = cfg['protocol']
    max_output = cfg['max_output']

    if protocol == 'demo':
        raise ValueError(
            "The demo provider generates content locally — the workflow "
            "handles it before reaching call_llm()"
        )

    if protocol == 'anthropic':
        try:
            response = client.messages.create(
                model=model,
                max_tokens=max_output,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
        except Exception as e:
            wrapped = _wrap_network_error(provider, 'api.anthropic.com', e)
            if wrapped:
                raise wrapped
            raise
        return response.content[0].text.strip()

    if protocol == 'gemini':
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"maxOutputTokens": max_output},
        }
        try:
            resp = requests.post(
                f"{client.base_url}/models/{model}:generateContent",
                headers={"x-goog-api-key": client.api_key,
                         "Content-Type": "application/json"},
                json=payload,
                timeout=300,
            )
        except requests.exceptions.RequestException as e:
            raise ProviderNetworkError(provider, 'generativelanguage.googleapis.com',
                                       e.__class__.__name__)
        if resp.status_code != 200:
            raise Exception(
                f"Gemini API error {resp.status_code}: {resp.text[:500]}"
            )
        data = resp.json()
        candidates = data.get('candidates') or []
        if not candidates:
            raise Exception(f"Gemini returned no candidates: {json.dumps(data)[:500]}")
        parts = candidates[0].get('content', {}).get('parts', [])
        text = ''.join(p.get('text', '') for p in parts)
        return text.strip()

    # openai protocol (OpenAI + Groq + OpenRouter + DeepSeek + Mistral + xAI)
    host = (cfg['base_url'] or 'https://api.openai.com/v1').split('/')[2]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_completion_tokens=max_output,
        )
    except Exception as e:
        wrapped = _wrap_network_error(provider, host, e)
        if wrapped:
            raise wrapped
        raise
    if not response.choices:
        raise Exception("No choices in response")
    content = response.choices[0].message.content
    if content is None:
        finish = getattr(response.choices[0], 'finish_reason', 'unknown')
        raise Exception(f"Provider returned None content (finish_reason: {finish})")
    return content.strip()


def get_config_state():
    """Snapshot of provider configuration for GET /api/config (no secrets)."""
    providers = {}
    for pid in AUTO_PRIORITY:
        cfg = PROVIDERS[pid]
        providers[pid] = {
            'label': cfg['label'],
            'key_env': cfg['key_env'],
            'model_env': cfg['model_env'],
            'default_model': cfg['default_model'],
            'configured': _provider_configured(pid),
            'model': (os.getenv(cfg['model_env']) if cfg['model_env'] else None) or cfg['default_model'],
        }
    return {
        'providers': providers,
        'auto_priority': AUTO_PRIORITY,
        'tts_available': _provider_configured('openai'),  # TTS uses OpenAI's API
        'tts_model': os.getenv('TTS_MODEL') or 'tts-1',
        'voice': os.getenv('VOICE') or 'alloy',
        # legacy flat fields (kept for compatibility)
        'claude_configured': _provider_configured('claude'),
        'openai_configured': _provider_configured('openai'),
        'claude_model': providers['claude']['model'],
        'openai_model': providers['openai']['model'],
    }
