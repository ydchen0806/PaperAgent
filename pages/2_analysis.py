"""Page 2: 文档分析 — 展示 LaTeX 项目的结构概览。"""

import streamlit as st
from pathlib import Path

st.set_page_config(page_title="文档分析 - PaperAgent", page_icon="📊", layout="wide")
st.title("📊 文档分析")

st.info(
    "**功能说明：** 自动解析 LaTeX 文档结构，展示以下信息：\n"
    "- **章节结构**：section / subsection / subsubsection 层级树\n"
    "- **图表清单**：所有 figure 环境及其 caption、图片预览（支持 PDF 格式）\n"
    "- **表格清单**：所有 table 环境及其 LaTeX 源码\n"
    "- **引用统计**：实际使用的 citation key 数量、缺失/未使用的引用检查\n\n"
    "注意：统计数据只计算正文中实际生效的内容，被 `%` 注释掉的不计入。",
    icon="💡",
)

if not st.session_state.get("doc_structure"):
    st.warning("请先导入论文项目。")
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
    st.stop()

doc = st.session_state.doc_structure
project_dir = st.session_state.project_dir

# --- Overview metrics ---
col1, col2, col3, col4 = st.columns(4)
_content_sections = [s for s in doc.sections if not s.is_empty]
col1.metric("📄 章节数", f"{len(_content_sections)} / {len(doc.sections)}")
col2.metric("🖼️ 图表数", len(doc.figures))
col3.metric("📋 表格数", len(doc.tables))
unique_cite_keys = {c.key for c in doc.citations}
col4.metric("📚 引用数", f"{len(unique_cite_keys)} 种 / {len(doc.citations)} 次")

st.divider()

# --- Title & Abstract ---
if doc.title:
    st.subheader("论文标题")
    st.markdown(f"**{doc.title}**")

if doc.abstract:
    st.subheader("摘要")
    with st.expander("展开查看摘要", expanded=False):
        st.text(doc.abstract)

st.divider()

# --- Document Structure Tree ---
st.subheader("📑 文档结构")
for i, section in enumerate(doc.sections):
    indent = {"section": "", "subsection": "　　", "subsubsection": "　　　　"}.get(section.level, "")
    icon = {"section": "📌", "subsection": "📎", "subsubsection": "·"}.get(section.level, "·")
    if section.is_empty:
        st.markdown(f"{indent}{icon} **{section.title}** *(标题容器)*")
    else:
        word_count = len(section.content.split())
        st.markdown(f"{indent}{icon} **{section.title}** ({word_count} 词)")

st.divider()

# --- Figures ---
if doc.figures:
    st.subheader("🖼️ 图表")
    for i, fig in enumerate(doc.figures):
        with st.expander(f"Figure {i+1}: {fig.caption[:80] or fig.label or '未命名'}"):
            st.markdown(f"**标题：** {fig.caption}")
            st.markdown(f"**标签：** `{fig.label}`")
            st.markdown(f"**图片文件：** {', '.join(fig.image_paths)}")

            for img_path in fig.image_paths:
                full_path = project_dir / img_path
                if not full_path.exists():
                    for ext in [".png", ".jpg", ".jpeg", ".pdf"]:
                        candidate = project_dir / (img_path + ext)
                        if candidate.exists():
                            full_path = candidate
                            break
                if full_path.exists():
                    suffix = full_path.suffix.lower()
                    if suffix in (".png", ".jpg", ".jpeg"):
                        st.image(str(full_path), width=400)
                    elif suffix == ".pdf":
                        from core.pdf_preview import pdf_to_png
                        png_path = pdf_to_png(full_path)
                        if png_path:
                            st.image(str(png_path), width=400)
                        else:
                            st.caption(f"PDF 预览不可用: `{img_path}`（需要 pymupdf）")

            with st.expander("查看 LaTeX 源码"):
                st.code(fig.raw_latex, language="latex")

st.divider()

# --- Tables ---
if doc.tables:
    st.subheader("📋 表格")
    for i, tbl in enumerate(doc.tables):
        with st.expander(f"Table {i+1}: {tbl.caption[:80] or tbl.label or '未命名'}"):
            st.markdown(f"**标题：** {tbl.caption}")
            st.markdown(f"**标签：** `{tbl.label}`")
            with st.expander("查看 LaTeX 源码"):
                st.code(tbl.raw_latex, language="latex")

st.divider()

# --- Citations ---
if doc.citations:
    st.subheader("📚 引用")
    unique_keys = sorted({c.key for c in doc.citations})
    st.markdown(f"**{len(unique_keys)} 个不同引用 key**，共出现 {len(doc.citations)} 次。")

    from agents.bib_agent import find_bib_files
    bib_files = find_bib_files(project_dir)
    if bib_files:
        st.markdown(f"**参考文献文件：** {', '.join(f.name for f in bib_files)}")

        from agents.bib_agent import read_bib_content, find_unused_citations, find_missing_citations
        bib_content = read_bib_content(project_dir)
        used_keys = {c.key for c in doc.citations}

        missing = find_missing_citations(bib_content, used_keys)
        unused = find_unused_citations(bib_content, used_keys)

        if missing:
            st.warning(f"⚠️ {len(missing)} 个引用 key 在正文中使用但 .bib 中缺失: {', '.join(missing[:10])}")
        if unused:
            st.caption(f"ℹ️ {len(unused)} 个 .bib 条目未被引用: {', '.join(unused[:10])}")
        if not missing and not unused:
            st.success("引用检查通过：所有引用均匹配！")
    else:
        st.caption("项目中未找到 .bib 文件。")

    with st.expander("查看所有引用 key"):
        st.text(", ".join(unique_keys))

st.divider()

# --- Re-parse button ---
if st.button("🔄 重新解析文档"):
    from core.latex_parser import parse_tex_file
    _rp = st.progress(0, text="正在重新解析文档...")
    _rp.progress(30, text="解析 LaTeX 结构...")
    st.session_state.doc_structure = parse_tex_file(st.session_state.main_tex_path)
    _rp.progress(100, text="解析完成！")
    st.rerun()

# --- Pre-submission Checklist ---
st.divider()
st.subheader("📋 投稿前检查清单")
st.caption("自动检测论文结构、图表引用、参考文献、写作质量等常见问题")

if st.button("🔍 运行检查", key="btn_checklist"):
    from agents.checklist_agent import run_checklist
    results = run_checklist(doc)
    st.session_state._checklist_results = results

_checklist = st.session_state.get("_checklist_results", [])
if _checklist:
    _pass = sum(1 for r in _checklist if r.passed)
    _fail = sum(1 for r in _checklist if not r.passed)
    _total = len(_checklist)

    qc1, qc2, qc3 = st.columns(3)
    qc1.metric("✅ 通过", _pass)
    qc2.metric("⚠️ 需注意", _fail)
    qc3.metric("总检查项", _total)

    _severity_icon = {"pass": "✅", "error": "❌", "warning": "⚠️", "info": "ℹ️"}
    categories = sorted(set(r.category for r in _checklist))
    for cat in categories:
        cat_results = [r for r in _checklist if r.category == cat]
        cat_pass = all(r.passed for r in cat_results)
        with st.expander(f"{'✅' if cat_pass else '⚠️'} {cat} ({sum(r.passed for r in cat_results)}/{len(cat_results)})"):
            for r in cat_results:
                icon = _severity_icon.get(r.severity, "ℹ️")
                if r.passed:
                    st.markdown(f"{icon} **{r.name}** — {r.message}")
                else:
                    st.warning(f"{icon} **{r.name}** — {r.message}")

    # --- AI keyword extraction when no keywords found ---
    from agents.checklist_agent import extract_keywords_from_tex
    _content = (doc.resolved_content or doc.raw_content)
    _existing_kw = extract_keywords_from_tex(_content)

    if not _existing_kw:
        st.divider()
        st.markdown("#### 🔑 AI 关键词提取")
        st.caption("文档中未检测到关键词，可使用 AI 从标题和摘要中自动提取。")

        _kw_col1, _kw_col2 = st.columns([3, 1])
        with _kw_col1:
            _kw_count = st.slider("提取关键词数量", min_value=3, max_value=8, value=5, key="kw_count")
        with _kw_col2:
            _kw_lang = st.selectbox("语言", ["English", "中文"], key="kw_lang")

        if st.button("🤖 AI 提取关键词", key="btn_ai_keywords", type="primary"):
            _model = st.session_state.get("selected_model", "deepseek/deepseek-chat")
            _provider = st.session_state.get("selected_provider", "自定义中转站")
            _title = doc.title or ""
            _abstract = doc.abstract or ""
            _sec_titles = ", ".join(s.title for s in doc.sections[:10])

            from core.llm_router import call_llm
            _prompt = (
                f"Extract exactly {_kw_count} academic keywords from this paper.\n\n"
                f"Title: {_title}\n\n"
                f"Abstract: {_abstract[:1500]}\n\n"
                f"Section titles: {_sec_titles}\n\n"
                f"Language: {_kw_lang}\n\n"
                f"Rules:\n"
                f"- Return ONLY the keywords, one per line\n"
                f"- Keywords should be specific technical terms, not generic words\n"
                f"- Use lowercase unless it's a proper noun or acronym\n"
                f"- No numbering, no bullet points, no explanations"
            )
            with st.spinner("AI 正在分析论文内容..."):
                _result = call_llm(
                    prompt=_prompt,
                    system_prompt="You are an expert academic researcher. Extract precise, specific keywords from papers.",
                    model=_model, provider=_provider, temperature=0.3, max_tokens=300,
                )
            _ai_kws = [k.strip().strip("-•*").strip() for k in _result.strip().split("\n") if k.strip()]
            _ai_kws = [k for k in _ai_kws if k and len(k) < 60]
            st.session_state._ai_keywords = _ai_kws

        if st.session_state.get("_ai_keywords"):
            _ai_kws = st.session_state._ai_keywords
            st.success(f"提取到 {len(_ai_kws)} 个关键词：")
            _edited_kws = []
            for i, kw in enumerate(_ai_kws):
                _edited_kws.append(st.text_input(f"关键词 {i+1}", value=kw, key=f"kw_edit_{i}"))
            _edited_kws = [k.strip() for k in _edited_kws if k.strip()]

            if _edited_kws:
                st.markdown(f"**预览**: `{', '.join(_edited_kws)}`")

                _fmt = st.radio(
                    "插入格式",
                    ["\\keywords{...} (通用)", "\\begin{IEEEkeywords}...\\end{IEEEkeywords} (IEEE)",
                     "\\textbf{Keywords:} ... (手动)"],
                    key="kw_format", horizontal=True,
                )

                if st.button("📝 插入到文档", key="btn_insert_kw", type="primary"):
                    _main_tex = st.session_state.main_tex_path
                    _tex = _main_tex.read_text(encoding="utf-8", errors="ignore")
                    _kw_str = ", ".join(_edited_kws)

                    if "IEEEkeywords" in _fmt:
                        _kw_block = f"\n\\begin{{IEEEkeywords}}\n{_kw_str}\n\\end{{IEEEkeywords}}\n"
                    elif "textbf" in _fmt:
                        _kw_block = f"\n\\textbf{{Keywords:}} {_kw_str}\n"
                    else:
                        _kw_block = f"\n\\keywords{{{_kw_str}}}\n"

                    _insert_pos = -1
                    for _marker in [r"\end{abstract}", r"\maketitle"]:
                        _p = _tex.find(_marker)
                        if _p != -1:
                            _insert_pos = _p + len(_marker)
                            break

                    if _insert_pos != -1:
                        _tex = _tex[:_insert_pos] + _kw_block + _tex[_insert_pos:]
                        _main_tex.write_text(_tex, encoding="utf-8")
                        st.success(f"已插入 {len(_edited_kws)} 个关键词到 `{_main_tex.name}`")
                        st.code(_kw_block.strip(), language="latex")
                        st.session_state._ai_keywords = None
                        st.balloons()
                    else:
                        st.error("未找到 \\end{abstract} 或 \\maketitle，无法确定插入位置。请手动复制以下内容：")
                        st.code(_kw_block.strip(), language="latex")
    else:
        st.divider()
        st.markdown(f"#### 🔑 已有关键词")
        st.success(f"检测到 {len(_existing_kw)} 个关键词: **{', '.join(_existing_kw)}**")

# --- Citation Quality Check ---
st.divider()
st.subheader("🔬 引用质量检查")
st.caption("检测过旧文献、争议期刊、重复条目、缺失venue等问题")

if not st.session_state.get("api_keys"):
    st.caption("需要先在侧边栏配置 API Key 后才能使用期刊推荐功能。引用质量检查可直接使用。")

if st.button("🔬 检查引用质量", key="btn_cite_quality"):
    from agents.cite_quality_agent import check_citation_quality
    from agents.bib_agent import read_bib_content
    bib_content = read_bib_content(project_dir) if project_dir else ""
    cite_issues = check_citation_quality(doc, bib_content=bib_content)
    st.session_state._cite_quality_results = cite_issues

_cite_issues = st.session_state.get("_cite_quality_results", [])
if _cite_issues:
    _cq_warn = sum(1 for i in _cite_issues if i.severity in ("warning", "error"))
    _cq_info = sum(1 for i in _cite_issues if i.severity == "info")
    cq1, cq2 = st.columns(2)
    cq1.metric("⚠️ 需注意", _cq_warn)
    cq2.metric("ℹ️ 提示", _cq_info)

    for issue in _cite_issues:
        _icon = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}.get(issue.severity, "ℹ️")
        msg = f"{_icon} **{issue.key}** — {issue.message}"
        if issue.suggestion:
            msg += f"\n\n💡 {issue.suggestion}"
        if issue.severity in ("error", "warning"):
            st.warning(msg)
        else:
            st.caption(msg)
elif st.session_state.get("_cite_quality_results") is not None:
    st.success("未发现引用质量问题！")

# --- Journal Recommendation ---
st.divider()
st.subheader("🎯 期刊推荐")
st.caption("基于论文内容，AI 推荐适合投稿的目标期刊/会议")

if not st.session_state.get("api_keys"):
    st.warning("⚠️ 需要先在侧边栏配置 API Key 才能使用此功能。")
elif st.button("🎯 获取期刊推荐", key="btn_journal_rec"):
    from agents.journal_agent import recommend_journals
    model = st.session_state.get("selected_model", "deepseek/deepseek-chat")
    provider = st.session_state.get("selected_provider", "自定义中转站")
    with st.spinner("AI 正在分析论文内容并推荐期刊..."):
        try:
            suggestions = recommend_journals(doc, model=model, provider=provider)
            st.session_state._journal_suggestions = suggestions
        except Exception as e:
            st.error(f"推荐失败: {e}")

_suggestions = st.session_state.get("_journal_suggestions", [])
if _suggestions:
    for i, s in enumerate(_suggestions):
        score_color = "#166534" if s.fit_score >= 7 else "#92400e" if s.fit_score >= 5 else "#991b1b"
        st.markdown(
            f'<div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;'
            f'padding:10px 14px;margin:6px 0">'
            f'<strong>{i+1}. {s.name}</strong> &nbsp;'
            f'<span style="background:#dbeafe;color:#1e40af;padding:2px 8px;border-radius:8px;'
            f'font-size:0.8rem">{s.quartile}</span> &nbsp;'
            f'<span style="background:#f0fdf4;color:{score_color};padding:2px 8px;border-radius:8px;'
            f'font-size:0.8rem">适配度 {s.fit_score}/10</span><br>'
            f'<span style="font-size:0.85rem;color:#64748b">'
            f'{s.publisher} · IF: {s.impact_factor}</span><br>'
            f'<span style="font-size:0.85rem">{s.reason}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

# --- Navigation ---
st.divider()
col_l, col_r = st.columns(2)
with col_l:
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
with col_r:
    st.page_link("pages/3_polish.py", label="文本润色 →", icon="✨")
