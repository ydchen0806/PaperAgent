"""Shared UI components for PaperAgent pages."""

from __future__ import annotations

import streamlit as st

_TASK_RECOMMENDATIONS: dict[str, dict] = {
    "polish": {
        "label": "✨ 润色",
        "tip": "推荐语言能力强的大模型，润色质量更高",
        "prefer": [
            "DeepSeek-V3.2", "DeepSeek-V3", "gpt-4.1", "gpt-4o",
            "claude-sonnet", "Qwen3.5-122B", "qwen3-max",
            "Kimi-K2.5", "GLM-5", "Qwen3-235B",
        ],
    },
    "figures": {
        "label": "🎨 图表",
        "tip": "推荐代码能力强的模型，生成 Matplotlib/TikZ 更准确",
        "prefer": [
            "Qwen3-Coder", "Qwen2.5-Coder", "DeepSeek-V3.2", "DeepSeek-V3",
            "gpt-4.1", "gpt-4o", "claude-sonnet",
            "Qwen3.5-122B", "qwen3-max",
        ],
    },
    "citations": {
        "label": "📚 引用",
        "tip": "推荐性价比高的模型，引用规划不需要最大模型",
        "prefer": [
            "DeepSeek-V3", "DeepSeek-V3.2", "Qwen3-32B", "Qwen3.5-27B",
            "gpt-4.1-mini", "gemini-2.5-flash", "qwen3-plus",
            "qwen-turbo", "GLM-4-32B", "Qwen3-14B",
        ],
    },
    "analysis": {
        "label": "📊 分析",
        "tip": "推荐速度快的模型，文档分析不需要最强模型",
        "prefer": [
            "DeepSeek-V3", "Qwen3-32B", "gpt-4.1-mini",
            "gemini-2.5-flash", "qwen-turbo", "Qwen3.5-27B",
        ],
    },
    "diagram_prompt": {
        "label": "🏗️ 方法论图",
        "tip": "推荐理解能力强的模型，提取方法论需要深度理解",
        "prefer": [
            "DeepSeek-R1", "QwQ-32B", "DeepSeek-V3.2", "DeepSeek-V3",
            "gpt-4.1", "claude-sonnet", "Qwen3.5-122B",
        ],
    },
}


def _find_best_model(task: str, available_models: list[str]) -> str | None:
    """Find the best model for a task from the available list."""
    prefs = _TASK_RECOMMENDATIONS.get(task, {}).get("prefer", [])
    for keyword in prefs:
        kw_lower = keyword.lower()
        for m in available_models:
            if kw_lower in m.lower():
                return m
    return None


def inline_model_selector(page_key: str = "page") -> tuple[str, str]:
    """Render an inline model selector with smart recommendation.

    Uses a single source of truth: st.session_state.selected_model.
    The selectbox syncs FROM it (via on_change callback), never fights it.

    Returns (model, provider).
    """
    _platform = st.session_state.get("_active_platform_name",
                                      st.session_state.get("selected_provider", ""))
    _base_url = st.session_state.get("custom_base_url", "")
    provider = st.session_state.get("selected_provider", "OpenAI")

    preset_models = list(st.session_state.get("_preset_models", []))
    if not preset_models:
        from config.settings import AVAILABLE_MODELS
        preset_models = AVAILABLE_MODELS.get(provider, ["deepseek/deepseek-chat"])

    # Single source of truth
    from config.settings import DEFAULT_MODEL
    model = st.session_state.get("selected_model", DEFAULT_MODEL)

    # Handle recommendation click (set before widgets exist)
    _rec_flag = f"_apply_rec_{page_key}"
    if st.session_state.get(_rec_flag):
        model = st.session_state.pop(_rec_flag)
        st.session_state.selected_model = model

    recommended = _find_best_model(page_key, preset_models)
    task_info = _TASK_RECOMMENDATIONS.get(page_key, {})

    # Current model display
    model_short = model.split("/")[-1]
    is_recommended = (recommended and model == recommended)
    rec_badge = ' <span style="background:#dcfce7;color:#166534;padding:2px 8px;border-radius:8px;font-size:0.78rem">✅ 推荐</span>' if is_recommended else ""
    st.markdown(
        f'<div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:8px 14px;margin-bottom:8px">'
        f'🤖 当前模型: <strong>{model_short}</strong>{rec_badge}'
        f' &nbsp;|&nbsp; 平台: <strong>{_platform}</strong>'
        f' &nbsp;|&nbsp; API: <code>{_base_url or "默认"}</code>'
        f'</div>',
        unsafe_allow_html=True,
    )

    col_model, col_rec = st.columns([3, 2])

    with col_model:
        current_idx = 0
        if model in preset_models:
            current_idx = preset_models.index(model)

        def _on_model_change():
            sel = st.session_state.get(f"_sel_{page_key}")
            if sel:
                st.session_state.selected_model = sel

        new_model = st.selectbox(
            "切换模型",
            preset_models,
            index=current_idx,
            key=f"_sel_{page_key}",
            on_change=_on_model_change,
        )

    with col_rec:
        if recommended and task_info:
            rec_short = recommended.split("/")[-1]
            if not is_recommended:
                st.caption(f"💡 {task_info['tip']}")
                if st.button(f"一键切换推荐: {rec_short}", key=f"rec_btn_{page_key}", type="secondary"):
                    st.session_state[_rec_flag] = recommended
                    st.rerun()
            else:
                st.caption(f"✅ 已使用推荐模型 — {task_info['tip']}")

    return st.session_state.get("selected_model", model), provider
