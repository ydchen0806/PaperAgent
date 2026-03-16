"""PaperAgent — AI-powered academic paper polishing tool."""

import os
_proxy = os.environ.get("PAPERAGENT_PROXY", "")
if _proxy:
    os.environ.setdefault("http_proxy", _proxy)
    os.environ.setdefault("https_proxy", _proxy)
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import streamlit as st

st.set_page_config(
    page_title="PaperAgent",
    page_icon="https://em-content.zobj.net/source/twitter/408/memo_1f4dd.png",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS for a cleaner, more modern look
# ---------------------------------------------------------------------------
st.markdown("""
<style>
/* Sidebar styling */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #f8f9fc 0%, #eef1f8 100%);
}
section[data-testid="stSidebar"] .stSelectbox label,
section[data-testid="stSidebar"] .stTextInput label {
    font-size: 0.85rem;
    font-weight: 500;
    color: #444;
}

/* Hero card */
.hero-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border-radius: 16px;
    padding: 2.5rem 2rem;
    color: white;
    margin-bottom: 1.5rem;
}
.hero-card h1 { color: white; margin: 0 0 0.5rem 0; font-size: 2.2rem; }
.hero-card p  { color: rgba(255,255,255,0.9); margin: 0; font-size: 1.05rem; }

/* Feature cards */
.feature-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; margin: 1.5rem 0; }
.feature-card {
    background: white;
    border: 1px solid #e8eaed;
    border-radius: 12px;
    padding: 1.5rem;
    transition: box-shadow 0.2s, transform 0.2s;
    text-align: center;
}
.feature-card:hover { box-shadow: 0 4px 20px rgba(0,0,0,0.08); transform: translateY(-2px); }
.feature-card .icon { font-size: 2rem; margin-bottom: 0.5rem; }
.feature-card h3 { margin: 0.3rem 0; font-size: 1rem; color: #333; }
.feature-card p  { margin: 0; font-size: 0.85rem; color: #666; }

/* Tier badges */
.tier-badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.75rem;
    font-weight: 600;
    margin-right: 4px;
}
.tier-1 { background: #fef3c7; color: #92400e; }
.tier-2 { background: #dbeafe; color: #1e40af; }
.tier-3 { background: #d1fae5; color: #065f46; }
.tier-4 { background: #f3f4f6; color: #374151; }

/* Step cards */
.step-card {
    background: #f8fafc;
    border-left: 4px solid #667eea;
    border-radius: 0 8px 8px 0;
    padding: 1rem 1.2rem;
    margin: 0.8rem 0;
}
.step-card strong { color: #667eea; }

/* Platform table */
.platform-table {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    border-radius: 8px;
    overflow: hidden;
    border: 1px solid #e5e7eb;
    font-size: 0.9rem;
}
.platform-table th {
    background: #f1f5f9;
    padding: 10px 14px;
    text-align: left;
    font-weight: 600;
    color: #475569;
}
.platform-table td {
    padding: 10px 14px;
    border-top: 1px solid #f1f5f9;
}
.platform-table tr:hover td { background: #f8fafc; }
.free-badge {
    background: #dcfce7;
    color: #166534;
    padding: 2px 8px;
    border-radius: 10px;
    font-size: 0.75rem;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session state — load saved preferences on first run
# ---------------------------------------------------------------------------
from core.persistence import load_config, save_preferences, clear_saved_preferences, get_config_path

def _init_session_state():
    if "session_inited" in st.session_state:
        return

    saved = load_config()

    defaults = {
        "project_dir": None,
        "main_tex_path": None,
        "doc_structure": None,
        "polished_sections": {},
        "accepted_sections": set(),
        "api_keys": saved.get("api_keys", {}),
        "selected_model": saved.get("selected_model", "deepseek/deepseek-chat"),
        "selected_provider": saved.get("selected_provider", "DeepSeek"),
        "polish_tier": saved.get("polish_tier", 2),
        "generated_figures": {},
        "rejected_sections": set(),
        "insertion_results": [],
        "accept_citations": False,
        "pending_bib_entries": [],
        "scholar_results": [],
        "custom_base_url": saved.get("custom_base_url", ""),
        "remember_mode": bool(saved.get("api_keys")),
        "saved_preset_choice": saved.get("preset_choice", ""),
        "saved_preset_key": saved.get("preset_key", ""),
        "saved_custom_model": saved.get("custom_model", ""),
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Re-apply saved API keys so LiteLLM picks them up immediately
    if st.session_state.api_keys:
        from core.llm_router import configure_api_keys, set_custom_base_url
        configure_api_keys(st.session_state.api_keys)
        if st.session_state.custom_base_url:
            set_custom_base_url("自定义中转站", st.session_state.custom_base_url)

    st.session_state.session_inited = True


_init_session_state()

# Clean up old background tasks periodically
from core.background import cleanup_old_tasks
cleanup_old_tasks(max_age_seconds=1800)

# Ensure API keys and base URL are always applied (module-level state may be lost on restart)
if st.session_state.get("api_keys"):
    from core.llm_router import configure_api_keys, set_custom_base_url
    configure_api_keys(st.session_state.api_keys)
    _base = st.session_state.get("custom_base_url", "")
    if _base:
        set_custom_base_url("自定义中转站", _base)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
from config.settings import (
    AVAILABLE_MODELS,
    CUSTOM_URL_PROVIDERS,
    POLISH_LEVELS,
    PROXY_PRESETS,
)

with st.sidebar:
    st.markdown(
        '<div style="text-align:center;padding:0.5rem 0 0.2rem">'
        '<span style="font-size:1.6rem">📝</span>'
        '<h3 style="margin:0.2rem 0 0;font-size:1.2rem">PaperAgent</h3>'
        '<span style="font-size:0.78rem;color:#888">AI 学术论文一键润色</span>'
        '</div>',
        unsafe_allow_html=True,
    )

    # ================================================================
    # 1. API 连接（最重要，放最上面）
    # ================================================================
    st.markdown("---")
    st.markdown("##### ⚡ API 连接")

    preset_key = ""
    saved_preset = st.session_state.get("saved_preset_choice", "")
    default_idx = 0
    preset_names = ["-- 选择平台 --"] + list(PROXY_PRESETS.keys())
    if saved_preset in preset_names:
        default_idx = preset_names.index(saved_preset)

    preset_choice = st.selectbox(
        "平台",
        preset_names,
        index=default_idx,
        key="sb_preset",
        help="选择平台 → 粘贴 Key → 自动连接。推荐 DeepSeek（便宜）或硅基流动（免费模型多）。",
    )

    if preset_choice != "-- 选择平台 --":
        preset = PROXY_PRESETS[preset_choice]

        saved_pkey = st.session_state.get("saved_preset_key", "")
        preset_key = st.text_input(
            "API Key",
            type="password",
            key="preset_api_key",
            value=saved_pkey,
            placeholder="粘贴 API Key...",
        )
        if preset_key:
            from core.llm_router import configure_api_keys, set_custom_base_url
            set_custom_base_url("自定义中转站", preset["url"])
            configure_api_keys({"自定义中转站": preset_key})
            st.session_state.api_keys["自定义中转站"] = preset_key
            st.session_state.selected_provider = "自定义中转站"
            st.session_state.custom_base_url = preset["url"]
            if not st.session_state.get("_preset_models"):
                st.session_state.selected_model = preset.get("default_model", "openai/deepseek-chat")
            st.session_state._preset_models = preset.get("models", [])
            st.session_state._active_platform_name = preset_choice

            st.markdown(
                f'<div style="background:#dcfce7;border-radius:8px;padding:6px 10px;'
                f'font-size:0.82rem;color:#166534;margin:4px 0">'
                f'✅ <b>{preset_choice}</b> 已连接</div>',
                unsafe_allow_html=True,
            )
        else:
            st.caption(f"💡 {preset['note']}")
            st.markdown(f"[🔗 注册获取 Key →]({preset['register']})")
    else:
        if not st.session_state.get("api_keys"):
            st.caption("👆 选择一个平台开始使用")

    # ================================================================
    # 2. 模型选择（紧跟 API，联动显示）
    # ================================================================
    st.markdown("---")
    st.markdown("##### 🤖 模型")

    preset_models = st.session_state.get("_preset_models", [])

    if preset_models and st.session_state.get("selected_provider") == "自定义中转站":
        models = preset_models
    else:
        provider = st.session_state.get("selected_provider", "DeepSeek")
        models = AVAILABLE_MODELS.get(provider, ["deepseek/deepseek-chat"])

    saved_model = st.session_state.get("selected_model", "")
    model_idx = 0
    if saved_model in models:
        model_idx = models.index(saved_model)

    model = st.selectbox("选择模型", models, index=model_idx, key="sb_model", label_visibility="collapsed")
    st.session_state.selected_model = model

    # ================================================================
    # 3. 润色等级
    # ================================================================
    st.markdown("---")
    st.markdown("##### 📊 润色等级")

    tier_labels = [pl.name for pl in POLISH_LEVELS]
    saved_tier = st.session_state.get("polish_tier", 2)
    tier_default = max(0, min(3, saved_tier - 1))
    tier_idx = st.select_slider(
        "期刊分区",
        options=list(range(4)),
        format_func=lambda i: tier_labels[i],
        value=tier_default,
        key="sb_tier_slider",
        label_visibility="collapsed",
    )
    st.session_state.polish_tier = POLISH_LEVELS[tier_idx].tier
    selected_pl = POLISH_LEVELS[tier_idx]

    tier_colors = ["tier-1", "tier-2", "tier-3", "tier-4"]
    st.markdown(
        f'<span class="tier-badge {tier_colors[tier_idx]}">{selected_pl.target}</span>',
        unsafe_allow_html=True,
    )
    st.caption(selected_pl.strategy)

    # ================================================================
    # 4. 项目状态 + 快捷导航
    # ================================================================
    st.markdown("---")
    if st.session_state.project_dir:
        doc = st.session_state.get("doc_structure")
        if doc and doc.title:
            st.markdown(f"📂 **{doc.title[:40]}{'...' if len(doc.title) > 40 else ''}**")
        else:
            st.markdown("📂 **项目已加载**")
        st.caption(str(st.session_state.project_dir).split("/")[-1])

        polished_n = len(st.session_state.get("polished_sections", {}))
        accepted_n = len(st.session_state.get("accepted_sections", set()))
        if polished_n:
            st.markdown(f"✨ 已润色 **{polished_n}** 节 · ✅ 已接受 **{accepted_n}** 节")

        st.markdown("---")
        st.markdown("##### 🧭 快捷导航")
        st.page_link("pages/1_project_import.py", label="📁 导入项目", use_container_width=True)
        st.page_link("pages/2_analysis.py", label="🔍 文档分析", use_container_width=True)
        st.page_link("pages/3_polish.py", label="✨ 文本润色", use_container_width=True)
        st.page_link("pages/4_figures.py", label="🎨 图表重绘", use_container_width=True)
        st.page_link("pages/6_citations.py", label="📚 引用管理", use_container_width=True)
        st.page_link("pages/5_export.py", label="📦 导出结果", use_container_width=True)
        st.page_link("pages/8_batch.py", label="📦 批量处理", use_container_width=True)
        st.page_link("pages/7_arxiv.py", label="🚀 arXiv 提交", use_container_width=True)
    else:
        st.info("📁 尚未加载项目", icon="📁")
        st.page_link("pages/1_project_import.py", label="🚀 开始导入项目", use_container_width=True)

    # ================================================================
    # 5. 高级配置（折叠）
    # ================================================================
    st.markdown("---")
    with st.expander("🔧 高级设置", expanded=False):
        # Direct provider API keys
        st.caption("直接填写各平台 API Key（高级用户）")
        api_keys = {}
        for prov in AVAILABLE_MODELS:
            if prov == "自定义中转站":
                continue
            key = st.text_input(
                prov,
                type="password",
                key=f"apikey_{prov}",
                value=st.session_state.api_keys.get(prov, ""),
                placeholder="sk-...",
            )
            if key:
                api_keys[prov] = key

        custom_url = st.text_input(
            "自定义 Base URL",
            value=st.session_state.get("custom_base_url", ""),
            placeholder="https://your-proxy.com/v1",
            key="custom_url_input",
        )
        if custom_url:
            st.session_state.custom_base_url = custom_url
            from core.llm_router import set_custom_base_url
            set_custom_base_url("自定义中转站", custom_url)

        custom_model_val = st.text_input(
            "自定义模型名",
            value=st.session_state.get("saved_custom_model", ""),
            placeholder="e.g. openai/gpt-4.1",
            key="custom_model_input",
            help="覆盖上方模型选择，留空则使用选择的模型",
        )
        if custom_model_val:
            st.session_state.selected_model = custom_model_val

        st.session_state.api_keys.update(api_keys)
        if api_keys:
            from core.llm_router import configure_api_keys
            configure_api_keys(api_keys)

    # ================================================================
    # 6. 记忆模式（底部）
    # ================================================================
    st.markdown("---")
    remember = st.toggle(
        "💾 记住配置",
        value=st.session_state.get("remember_mode", False),
        key="tgl_remember",
        help="开启后自动保存 API Key、模型、润色等级到本地",
    )
    st.session_state.remember_mode = remember

    if remember:
        def _do_save():
            save_preferences(
                api_keys=st.session_state.api_keys,
                selected_provider=st.session_state.selected_provider,
                selected_model=st.session_state.selected_model,
                polish_tier=st.session_state.polish_tier,
                preset_choice=preset_choice if preset_choice != "-- 选择平台 --" else "",
                preset_key=preset_key if preset_choice != "-- 选择平台 --" else "",
                custom_base_url=st.session_state.get("custom_base_url", ""),
                custom_model=st.session_state.get("custom_model_input", ""),
            )

        if st.session_state.api_keys:
            _do_save()

        scol1, scol2 = st.columns(2)
        with scol1:
            if st.button("💾 保存", key="btn_save_prefs", use_container_width=True):
                _do_save()
                st.toast("配置已保存!", icon="💾")
        with scol2:
            if st.button("🗑️ 清除", key="btn_clear_prefs", use_container_width=True):
                clear_saved_preferences()
                st.session_state.remember_mode = False
                st.rerun()


# ---------------------------------------------------------------------------
# Main content
# ---------------------------------------------------------------------------
if not st.session_state.project_dir:
    # ---- Hero ----
    st.markdown("""
    <div class="hero-card">
        <h1>📝 PaperAgent</h1>
        <p>AI 驱动的学术论文一键润色工具 — 文字润色 · 图表重绘 · 参考文献检查 · 一键导出</p>
    </div>
    """, unsafe_allow_html=True)

    # ---- Feature cards ----
    st.markdown("""
    <div class="feature-grid">
        <div class="feature-card">
            <div class="icon">✨</div>
            <h3>智能润色</h3>
            <p>按 1-4 区分级润色，从顶刊到普通期刊全覆盖</p>
        </div>
        <div class="feature-card">
            <div class="icon">📊</div>
            <h3>图表重绘</h3>
            <p>matplotlib 数据图 + PaperBanana 方法论图</p>
        </div>
        <div class="feature-card">
            <div class="icon">🔍</div>
            <h3>文献检查</h3>
            <p>自动检测缺失引用、未使用条目、格式问题</p>
        </div>
        <div class="feature-card">
            <div class="icon">🤖</div>
            <h3>多模型支持</h3>
            <p>GPT / Claude / Gemini / DeepSeek / Qwen 一键切换</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ---- Quick start steps ----
    st.markdown("### 🚀 三步开始")

    st.markdown("""
    <div class="step-card">
        <strong>Step 1</strong> — 获取 API Key（左侧「快速配置」选择平台）
    </div>
    <div class="step-card">
        <strong>Step 2</strong> — 选择模型和润色等级
    </div>
    <div class="step-card">
        <strong>Step 3</strong> — 导入论文项目，点击「一键润色」
    </div>
    """, unsafe_allow_html=True)

    st.markdown("")

    # ---- API platform comparison ----
    with st.expander("📋 API 平台对比 — 哪个最便宜？", expanded=True):
        st.markdown("""
<table class="platform-table">
<thead>
<tr><th>平台</th><th>特点</th><th>免费额度</th><th>支付方式</th><th>注册</th></tr>
</thead>
<tbody>
<tr>
    <td><strong>DeepSeek 官方</strong></td>
    <td>国内直连，价格极低 (¥1/百万tokens)</td>
    <td><span class="free-badge">500万 tokens</span></td>
    <td>支付宝</td>
    <td><a href="https://platform.deepseek.com/api_keys" target="_blank">注册 →</a></td>
</tr>
<tr>
    <td><strong>SiliconFlow 硅基流动</strong></td>
    <td>200+ 模型聚合，9B以下永久免费</td>
    <td><span class="free-badge">注册送额度</span></td>
    <td>微信 / 支付宝</td>
    <td><a href="https://cloud.siliconflow.cn/account/ak" target="_blank">注册 →</a></td>
</tr>
<tr>
    <td><strong>通义千问 百炼</strong></td>
    <td>阿里云平台，Qwen3 系列</td>
    <td><span class="free-badge">有免费额度</span></td>
    <td>支付宝</td>
    <td><a href="https://bailian.console.aliyun.com/#/api-key" target="_blank">注册 →</a></td>
</tr>
<tr>
    <td><strong>OpenRouter</strong></td>
    <td>国际聚合 60+ 模型 (GPT/Claude/Gemini)</td>
    <td>10K tokens</td>
    <td>支付宝 / 信用卡</td>
    <td><a href="https://openrouter.ai/keys" target="_blank">注册 →</a></td>
</tr>
<tr>
    <td><strong>API易</strong></td>
    <td>中转站，1:7 汇率</td>
    <td>$0.1</td>
    <td>支付宝 / 微信</td>
    <td><a href="https://apiyi.com" target="_blank">注册 →</a></td>
</tr>
<tr>
    <td><strong>OpenAI 官方</strong></td>
    <td>GPT-4.1 / o3-mini 等最新模型</td>
    <td>—</td>
    <td>国际信用卡</td>
    <td><a href="https://platform.openai.com/api-keys" target="_blank">注册 →</a></td>
</tr>
</tbody>
</table>
        """, unsafe_allow_html=True)

    st.markdown("")
    st.page_link("pages/1_project_import.py", label="📁 开始导入项目", icon="🚀")

else:
    # ---- Dashboard when project is loaded ----
    st.markdown("""
    <div class="hero-card" style="padding: 1.5rem 2rem;">
        <h1 style="font-size: 1.6rem;">📝 PaperAgent</h1>
        <p>项目已加载，选择下方功能开始工作</p>
    </div>
    """, unsafe_allow_html=True)

    cols = st.columns(8)
    pages = [
        ("pages/1_project_import.py", "📁 导入", "📁"),
        ("pages/2_analysis.py", "🔍 分析", "🔍"),
        ("pages/3_polish.py", "✨ 润色", "✨"),
        ("pages/4_figures.py", "📊 图表", "📊"),
        ("pages/6_citations.py", "📚 引用", "📚"),
        ("pages/5_export.py", "📦 导出", "📦"),
        ("pages/8_batch.py", "📋 批量", "📋"),
        ("pages/7_arxiv.py", "🚀 提交", "🚀"),
    ]
    for col, (page, label, icon) in zip(cols, pages):
        with col:
            st.page_link(page, label=label, icon=icon, use_container_width=True)

    if st.session_state.doc_structure:
        doc = st.session_state.doc_structure

        st.markdown("")
        if doc.title:
            st.markdown(f"**论文标题：** {doc.title}")

        st.markdown("")
        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("📄 Sections", len(doc.sections))
        mc2.metric("🖼️ Figures", len(doc.figures))
        mc3.metric("📋 Tables", len(doc.tables))
        mc4.metric("📚 Citations", len(doc.citations))

        polished_count = len(st.session_state.polished_sections)
        accepted_count = len(st.session_state.accepted_sections)
        if polished_count > 0:
            st.markdown("")
            p1, p2 = st.columns(2)
            p1.metric("✨ 已润色", polished_count)
            p2.metric("✅ 已接受", accepted_count)
