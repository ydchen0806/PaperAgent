"""Page 6: Citation Management — insert references from BibTeX or Scholar search."""

import time
import streamlit as st
from pathlib import Path

st.set_page_config(page_title="Citations - PaperAgent", page_icon="📚", layout="wide")

st.markdown("""
<style>
.cite-card {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 1rem 1.2rem;
    margin: 0.5rem 0;
    transition: all 0.2s;
}
.cite-card:hover { border-color: #667eea; box-shadow: 0 2px 8px rgba(102,126,234,0.15); }
.cite-key { font-family: monospace; color: #667eea; font-weight: 600; }
.cite-title { font-weight: 500; color: #1e293b; }
.cite-meta { font-size: 0.85rem; color: #64748b; }
.insert-badge {
    display: inline-block;
    background: #dcfce7;
    color: #166534;
    padding: 2px 10px;
    border-radius: 12px;
    font-size: 0.8rem;
    font-weight: 600;
}
.diff-add {
    background: #dcfce7;
    color: #166534;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: monospace;
    font-size: 0.85rem;
}
.diff-del {
    background: #fee2e2;
    color: #991b1b;
    text-decoration: line-through;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: monospace;
    font-size: 0.85rem;
}
.result-card {
    background: linear-gradient(135deg, #f0fdf4, #f8fafc);
    border: 1px solid #bbf7d0;
    border-radius: 12px;
    padding: 1.2rem;
    margin: 0.8rem 0;
}
.result-header {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 8px;
}
.section-tag {
    display: inline-block;
    background: #e0e7ff;
    color: #3730a3;
    padding: 2px 10px;
    border-radius: 12px;
    font-size: 0.8rem;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)

st.title("📚 引用管理")

st.info(
    "**功能说明：** 智能管理和插入论文引用。\n"
    "- **输入 BibTeX**：直接粘贴 BibTeX 条目，系统自动解析\n"
    "- **搜索文献**：通过 Semantic Scholar 按作者或关键词搜索论文，勾选添加\n"
    "- **记忆库**：保存常用文献，下次打开自动加载，支持「强制插入」标记\n"
    "- **智能插入**：AI 分析论文内容，自动在合适位置插入引用（如 Introduction、Related Work）\n"
    "  - 标记为「强制插入」的文献不管 AI 判断如何都会被插入\n"
    "  - 可设置最大插入数量、指定目标章节\n\n"
    "**智能插入需要 API Key。** 搜索文献不需要 API Key。",
    icon="💡",
)

if not st.session_state.get("doc_structure"):
    st.warning("请先导入论文项目。")
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
    st.stop()

doc = st.session_state.doc_structure
project_dir = Path(st.session_state.project_dir)

from core.page_utils import inline_model_selector
model, provider = inline_model_selector("citations")

_has_api_key = bool(st.session_state.get("api_keys"))

# Initialize citation session state
if "pending_bib_entries" not in st.session_state:
    st.session_state.pending_bib_entries = []
if "insertion_results" not in st.session_state:
    st.session_state.insertion_results = []
if "forced_cite_keys" not in st.session_state:
    st.session_state.forced_cite_keys = set()

# --- Load memory on first visit ---
from core.persistence import load_cite_memory, save_cite_memory, clear_cite_memory
from agents.citation_agent import BibEntry

if "_cite_memory_loaded" not in st.session_state:
    _saved = load_cite_memory()
    if _saved:
        existing_keys = {e.key for e in st.session_state.pending_bib_entries}
        for item in _saved:
            if item.get("key") and item["key"] not in existing_keys:
                st.session_state.pending_bib_entries.append(BibEntry(
                    key=item["key"],
                    entry_type=item.get("entry_type", "article"),
                    title=item.get("title", ""),
                    authors=item.get("authors", ""),
                    year=item.get("year", ""),
                    venue=item.get("venue", ""),
                    raw=item.get("raw", ""),
                ))
                existing_keys.add(item["key"])
            if item.get("forced"):
                st.session_state.forced_cite_keys.add(item["key"])
    st.session_state._cite_memory_loaded = True


def _sync_memory():
    """Persist current pending entries + forced flags to disk."""
    items = []
    for e in st.session_state.pending_bib_entries:
        items.append({
            "key": e.key,
            "entry_type": e.entry_type,
            "title": e.title,
            "authors": e.authors,
            "year": e.year,
            "venue": e.venue,
            "raw": e.raw,
            "forced": e.key in st.session_state.forced_cite_keys,
        })
    save_cite_memory(items)


# =====================================================================
# Tab layout
# =====================================================================
tab_bib, tab_scholar, tab_memory, tab_insert, tab_normalize = st.tabs([
    "📋 输入 BibTeX",
    "🔍 搜索文献",
    "💾 记忆库",
    "🎯 智能插入",
    "🔧 Bib 标准化",
])

# =====================================================================
# Tab 1: Manual BibTeX input
# =====================================================================
with tab_bib:
    st.markdown("#### 粘贴 BibTeX 条目")
    st.caption("支持一次粘贴多条 BibTeX，系统会自动解析。")

    bib_input = st.text_area(
        "BibTeX",
        height=250,
        key="bib_input_area",
        placeholder=(
            '@inproceedings{key2024example,\n'
            '  title={Your Paper Title Here},\n'
            '  author={Last, First and Last, First},\n'
            '  booktitle={Conference Name},\n'
            '  year={2024}\n'
            '}'
        ),
    )

    if st.button("📥 解析并添加", key="btn_parse_bib", type="primary"):
        if not bib_input.strip():
            st.error("请粘贴 BibTeX 内容。")
        else:
            from agents.citation_agent import parse_bibtex
            entries = parse_bibtex(bib_input)
            if entries:
                existing_keys = {e.key for e in st.session_state.pending_bib_entries}
                new_entries = [e for e in entries if e.key not in existing_keys]
                st.session_state.pending_bib_entries.extend(new_entries)
                _sync_memory()
                st.success(f"解析成功！添加了 {len(new_entries)} 条新引用（共 {len(entries)} 条解析），已自动保存到记忆库。")
                st.rerun()
            else:
                st.error("未能解析出任何 BibTeX 条目，请检查格式。")

# =====================================================================
# Tab 2: Scholar search
# =====================================================================
with tab_scholar:
    st.markdown("#### 搜索学术文献")
    st.caption("通过 Semantic Scholar API 搜索作者或关键词，选择要引用的论文。")

    search_mode = st.radio(
        "搜索方式",
        ["按作者搜索", "按关键词搜索"],
        horizontal=True,
        key="scholar_mode",
    )

    col_q, col_n = st.columns([3, 1])
    with col_q:
        if search_mode == "按作者搜索":
            query = st.text_input(
                "作者姓名",
                placeholder="输入作者英文全名，如 John Smith",
                key="scholar_author",
            )
        else:
            query = st.text_input(
                "搜索关键词",
                placeholder="输入研究主题关键词，如 image segmentation",
                key="scholar_query",
            )
    with col_n:
        max_results = st.number_input("结果数量", min_value=5, max_value=50, value=15, key="scholar_max")

    if st.button("🔍 搜索", key="btn_scholar_search", type="primary"):
        if not query.strip():
            st.error("请输入搜索内容。")
        else:
            from agents.scholar_search import search_author_papers, search_papers_by_query
            import time

            status_box = st.empty()
            progress_bar = st.progress(0)

            def _on_progress(msg: str):
                status_box.info(msg)

            t0 = time.time()
            progress_bar.progress(10)

            try:
                if search_mode == "按作者搜索":
                    results = search_author_papers(query, max_results, progress_callback=_on_progress)
                else:
                    results = search_papers_by_query(query, max_results, progress_callback=_on_progress)
            except Exception as e:
                results = []
                st.error(f"搜索出错: {e}")

            elapsed = time.time() - t0
            progress_bar.progress(100)
            status_box.empty()

            if results:
                st.session_state.scholar_results = results
                st.success(f"找到 {len(results)} 篇论文（耗时 {elapsed:.1f}s）")
            else:
                st.warning(
                    "未找到结果。可能原因：\n"
                    "- Semantic Scholar API 响应超时（国内网络可能较慢）\n"
                    "- 作者名拼写不准确\n"
                    "- 请尝试使用关键词搜索或直接粘贴 BibTeX"
                )

    # Display search results
    if "scholar_results" in st.session_state and st.session_state.scholar_results:
        st.markdown("---")
        _results = st.session_state.scholar_results
        st.markdown(f"**搜索结果** ({len(_results)} 篇)")

        col_add_all, col_add_sel = st.columns(2)
        with col_add_all:
            add_all_clicked = st.button(
                f"📥 一键导入全部 ({len(_results)} 篇)",
                key="btn_add_all_scholar",
                type="primary",
            )
        with col_add_sel:
            st.caption("或在下方勾选后点击「添加选中论文」")

        if add_all_clicked:
            from agents.scholar_search import scholar_result_to_bibtex
            from agents.citation_agent import parse_bibtex

            existing_keys = {e.key for e in st.session_state.pending_bib_entries}
            added = 0
            for r in _results:
                bib_str = scholar_result_to_bibtex(r)
                entries = parse_bibtex(bib_str)
                for e in entries:
                    if e.key not in existing_keys:
                        st.session_state.pending_bib_entries.append(e)
                        existing_keys.add(e.key)
                        added += 1
            _sync_memory()
            st.success(f"已一键导入 {added} 篇论文到待插入列表并保存到记忆库！")
            st.rerun()

        selected_indices = []
        for i, r in enumerate(_results):
            cite_str = f"  (被引 {r.cite_count})" if r.cite_count else ""
            checked = st.checkbox(
                f"{r.title}  —  {r.authors} · {r.year} · {r.venue}{cite_str}",
                key=f"scholar_check_{i}",
            )
            if checked:
                selected_indices.append(i)

        if selected_indices and st.button("📥 添加选中论文", key="btn_add_scholar"):
            from agents.scholar_search import scholar_result_to_bibtex
            from agents.citation_agent import parse_bibtex

            existing_keys = {e.key for e in st.session_state.pending_bib_entries}
            added = 0
            for idx in selected_indices:
                r = _results[idx]
                bib_str = scholar_result_to_bibtex(r)
                entries = parse_bibtex(bib_str)
                for e in entries:
                    if e.key not in existing_keys:
                        st.session_state.pending_bib_entries.append(e)
                        existing_keys.add(e.key)
                        added += 1
            _sync_memory()
            st.success(f"已添加 {added} 篇论文到待插入列表并保存到记忆库。")
            st.rerun()

# =====================================================================
# Tab 3: Memory library
# =====================================================================
with tab_memory:
    st.markdown("#### 💾 引用记忆库")
    st.caption(
        "记忆库中的文献会在下次打开时自动加载。标记为「强制插入」的文献在智能插入时会被 AI 优先插入。"
    )

    _mem_entries = st.session_state.pending_bib_entries
    _forced = st.session_state.forced_cite_keys

    if not _mem_entries:
        st.info("记忆库为空。从「输入 BibTeX」或「搜索文献」添加引用后，它们会自动保存到记忆库。")
    else:
        # --- Bulk actions ---
        _ma1, _ma2, _ma3 = st.columns(3)
        with _ma1:
            if st.button("💾 保存到记忆库", key="btn_save_memory", type="primary"):
                _sync_memory()
                st.toast("已保存到记忆库！", icon="💾")
        with _ma2:
            if st.button("🗑️ 清空记忆库", key="btn_clear_memory"):
                clear_cite_memory()
                st.session_state.pending_bib_entries = []
                st.session_state.forced_cite_keys = set()
                st.toast("记忆库已清空", icon="🗑️")
                st.rerun()
        with _ma3:
            _forced_count = sum(1 for e in _mem_entries if e.key in _forced)
            st.metric("强制插入", f"{_forced_count} / {len(_mem_entries)}")

        st.markdown("---")

        for i, e in enumerate(_mem_entries):
            is_forced = e.key in _forced
            _badge = ' <span style="background:#fef3c7;color:#92400e;padding:2px 8px;border-radius:8px;font-size:0.75rem;font-weight:600">⚡ 强制插入</span>' if is_forced else ""
            st.markdown(
                f'<div class="cite-card" style="{"border-color:#f59e0b;background:#fffbeb;" if is_forced else ""}">'
                f'<span class="cite-key">\\cite{{{e.key}}}</span>{_badge} '
                f'<span class="cite-title">{e.title}</span><br>'
                f'<span class="cite-meta">{e.authors} · {e.year} · {e.venue}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

            _fc1, _fc2, _fc3 = st.columns([1, 1, 1])
            with _fc1:
                if is_forced:
                    if st.button("取消强制", key=f"unforce_{i}"):
                        st.session_state.forced_cite_keys.discard(e.key)
                        _sync_memory()
                        st.rerun()
                else:
                    if st.button("⚡ 设为强制插入", key=f"force_{i}"):
                        st.session_state.forced_cite_keys.add(e.key)
                        _sync_memory()
                        st.rerun()
            with _fc2:
                if st.button("🗑️ 移除", key=f"mem_rm_{i}"):
                    st.session_state.pending_bib_entries.pop(i)
                    st.session_state.forced_cite_keys.discard(e.key)
                    _sync_memory()
                    st.rerun()
            with _fc3:
                pass

# =====================================================================
# Tab 4: Smart insertion
# =====================================================================
with tab_insert:
    st.markdown("#### 待插入引用列表")

    entries = st.session_state.pending_bib_entries
    _forced_keys = st.session_state.forced_cite_keys
    if not entries:
        st.info("暂无待插入引用。请在「输入 BibTeX」或「搜索文献」中添加。")
    else:
        _n_forced = sum(1 for e in entries if e.key in _forced_keys)
        _n_auto = len(entries) - _n_forced
        if _n_forced:
            st.markdown(
                f'<div style="background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:8px 14px;margin-bottom:8px">'
                f'⚡ <strong>{_n_forced}</strong> 篇强制插入 + <strong>{_n_auto}</strong> 篇自动匹配'
                f'</div>',
                unsafe_allow_html=True,
            )

        for i, e in enumerate(entries):
            is_forced = e.key in _forced_keys
            _badge = ' <span style="background:#fef3c7;color:#92400e;padding:2px 8px;border-radius:8px;font-size:0.75rem;font-weight:600">⚡ 强制</span>' if is_forced else ""
            col_info, col_rm = st.columns([9, 1])
            with col_info:
                st.markdown(
                    f'<div class="cite-card" style="{"border-color:#f59e0b;background:#fffbeb;" if is_forced else ""}">'
                    f'<span class="cite-key">\\cite{{{e.key}}}</span>{_badge} '
                    f'<span class="cite-title">{e.title}</span><br>'
                    f'<span class="cite-meta">{e.authors} · {e.year} · {e.venue}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col_rm:
                if st.button("🗑️", key=f"rm_bib_{i}", help="移除"):
                    st.session_state.pending_bib_entries.pop(i)
                    st.session_state.forced_cite_keys.discard(e.key)
                    _sync_memory()
                    st.rerun()

        st.markdown("---")

        # Insertion settings
        st.markdown("#### ⚙️ 插入设置")

        col_s1, col_s2 = st.columns(2)
        with col_s1:
            _n_auto_available = max(len(entries) - _n_forced, 1)
            _slider_max = max(min(_n_auto_available, 20), 2)
            max_cite = st.slider(
                "自动匹配数量上限",
                min_value=1,
                max_value=_slider_max,
                value=min(_n_auto_available, 5),
                key="max_cite_count",
                help="强制插入的文献不占此配额，总插入数 = 强制 + 自动匹配",
            )
            if _n_forced:
                st.caption(f"总插入上限: ⚡ {_n_forced} 篇强制 + 最多 {max_cite} 篇自动 = **{_n_forced + max_cite} 篇**")
        with col_s2:
            section_titles = [s.title for s in doc.sections]
            target_mode = st.radio(
                "插入范围",
                ["自动选择最佳位置", "指定 Section"],
                key="cite_target_mode",
                horizontal=True,
            )

        target_sections = None
        if target_mode == "指定 Section":
            target_sections = st.multiselect(
                "选择目标 Section",
                section_titles,
                default=[t for t in section_titles if any(
                    kw in t.lower() for kw in ("intro", "related", "background", "method")
                )],
                key="cite_target_sections",
            )

        # Detect bibliography mode
        st.markdown("---")
        st.markdown("#### 📖 引用方式检测")

        main_tex_path = st.session_state.main_tex_path
        _tex_content = main_tex_path.read_text(encoding="utf-8", errors="ignore")
        from agents.citation_agent import detect_bib_mode, BibMode
        _bib_mode, _bib_detail = detect_bib_mode(_tex_content, project_dir)

        if _bib_mode == BibMode.EXTERNAL_BIB:
            st.success(f"📄 检测到外部 `.bib` 文件引用方式（`\\bibliography{{{_bib_detail or '...'}}}`）。新引用将追加到 `.bib` 文件。")
        elif _bib_mode == BibMode.INLINE_THEBIB:
            st.info("📝 检测到内嵌 `thebibliography` 引用方式。新引用将以 `\\bibitem` 形式插入到 `\\begin{thebibliography}` 块中。")
        else:
            st.warning("⚠️ 未检测到引用方式。将尝试创建新的 `.bib` 文件。")

        st.markdown("---")

        # --- Build sections_text for planning context ---
        from agents.polish_agent import _section_key
        _polished_map = st.session_state.get("polished_sections", {})
        _accepted_set = st.session_state.get("accepted_sections", set())

        def _get_best_content(idx: int, section) -> str:
            sk = _section_key(idx, section.title)
            if sk in _accepted_set and sk in _polished_map:
                return _polished_map[sk]
            if sk in _polished_map:
                return _polished_map[sk]
            return section.content

        sections_text = {s.title: _get_best_content(i, s) for i, s in enumerate(doc.sections)}

        _using_polished = any(
            _section_key(i, s.title) in _polished_map
            for i, s in enumerate(doc.sections)
        )
        if _using_polished:
            st.success("📝 引用将插入到**润色后/已接受**的文本中（而非原始文本）。")
        else:
            st.caption("ℹ️ 尚未润色，引用将插入到原始文本中。如需插入到润色后的文本，请先完成润色。")

        st.markdown("---")

        # Execute insertion
        if not _has_api_key:
            st.warning("⚠️ 智能插入需要 API Key，请先在左侧边栏配置。")

        col_btn1, col_btn2 = st.columns(2)
        with col_btn1:
            do_plan = st.button("🔍 预览插入计划", key="btn_plan_cite", type="secondary", disabled=not _has_api_key)
        with col_btn2:
            do_insert = st.button("🚀 一键插入引用", key="btn_insert_cite", type="primary", disabled=not _has_api_key)

        # --- Preview plan ---
        if do_plan:
            from agents.citation_agent import plan_insertions
            _pp = st.progress(0, text="正在分析论文内容...")
            t0 = time.time()
            _pp.progress(15, text="AI 正在规划最佳插入位置...")
            plan = plan_insertions(
                sections_text, entries, max_cite, target_sections, model, provider,
                forced_keys=_forced_keys,
            )
            elapsed = time.time() - t0
            _pp.progress(100, text=f"规划完成！找到 {len(plan)} 个插入点，耗时 {elapsed:.1f}s")
            st.session_state.cite_plan = plan

        if "cite_plan" in st.session_state and st.session_state.cite_plan:
            st.markdown("#### 📋 插入计划预览")
            for i, item in enumerate(st.session_state.cite_plan):
                st.markdown(
                    f'<div class="cite-card">'
                    f'<span class="insert-badge">#{i+1}</span> '
                    f'<span class="cite-key">\\cite{{{item.get("cite_key", "")}}}</span> '
                    f'→ <strong>{item.get("target_section", "")}</strong><br>'
                    f'<span class="cite-meta">💡 {item.get("rationale", "")}</span><br>'
                    f'<span class="cite-meta">📝 {item.get("new_text", "")[:150]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        # --- Execute insertion (background) ---
        from core.background import submit_task, get_task, clear_task, TaskStatus, update_task_progress

        _CITE_TASK = "cite_insert"

        if do_insert:
            full_content = _tex_content
            if _using_polished:
                from core.latex_parser import replace_section_content
                sorted_secs = sorted(
                    [(i, s) for i, s in enumerate(doc.sections)
                     if _section_key(i, s.title) in _polished_map],
                    key=lambda t: t[1].line_start,
                    reverse=True,
                )
                for idx, sec in sorted_secs:
                    sk = _section_key(idx, sec.title)
                    if sk in _accepted_set or sk in _polished_map:
                        full_content = replace_section_content(full_content, sec, _polished_map[sk])
            _forced_snapshot = set(_forced_keys)

            def _bg_cite(full_content, sections_text, entries, max_cite, target_sections,
                         model, provider, main_tex_path, project_dir, bib_mode, bib_detail,
                         forced_keys_arg):
                from agents.citation_agent import (
                    batch_insert_citations, append_bib_entries_to_file,
                    append_bib_entries_to_thebibliography, BibMode,
                )
                from agents.bib_agent import find_bib_files
                from pathlib import Path

                def _prog(cur, tot, msg):
                    update_task_progress(_CITE_TASK, 0.3 + 0.6 * cur / max(tot, 1), msg)

                update_task_progress(_CITE_TASK, 0.1, "正在规划插入位置...")
                modified, results = batch_insert_citations(
                    full_content, sections_text, entries,
                    max_cite, target_sections, model, provider,
                    progress_callback=_prog,
                    forced_keys=forced_keys_arg,
                )

                update_task_progress(_CITE_TASK, 0.92, "正在保存文件与引用条目...")
                out_path = main_tex_path

                inserted_keys = {r.cite_key for r in results if r.success}
                actually_inserted = [e for e in entries if e.key in inserted_keys]

                bib_added = []
                bib_target = ""

                if actually_inserted:
                    if bib_mode == BibMode.INLINE_THEBIB:
                        modified, bib_added = append_bib_entries_to_thebibliography(modified, actually_inserted)
                        bib_target = "thebibliography (内嵌)"
                    elif bib_mode == BibMode.EXTERNAL_BIB:
                        bib_files = find_bib_files(project_dir)
                        if bib_files:
                            bib_added = append_bib_entries_to_file(str(bib_files[0]), actually_inserted)
                            bib_target = bib_files[0].name
                        elif bib_detail:
                            bib_path = main_tex_path.parent / bib_detail
                            bib_path.touch()
                            bib_added = append_bib_entries_to_file(str(bib_path), actually_inserted)
                            bib_target = bib_detail
                    else:
                        bib_path = main_tex_path.parent / "references.bib"
                        bib_path.touch()
                        bib_added = append_bib_entries_to_file(str(bib_path), actually_inserted)
                        bib_target = "references.bib (新建)"

                out_path.write_text(modified, encoding="utf-8")

                backup_path = main_tex_path.parent / f"{main_tex_path.stem}_cited{main_tex_path.suffix}"
                if backup_path != main_tex_path:
                    backup_path.write_text(modified, encoding="utf-8")

                return {
                    "results": results,
                    "out_path": str(out_path),
                    "bib_added": bib_added,
                    "bib_mode": bib_mode,
                    "bib_target": bib_target,
                }

            submit_task(
                _CITE_TASK, _bg_cite,
                args=(full_content, sections_text, entries, max_cite, target_sections,
                      model, provider, main_tex_path, project_dir, _bib_mode, _bib_detail,
                      _forced_snapshot),
            )
            st.rerun()

        _cite_bg = get_task(_CITE_TASK)
        if _cite_bg:
            if _cite_bg.status == TaskStatus.RUNNING:
                st.progress(_cite_bg.progress, text=f"{_cite_bg.message} — 已用 {_cite_bg.elapsed:.0f}s")
                _cc1, _cc2 = st.columns([3, 1])
                with _cc1:
                    st.caption("💡 可以切换到其他页面，引用插入会在后台继续运行。")
                with _cc2:
                    if st.button("⏹️ 取消", key="btn_cancel_cite"):
                        clear_task(_CITE_TASK)
                        st.rerun()
                time.sleep(2)
                st.rerun()
            elif _cite_bg.status == TaskStatus.COMPLETED:
                data = _cite_bg.result
                st.session_state.insertion_results = data["results"]
                st.success(f"✅ 成功插入 {len(data['results'])} 条引用！文件: `{Path(data['out_path']).name}`（耗时 {_cite_bg.elapsed:.1f}s）")
                if data.get("bib_added"):
                    bib_target = data.get("bib_target", ".bib 文件")
                    st.info(f"已将 {len(data['bib_added'])} 条新引用追加到 **{bib_target}**")
                clear_task(_CITE_TASK)
            elif _cite_bg.status == TaskStatus.FAILED:
                st.error(f"插入失败: {_cite_bg.error}")
                if st.button("清除错误", key="btn_clear_cite_err"):
                    clear_task(_CITE_TASK)
                    st.rerun()

        # Show results with diff
        if st.session_state.insertion_results:
            st.markdown("---")
            _res = st.session_state.insertion_results
            st.markdown(f"#### ✅ 插入结果（共 {len(_res)} 条）")

            # Summary metrics
            _sections_hit = set(r.section_title for r in _res)
            _keys_inserted = [r.cite_key for r in _res]
            mc1, mc2, mc3 = st.columns(3)
            mc1.metric("插入引用数", len(_res))
            mc2.metric("涉及章节", len(_sections_hit))
            mc3.metric("引用 Key", ", ".join(_keys_inserted[:3]) + ("..." if len(_keys_inserted) > 3 else ""))

            import difflib
            import re as _re_mod

            def _highlight_cites(html_text: str) -> str:
                """Wrap \\cite{...} in yellow highlight."""
                return _re_mod.sub(
                    r"(\\cite\{[^}]*\})",
                    r'<span style="background:#fef08a;color:#854d0e;padding:1px 4px;border-radius:3px;font-weight:600">\1</span>',
                    html_text,
                )

            _actually_changed = 0
            _no_change = 0

            for idx, r in enumerate(_res):
                orig_lines = r.original_snippet.splitlines()
                mod_lines = r.modified_snippet.splitlines()
                has_diff = orig_lines != mod_lines

                if has_diff:
                    _actually_changed += 1
                    _icon = "✅"
                    _status = "已插入"
                else:
                    _no_change += 1
                    _icon = "⚠️"
                    _status = "未变更 — 引用可能已存在于该章节"

                with st.expander(
                    f"#{idx+1} {_icon} \\cite{{{r.cite_key}}} → {r.section_title}"
                    f"{'  ⚠️ 未变更' if not has_diff else ''}",
                    expanded=has_diff and (idx < 3),
                ):
                    if has_diff:
                        st.markdown(
                            f'<div class="result-header">'
                            f'<span class="insert-badge">✅ 已插入</span>'
                            f'<span class="section-tag">{r.section_title}</span>'
                            f'<span class="cite-key">\\cite{{{r.cite_key}}}</span>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(
                            f'<div style="background:#fffbeb;border:1px solid #fde68a;border-radius:10px;'
                            f'padding:10px 14px;margin:4px 0">'
                            f'⚠️ <strong>\\cite{{{r.cite_key}}}</strong> → '
                            f'<span class="section-tag">{r.section_title}</span><br>'
                            f'<span style="font-size:0.85rem;color:#92400e">'
                            f'该章节内容未发生变化。可能原因：引用已存在、AI 判断该位置不适合插入、'
                            f'或 AI 返回了相同的内容。</span>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        continue

                    diff_lines = list(difflib.unified_diff(
                        orig_lines, mod_lines,
                        fromfile="原文", tofile="插入后",
                        lineterm="", n=3,
                    ))

                    if diff_lines:
                        diff_html_parts = []
                        for line in diff_lines:
                            if line.startswith("+++") or line.startswith("---"):
                                continue
                            elif line.startswith("@@"):
                                diff_html_parts.append(
                                    f'<div style="color:#6b7280;font-size:0.8rem;margin-top:6px">{line}</div>'
                                )
                            elif line.startswith("+"):
                                escaped = line[1:].replace("<", "&lt;").replace(">", "&gt;")
                                escaped = _highlight_cites(escaped)
                                diff_html_parts.append(f'<div class="diff-add">+ {escaped}</div>')
                            elif line.startswith("-"):
                                escaped = line[1:].replace("<", "&lt;").replace(">", "&gt;")
                                diff_html_parts.append(f'<div class="diff-del">- {escaped}</div>')
                            else:
                                escaped = line.replace("<", "&lt;").replace(">", "&gt;")
                                diff_html_parts.append(
                                    f'<div style="font-family:monospace;font-size:0.85rem;color:#475569">&nbsp; {escaped}</div>'
                                )

                        st.markdown(
                            '<div style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:8px;padding:12px;'
                            'max-height:400px;overflow-y:auto;margin-top:8px">'
                            + "\n".join(diff_html_parts)
                            + '</div>',
                            unsafe_allow_html=True,
                        )

            if _no_change:
                st.caption(
                    f"ℹ️ {_actually_changed} 条引用成功插入，{_no_change} 条未产生变更"
                    f"（引用可能已存在于对应章节中）。"
                )

# =====================================================================
# Tab 5: Bib Normalizer
# =====================================================================
with tab_normalize:
    st.markdown("#### 🔧 BibTeX 标准化")
    st.caption(
        "自动处理：共一作者标记 (\\*) → note、oral/spotlight 标签 → note、"
        "会议简写 → 全名、@article/@inproceedings 类型修正、arXiv 预印本格式化、Technical Report 修正。"
    )

    _norm_sources = ["📋 当前待插入文献 / 记忆库", "📄 项目 .bib 文件", "📝 手动粘贴"]
    norm_source = st.radio("选择来源", _norm_sources, key="norm_source", horizontal=True)

    bib_text_to_norm = ""
    _norm_is_pending = False

    if norm_source == _norm_sources[0]:
        _pending = st.session_state.get("pending_bib_entries", [])
        if not _pending:
            st.info("当前没有待插入文献。请先在「输入 BibTeX」或「搜索文献」中添加。")
        else:
            st.success(f"当前有 **{len(_pending)}** 条待插入文献")
            with st.expander("预览当前文献", expanded=False):
                for e in _pending:
                    st.caption(f"**{e.key}** — {e.title[:60]}... ({e.venue}, {e.year})")
            bib_text_to_norm = "\n\n".join(e.raw for e in _pending if e.raw)
            _norm_is_pending = True

    elif norm_source == _norm_sources[1]:
        from agents.bib_agent import find_bib_files
        bib_files = find_bib_files(project_dir)
        if not bib_files:
            st.warning("项目中未找到 .bib 文件。")
        else:
            bib_names = [str(f.relative_to(project_dir)) for f in bib_files]
            selected_bib = st.selectbox("选择 .bib 文件", bib_names, key="norm_bib_select")
            bib_path = project_dir / selected_bib
            bib_text_to_norm = bib_path.read_text(encoding="utf-8", errors="ignore")
            entry_count = bib_text_to_norm.count("@")
            st.caption(f"文件包含约 {entry_count} 个条目")
    else:
        bib_text_to_norm = st.text_area(
            "粘贴 BibTeX 内容", height=250, key="norm_bib_paste",
            placeholder="@article{key,\n  title={...},\n  author={...},\n  ...\n}",
        )

    st.markdown("##### ⚙️ 标准化选项")
    st.caption("选择需要执行的标准化操作，不勾选则保留原样。")
    nc1, nc2, nc3 = st.columns(3)
    with nc1:
        opt_author = st.checkbox("清理共一/通讯标记 (\\*)", value=True, key="norm_author",
                                 help="移除 *, dagger 等标记，添加 Equal contribution 到 note")
        opt_tags = st.checkbox("提取 oral/spotlight 标签", value=True, key="norm_tags",
                               help="将 (oral), (spotlight) 等从 venue 移到 note")
    with nc2:
        opt_venues = st.checkbox("展开会议/期刊简写", value=True, key="norm_expand",
                                 help="NeurIPS → 全名, CVPR → 全名 等")
        opt_types = st.checkbox("修正 entry 类型", value=True, key="norm_types",
                                help="@article + booktitle → @inproceedings 等")
    with nc3:
        opt_arxiv = st.checkbox("标准化 arXiv 格式", value=True, key="norm_arxiv",
                                help="arXiv preprint arXiv:xxxx → eprint 字段")
        opt_tech = st.checkbox("修正 Technical Report", value=True, key="norm_tech",
                               help="journal={Technical Report} → @techreport")

    if bib_text_to_norm and st.button("🔧 开始标准化", type="primary", key="btn_normalize"):
        from core.bib_normalizer import normalize_bib, NormOptions

        opts = NormOptions(
            clean_author_markers=opt_author,
            extract_venue_tags=opt_tags,
            expand_venues=opt_venues,
            fix_entry_types=opt_types,
            standardize_arxiv=opt_arxiv,
            fix_tech_report=opt_tech,
        )
        result = normalize_bib(bib_text_to_norm, expand_venues=opt_venues, options=opts)
        st.session_state._norm_result = result
        st.session_state._norm_is_pending = _norm_is_pending

    if st.session_state.get("_norm_result"):
        result = st.session_state._norm_result

        nm1, nm2, nm3 = st.columns(3)
        nm1.metric("修改条目", result.changed_count)
        nm2.metric("修改项", len(result.changes))
        nm3.metric("警告", len(result.warnings))

        if result.changes:
            st.markdown("##### 📋 修改详情")
            for c in result.changes:
                icon = "✏️"
                if c.field_name == "entry_type":
                    icon = "🔄"
                elif c.field_name == "author":
                    icon = "👤"
                elif c.field_name in ("journal", "booktitle"):
                    icon = "📰"
                st.markdown(
                    f"- {icon} **[{c.key}]** `{c.field_name}`: {c.reason}\n"
                    f"  - ~~{c.old_value[:80]}~~ → **{c.new_value[:80]}**"
                )

        if result.warnings:
            st.markdown("##### ⚠️ 警告")
            for w in result.warnings:
                st.markdown(f"- ⚠️ {w}")

        st.markdown("##### 📄 标准化结果")
        st.code(result.normalized_bib, language="bibtex")

        dl_c1, dl_c2, dl_c3 = st.columns(3)
        with dl_c1:
            st.download_button(
                "⬇️ 下载标准化 .bib",
                data=result.normalized_bib,
                file_name="references_normalized.bib",
                mime="text/plain",
                key="dl_norm_bib",
            )
        with dl_c2:
            if st.session_state.get("_norm_is_pending") and result.changes:
                if st.button("✅ 应用到待插入文献", key="btn_norm_apply_pending"):
                    from agents.citation_agent import parse_bibtex
                    new_entries = parse_bibtex(result.normalized_bib)
                    if new_entries:
                        st.session_state.pending_bib_entries = new_entries
                        _sync_memory()
                        st.success(f"已更新 {len(new_entries)} 条待插入文献")
                        st.rerun()
        with dl_c3:
            if norm_source == _norm_sources[1] and st.button(
                "💾 覆盖原 .bib 文件", key="btn_norm_overwrite"
            ):
                bib_path = project_dir / selected_bib
                bib_path.write_text(result.normalized_bib, encoding="utf-8")
                st.success(f"已覆盖 `{selected_bib}`")


# --- Navigation ---
st.divider()
col_l, col_r = st.columns(2)
with col_l:
    st.page_link("pages/4_figures.py", label="← 图表", icon="📊")
with col_r:
    st.page_link("pages/5_export.py", label="导出 →", icon="📦")
