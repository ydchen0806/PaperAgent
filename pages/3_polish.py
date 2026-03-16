"""Page 3: 文本润色 — 逐节润色并对比差异。"""

import time
import streamlit as st

st.set_page_config(page_title="文本润色 - PaperAgent", page_icon="✨", layout="wide")
st.title("✨ 文本润色")

st.info(
    "**功能说明：** 使用 AI 对论文文本进行学术润色。\n"
    "- **一键全部润色**：自动润色所有章节和摘要，适合快速处理\n"
    "- **逐节润色**：展开单个章节，点击「润色」按钮单独处理\n"
    "- **对比查看**：左右对比原文和润色结果，支持 Diff 高亮显示\n"
    "- **接受/拒绝**：对每个章节的润色结果可以单独接受或拒绝\n"
    "- **导出**：接受后前往「📦 导出」页面，将润色内容写入新 .tex 文件（不覆盖原文）\n\n"
    "润色等级在左侧边栏设置（1区顶刊 → 4区普通期刊），等级越高改动越大。\n"
    "**需要先在侧边栏配置 API Key。**",
    icon="💡",
)

if not st.session_state.get("doc_structure"):
    st.warning("请先导入论文项目。")
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
    st.stop()

# --- API key check ---
if not st.session_state.get("api_keys"):
    st.error("⚠️ 尚未配置 API Key，请先在左侧边栏「快速配置」中填写。")
    st.stop()

doc = st.session_state.doc_structure

from config.settings import POLISH_LEVELS, POLISH_MODES, ALL_POLISH_OPTIONS
from core.page_utils import inline_model_selector
from agents.polish_agent import _section_key

# --- Polish mode selector (inline) ---
st.markdown("#### 🎯 润色模式")

_cat_col1, _cat_col2 = st.columns(2)

with _cat_col1:
    _intensity_options = {f"{l.icon} {l.name}": l for l in POLISH_LEVELS}
    _intensity_choice = st.selectbox(
        "按改动强度（分区）",
        list(_intensity_options.keys()),
        index=min(st.session_state.get("polish_tier", 2) - 1, len(POLISH_LEVELS) - 1),
        key="polish_intensity_sel",
    )

with _cat_col2:
    _mode_options = {f"{m.icon} {m.name}": m for m in POLISH_MODES}
    _mode_options_list = ["-- 不使用功能模式 --"] + list(_mode_options.keys())
    _saved_mode_idx = st.session_state.get("_polish_mode_idx", 0)
    _mode_choice = st.selectbox(
        "按润色目标（功能型）",
        _mode_options_list,
        index=_saved_mode_idx,
        key="polish_mode_sel",
    )

# Determine active level: functional mode takes priority if selected
if _mode_choice != "-- 不使用功能模式 --":
    level = _mode_options[_mode_choice]
    st.session_state._polish_mode_idx = _mode_options_list.index(_mode_choice)
else:
    level = _intensity_options[_intensity_choice]
    st.session_state._polish_mode_idx = 0
    st.session_state.polish_tier = level.tier

tier = level.tier

st.markdown(
    f'<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:10px;padding:10px 16px;margin:6px 0">'
    f'{level.icon} <strong>{level.name}</strong> — {level.strategy}<br>'
    f'<span style="font-size:0.85rem;color:#64748b">适用: {level.target}</span>'
    f'</div>',
    unsafe_allow_html=True,
)

model, provider = inline_model_selector("polish")

# --- One-click polish all ---
st.subheader("🚀 一键全部润色")

_content_count = sum(1 for s in doc.sections if not s.is_empty)
_empty_count = len(doc.sections) - _content_count
_total_polish = _content_count + (1 if doc.abstract else 0)
st.caption(f"共 {len(doc.sections)} 个章节，其中 {_content_count} 个有内容"
           f"{'、' + str(_empty_count) + ' 个为标题容器（自动跳过）' if _empty_count else ''}"
           f"{'，加上摘要' if doc.abstract else ''}，实际润色 **{_total_polish}** 个部分。")

from core.background import submit_task, get_task, clear_task, TaskStatus, update_task_progress

_TASK_ID = "polish_all"
_bg = get_task(_TASK_ID)

is_running = bool(_bg and _bg.status == TaskStatus.RUNNING)

col_btn, col_cancel = st.columns([1, 1])

with col_btn:
    polish_all = st.button(
        "⏳ 润色中..." if is_running else "一键润色所有章节",
        type="primary",
        key="btn_polish_all",
        disabled=is_running,
    )

with col_cancel:
    if is_running:
        if st.button("⏹️ 取消润色", key="btn_cancel_polish"):
            clear_task(_TASK_ID)
            st.rerun()

if polish_all and not is_running:
    from agents.polish_agent import polish_full_document

    def _bg_polish(sections, abstract, tier, model, provider):
        total = len(sections) + (1 if abstract else 0)
        def _cb(cur, tot, title):
            update_task_progress(_TASK_ID, cur / max(tot, 1), f"正在润色: {title} ({cur}/{tot})")
        return polish_full_document(
            sections=sections, abstract=abstract,
            tier=tier, model=model, provider=provider,
            progress_callback=_cb,
        )

    st.session_state._polish_task_model = model.split("/")[-1]
    submit_task(
        _TASK_ID, _bg_polish,
        args=(doc.sections, doc.abstract, tier, model, provider),
    )
    st.rerun()

# Show background task status
_bg = get_task(_TASK_ID)
if _bg:
    if _bg.status == TaskStatus.RUNNING:
        _task_model = st.session_state.get("_polish_task_model", "")
        st.progress(_bg.progress, text=f"{_bg.message} — 已用 {_bg.elapsed:.0f}s")
        st.caption(f"💡 使用模型: **{_task_model}** | 可以切换到其他页面，润色会在后台继续运行。如果模型不对，点击上方「⏹️ 取消润色」重新选择。")
        time.sleep(2)
        st.rerun()
    elif _bg.status == TaskStatus.COMPLETED:
        st.session_state.polished_sections = _bg.result
        st.success(f"✅ 全部完成！共润色 {len(_bg.result)} 个部分，耗时 {_bg.elapsed:.1f}s")
        clear_task(_TASK_ID)
    elif _bg.status == TaskStatus.FAILED:
        st.error(f"润色失败: {_bg.error}")
        if st.button("清除错误", key="btn_clear_polish_err"):
            clear_task(_TASK_ID)
            st.rerun()

st.divider()

# --- Abstract ---
if doc.abstract:
    st.subheader("摘要")
    col_orig, col_pol = st.columns(2)

    with col_orig:
        st.markdown("**原文**")
        st.text_area("Original abstract", doc.abstract, height=200, key="abs_orig", disabled=True, label_visibility="collapsed")

    polished_abs = st.session_state.polished_sections.get("__abstract__", "")
    with col_pol:
        st.markdown("**润色后**")
        if polished_abs:
            st.text_area("Polished abstract", polished_abs, height=200, key="abs_pol", disabled=True, label_visibility="collapsed")

            from core.diff_generator import compute_change_stats
            stats = compute_change_stats(doc.abstract, polished_abs)
            st.caption(f"修改比例: {stats['change_ratio']}%")

            if st.button("✅ 接受摘要润色", key="btn_accept_abs"):
                st.session_state.accepted_sections.add("__abstract__")
                st.success("已接受！前往「📦 导出」页面可将修改写入 .tex 文件。")
        else:
            if st.button("✨ 润色摘要", key="btn_polish_abs"):
                from agents.polish_agent import polish_abstract
                _p = st.progress(0, text="正在润色摘要...")
                t0 = time.time()
                _p.progress(20, text="AI 正在处理...")
                try:
                    result = polish_abstract(doc.abstract, tier, model, provider)
                    elapsed = time.time() - t0
                    _p.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                    st.session_state.polished_sections["__abstract__"] = result
                    st.rerun()
                except Exception as exc:
                    _p.empty()
                    st.error(f"润色摘要失败: {exc}")

    if polished_abs:
        with st.expander("查看 Diff 对比"):
            from core.diff_generator import side_by_side_html
            diff_html = side_by_side_html(doc.abstract, polished_abs)
            st.html(diff_html)

st.divider()

# --- Section-by-section polishing ---
st.subheader("📝 逐节润色")

for i, section in enumerate(doc.sections):
    sec_key = _section_key(i, section.title)
    is_accepted = sec_key in st.session_state.get("accepted_sections", set())
    polished = st.session_state.polished_sections.get(sec_key, "")

    if section.is_empty:
        status_icon = "📂"
    elif is_accepted:
        status_icon = "✅"
    elif polished:
        status_icon = "✨"
    else:
        status_icon = "📝"

    with st.expander(f"{status_icon} {section.title} ({section.level})", expanded=False):
        if section.is_empty:
            st.caption("📂 此章节为标题容器，实际内容在其子章节中，无需单独润色。")
            continue

        col_orig, col_pol = st.columns(2)

        with col_orig:
            st.markdown("**原文**")
            st.text_area(
                "Original content", section.content[:3000], height=300,
                key=f"sec_orig_{i}", disabled=True, label_visibility="collapsed",
            )

        with col_pol:
            st.markdown("**润色后**")
            if polished:
                st.text_area(
                    "Polished content", polished[:3000], height=300,
                    key=f"sec_pol_{i}", disabled=True, label_visibility="collapsed",
                )

                from core.diff_generator import compute_change_stats
                stats = compute_change_stats(section.content, polished)
                st.caption(f"修改比例: {stats['change_ratio']}%")
            else:
                st.caption("尚未润色。")

        btn_col1, btn_col2, btn_col3 = st.columns(3)
        with btn_col1:
            if st.button("✨ 润色", key=f"btn_pol_{i}"):
                from agents.polish_agent import polish_section
                _p = st.progress(0, text=f"正在润色「{section.title}」...")
                t0 = time.time()
                _p.progress(15, text="AI 正在处理...")
                try:
                    result = polish_section(section, tier, model, provider)
                    elapsed = time.time() - t0
                    _p.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                    st.session_state.polished_sections[sec_key] = result
                    st.rerun()
                except Exception as exc:
                    _p.empty()
                    st.error(f"润色失败: {exc}")
        with btn_col2:
            if polished and st.button("✅ 接受", key=f"btn_acc_{i}"):
                st.session_state.accepted_sections.add(sec_key)
                st.success("已接受！")
                st.rerun()
        with btn_col3:
            if polished and st.button("❌ 拒绝", key=f"btn_rej_{i}"):
                del st.session_state.polished_sections[sec_key]
                st.session_state.accepted_sections.discard(sec_key)
                st.rerun()

        if polished:
            with st.expander("查看 Diff 对比"):
                from core.diff_generator import side_by_side_html
                diff_html = side_by_side_html(section.content, polished)
                st.html(diff_html)

# --- Accepted summary ---
_accepted = st.session_state.get("accepted_sections", set())
if _accepted:
    st.divider()
    st.success(
        f"已接受 **{len(_accepted)}** 个章节的润色。"
        f"前往「📦 导出」页面可将修改应用到 .tex 文件（原文件不会被覆盖）。"
    )
    st.page_link("pages/5_export.py", label="前往导出 →", icon="📦")

# --- Navigation ---
st.divider()
col_l, col_r = st.columns(2)
with col_l:
    st.page_link("pages/2_analysis.py", label="← 文档分析", icon="📊")
with col_r:
    st.page_link("pages/4_figures.py", label="图表重绘 →", icon="🎨")
