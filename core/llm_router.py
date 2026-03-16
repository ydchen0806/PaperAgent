"""Unified LLM routing via LiteLLM — supports OpenAI, Claude, Gemini, DeepSeek, Qwen,
plus domestic Chinese proxy services (OpenRouter, SiliconFlow, custom relays)."""

from __future__ import annotations

import logging
import os
from typing import Optional

import litellm

from config.settings import PROVIDER_BASE_URLS, PROVIDER_ENV_KEYS

litellm.drop_params = True
litellm.num_retries = 2
litellm.request_timeout = 120

_log = logging.getLogger("paperagent.llm")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

_custom_base_urls: dict[str, str] = {}


def configure_api_keys(keys: dict[str, str]) -> None:
    """Set API keys as environment variables for LiteLLM to pick up.

    Args:
        keys: mapping of provider name -> api key value,
              e.g. {"OpenAI": "sk-...", "DeepSeek": "sk-..."}
    """
    for provider, key in keys.items():
        if not key:
            continue
        env_var = PROVIDER_ENV_KEYS.get(provider)
        if env_var:
            os.environ[env_var] = key

        # For OpenAI-compatible proxies, also set OPENAI_API_KEY so LiteLLM
        # can authenticate when using the openai/ prefix.
        if provider in ("OpenRouter", "SiliconFlow (硅基流动)", "自定义中转站", "Qwen (通义千问)"):
            os.environ["OPENAI_API_KEY"] = key


def set_custom_base_url(provider: str, url: str) -> None:
    """Register a runtime base URL override (e.g. for '自定义中转站')."""
    if url:
        _custom_base_urls[provider] = url.rstrip("/")


def _resolve_base_url(provider: Optional[str]) -> Optional[str]:
    """Return the API base URL for a provider, checking runtime overrides first,
    then falling back to Streamlit session_state (survives reruns), then static config."""
    if not provider:
        return None
    if provider in _custom_base_urls:
        return _custom_base_urls[provider]

    try:
        import streamlit as st
        ss_url = st.session_state.get("custom_base_url", "")
        if ss_url and provider == "自定义中转站":
            _custom_base_urls[provider] = ss_url.rstrip("/")
            return _custom_base_urls[provider]
    except Exception:
        pass

    return PROVIDER_BASE_URLS.get(provider)


def _ensure_api_keys_configured() -> None:
    """Re-apply API keys from Streamlit session_state if they are missing from env.

    This handles the case where module-level state is lost between Streamlit reruns
    but session_state still holds the keys.
    """
    try:
        import streamlit as st
        keys = st.session_state.get("api_keys", {})
        if keys:
            configure_api_keys(keys)
    except Exception:
        pass


def call_llm(
    prompt: str,
    system_prompt: str = "",
    model: str = "gpt-4o",
    temperature: float = 0.3,
    max_tokens: int = 4096,
    provider: Optional[str] = None,
    timeout: float = 120,
    **kwargs,
) -> str:
    """Call any supported LLM through LiteLLM's unified interface.

    Returns the assistant's text response.
    """
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    extra = {}
    base_url = _resolve_base_url(provider)
    if base_url:
        extra["api_base"] = base_url

    _ensure_api_keys_configured()
    _log.info("call_llm → model=%s  provider=%s  base_url=%s", model, provider, base_url)

    try:
        response = litellm.completion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            **extra,
            **kwargs,
        )
    except Exception as exc:
        msg = str(exc)
        _log.error("LLM call failed: %s", msg[:300])
        if "Model does not exist" in msg or "model_not_found" in msg:
            raise RuntimeError(
                f"模型 '{model}' 在当前 API 服务上不存在。"
                f"请在侧边栏切换到该平台支持的模型。\n原始错误: {msg}"
            ) from exc
        if "AuthenticationError" in type(exc).__name__ or "401" in msg:
            raise RuntimeError(
                f"API Key 认证失败，请检查侧边栏中填写的 Key 是否正确。\n原始错误: {msg}"
            ) from exc
        if "Country" in msg and "not supported" in msg:
            raise RuntimeError(
                f"当前 API 不支持你所在的地区。base_url 可能未正确设置，"
                f"请检查侧边栏的快速配置是否已选择平台并填写 Key。\n"
                f"当前 base_url={base_url}，provider={provider}\n原始错误: {msg}"
            ) from exc
        if "timeout" in msg.lower() or "Timeout" in type(exc).__name__:
            raise RuntimeError(
                f"请求超时（{timeout}s）。可能是网络问题或 API 服务繁忙，请稍后重试。"
            ) from exc
        if "Connection error" in msg or "ConnectionError" in type(exc).__name__:
            raise RuntimeError(
                f"无法连接到 API 服务器。请检查网络连接和代理设置。\n"
                f"当前 base_url={base_url}\n原始错误: {msg[:200]}"
            ) from exc
        if "RPM limit" in msg or "rate_limit" in msg.lower() or "429" in msg:
            raise RuntimeError(
                f"API 请求频率超限（RPM limit）。硅基流动未实名认证账号有请求频率限制。\n"
                f"建议：1) 前往 https://cloud.siliconflow.cn 完成实名认证提升限额\n"
                f"      2) 或在侧边栏切换到其他平台"
            ) from exc
        raise
    return response.choices[0].message.content


def call_llm_stream(
    prompt: str,
    system_prompt: str = "",
    model: str = "gpt-4o",
    temperature: float = 0.3,
    max_tokens: int = 4096,
    provider: Optional[str] = None,
    **kwargs,
):
    """Streaming variant — yields text chunks."""
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    extra = {}
    base_url = _resolve_base_url(provider)
    if base_url:
        extra["api_base"] = base_url

    try:
        response = litellm.completion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
            **extra,
            **kwargs,
        )
    except Exception as exc:
        msg = str(exc)
        if "Model does not exist" in msg or "model_not_found" in msg:
            raise RuntimeError(
                f"模型 '{model}' 在当前 API 服务上不存在。"
                f"请在侧边栏切换到该平台支持的模型。\n原始错误: {msg}"
            ) from exc
        if "AuthenticationError" in type(exc).__name__ or "401" in msg:
            raise RuntimeError(
                f"API Key 认证失败，请检查侧边栏中填写的 Key 是否正确。\n原始错误: {msg}"
            ) from exc
        raise
    try:
        for chunk in response:
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content
    except Exception as exc:
        _log.error("Streaming error: %s", exc)
        raise RuntimeError(f"流式响应出错: {exc}") from exc
