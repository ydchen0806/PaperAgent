"""Page 5: 导出 — 审阅修订（润色 + 引用插入）、应用修改并导出。"""

import io
import re
import zipfile

import streamlit as st
from pathlib import Path

st.set_page_config(page_title="导出 - PaperAgent", page_icon="📦", layout="wide")

st.markdown("""
<style>
.review-card {
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 1rem 1.2rem;
    margin: 0.6rem 0;
    transition: all 0.2s;
}
.review-accepted { background: #f0fdf4; border-color: #86efac; }
.review-pending { background: #fffbeb; border-color: #fde68a; }
.review-rejected { background: #fef2f2; border-color: #fecaca; }
.diff-add { background: #dcfce7; color: #166534; font-family: monospace; font-size: 0.85rem; padding: 1px 4px; border-radius: 3px; }
.diff-del { background: #fee2e2; color: #991b1b; text-decoration: line-through; font-family: monospace; font-size: 0.85rem; padding: 1px 4px; border-radius: 3px; }
.stat-badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 0.8rem; font-weight: 600; }
.stat-green { background: #dcfce7; color: #166534; }
.stat-yellow { background: #fef3c7; color: #92400e; }
.stat-gray { background: #f1f5f9; color: #475569; }
.stat-blue { background: #dbeafe; color: #1e40af; }
</style>
""", unsafe_allow_html=True)

st.title("📦 导出结果")

st.info(
    "**功能说明：** 审阅所有修订（润色 + 引用插入），选择接受或拒绝，然后导出。\n"
    "- **润色修订**：查看每个章节的 Diff 对比，决定是否接受\n"
    "- **引用插入**：查看引用插入结果，一键应用到文件\n"
    "- **合并导出**：将润色 + 引用修改直接写入源 `.tex` 文件（覆盖原文件）\n"
    "- **下载/推送**：ZIP 下载或 Git 推送到 Overleaf",
    icon="💡",
)

if not st.session_state.get("doc_structure"):
    st.warning("请先导入论文项目。")
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
    st.stop()

doc = st.session_state.doc_structure
project_dir = Path(st.session_state.project_dir)
main_tex = st.session_state.main_tex_path
polished = st.session_state.get("polished_sections", {})
if "accepted_sections" not in st.session_state:
    st.session_state.accepted_sections = set()
if "rejected_sections" not in st.session_state:
    st.session_state.rejected_sections = set()
accepted = st.session_state.accepted_sections

cite_results = st.session_state.get("insertion_results", [])
has_polished = bool(polished)
has_citations = bool(cite_results)

cite_out_path = main_tex
has_cite_file = cite_out_path.exists()

if "accept_citations" not in st.session_state:
    st.session_state.accept_citations = False

# =====================================================================
# Summary metrics
# =====================================================================
st.subheader("📋 修订概览")

total_sections = len(doc.sections) + (1 if doc.abstract else 0)
polished_count = len(polished)
accepted_count = len(accepted)
rejected_count = len(st.session_state.rejected_sections)

mc1, mc2, mc3, mc4, mc5 = st.columns(5)
mc1.metric("总章节数", total_sections)
mc2.metric("已润色", polished_count)
mc3.metric("已接受润色", accepted_count)
mc4.metric("已拒绝", rejected_count)
mc5.metric("引用插入", f"{len(cite_results)} 条" if cite_results else "无")

if not has_polished and not has_citations:
    st.info("暂无修订结果。请先进行润色或引用插入。")
    col_nav1, col_nav2 = st.columns(2)
    with col_nav1:
        st.page_link("pages/3_polish.py", label="← 前往润色", icon="✨")
    with col_nav2:
        st.page_link("pages/6_citations.py", label="← 前往引用管理", icon="📚")
    st.stop()

from core.diff_generator import side_by_side_html, compute_change_stats
from agents.polish_agent import _section_key

# =====================================================================
# Section 1: Polish review
# =====================================================================
if has_polished:
    st.divider()
    st.subheader("✨ 润色修订审阅")

    ba1, ba2, ba3 = st.columns(3)
    with ba1:
        if st.button("✅ 全部接受润色", key="btn_accept_all", type="primary"):
            st.session_state.accepted_sections = set(polished.keys())
            st.session_state.rejected_sections = set()
            st.rerun()
    with ba2:
        if st.button("❌ 全部拒绝润色", key="btn_reject_all"):
            st.session_state.rejected_sections = set(polished.keys())
            st.session_state.accepted_sections = set()
            st.rerun()
    with ba3:
        if st.button("🔄 重置", key="btn_reset_all"):
            st.session_state.accepted_sections = set()
            st.session_state.rejected_sections = set()
            st.rerun()

    st.caption(f"共 {polished_count} 项润色修订待审阅")

    all_items = []
    if "__abstract__" in polished:
        all_items.append(("__abstract__", "摘要", doc.abstract, polished["__abstract__"]))
    for idx, section in enumerate(doc.sections):
        sec_key = _section_key(idx, section.title)
        if sec_key in polished:
            all_items.append((sec_key, section.title, section.content, polished[sec_key]))

    for key, display_name, original, modified in all_items:
        is_accepted = key in accepted
        is_rejected = key in st.session_state.rejected_sections
        if is_accepted:
            card_class = "review-accepted"
            status_html = '<span class="stat-badge stat-green">✅ 已接受</span>'
        elif is_rejected:
            card_class = "review-rejected"
            status_html = '<span class="stat-badge" style="background:#fee2e2;color:#991b1b">❌ 已拒绝</span>'
        else:
            card_class = "review-pending"
            status_html = '<span class="stat-badge stat-yellow">⏳ 待审阅</span>'

        stats = compute_change_stats(original, modified)

        with st.expander(
            f"{'✅' if is_accepted else '❌' if is_rejected else '⏳'} {display_name}  —  修改 {stats['change_ratio']}%",
            expanded=not is_accepted and not is_rejected,
        ):
            st.markdown(
                f'<div class="review-card {card_class}">'
                f'{status_html} &nbsp; <strong>{display_name}</strong> &nbsp; '
                f'<span class="stat-badge stat-gray">修改 {stats["change_ratio"]}%</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

            diff_html = side_by_side_html(original, modified)
            st.html(diff_html)

            bc1, bc2, bc3 = st.columns(3)
            with bc1:
                if st.button("✅ 接受", key=f"rv_acc_{key}", type="primary", disabled=is_accepted):
                    st.session_state.accepted_sections.add(key)
                    st.session_state.rejected_sections.discard(key)
                    st.rerun()
            with bc2:
                if st.button("❌ 拒绝", key=f"rv_rej_{key}", disabled=is_rejected):
                    st.session_state.rejected_sections.add(key)
                    st.session_state.accepted_sections.discard(key)
                    st.rerun()
            with bc3:
                if (is_accepted or is_rejected) and st.button("🔄 撤销", key=f"rv_reset_{key}"):
                    st.session_state.accepted_sections.discard(key)
                    st.session_state.rejected_sections.discard(key)
                    st.rerun()

# =====================================================================
# Section 2: Citation insertion review
# =====================================================================
if has_citations:
    st.divider()
    st.subheader("📚 引用插入审阅")

    sections_hit = set(r.section_title for r in cite_results)
    keys_inserted = [r.cite_key for r in cite_results]

    cm1, cm2, cm3 = st.columns(3)
    cm1.metric("插入引用数", len(cite_results))
    cm2.metric("涉及章节", len(sections_hit))
    cm3.metric("引用 Key", ", ".join(keys_inserted[:3]) + ("..." if len(keys_inserted) > 3 else ""))

    if has_cite_file:
        st.success(f"引用已直接写入源文件 `{cite_out_path.name}`")
    else:
        st.info("引用插入结果在内存中，点击下方「应用修改」写入文件。")

    is_cite_accepted = st.session_state.accept_citations

    cite_status = "✅ 已接受" if is_cite_accepted else "⏳ 待审阅"
    st.markdown(
        f'<div class="review-card {"review-accepted" if is_cite_accepted else "review-pending"}">'
        f'<span class="stat-badge {"stat-green" if is_cite_accepted else "stat-yellow"}">{cite_status}</span> &nbsp; '
        f'<strong>引用插入</strong> &nbsp; '
        f'<span class="stat-badge stat-blue">📚 {len(cite_results)} 条引用</span> &nbsp; '
        f'<span class="stat-badge stat-gray">{len(sections_hit)} 个章节</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    cc1, cc2 = st.columns(2)
    with cc1:
        if st.button("✅ 接受引用插入", key="btn_accept_cite", type="primary", disabled=is_cite_accepted):
            st.session_state.accept_citations = True
            st.rerun()
    with cc2:
        if is_cite_accepted and st.button("🔄 撤销接受", key="btn_reset_cite"):
            st.session_state.accept_citations = False
            st.rerun()

    with st.expander("查看引用插入详情", expanded=not is_cite_accepted):
        import difflib
        import re as _re_export

        def _hl_cites(text: str) -> str:
            return _re_export.sub(
                r"(\\cite\{[^}]*\})",
                r'<span style="background:#fef08a;color:#854d0e;padding:1px 4px;border-radius:3px;font-weight:600">\1</span>',
                text,
            )

        for idx, r in enumerate(cite_results):
            orig_lines = r.original_snippet.splitlines()
            mod_lines = r.modified_snippet.splitlines()
            has_diff = orig_lines != mod_lines

            _badge_icon = "✅" if has_diff else "⚠️"
            _nochange_html = "" if has_diff else ' <em style="color:#92400e">(未变更 — 引用可能已存在)</em>'
            st.markdown(
                f'<div class="review-card review-accepted">'
                f'<span class="stat-badge stat-blue">#{idx+1} {_badge_icon}</span> '
                f'<code>\\cite{{{r.cite_key}}}</code> → <strong>{r.section_title}</strong>'
                f'{_nochange_html}'
                f'</div>',
                unsafe_allow_html=True,
            )

            if not has_diff:
                continue

            diff_lines = list(difflib.unified_diff(
                orig_lines, mod_lines, fromfile="原文", tofile="插入后", lineterm="", n=2,
            ))
            if diff_lines:
                parts = []
                for line in diff_lines:
                    if line.startswith("+++") or line.startswith("---"):
                        continue
                    elif line.startswith("@@"):
                        parts.append(f'<div style="color:#6b7280;font-size:0.8rem;margin-top:4px">{line}</div>')
                    elif line.startswith("+"):
                        esc = line[1:].replace("<", "&lt;").replace(">", "&gt;")
                        esc = _hl_cites(esc)
                        parts.append(f'<div class="diff-add">+ {esc}</div>')
                    elif line.startswith("-"):
                        esc = line[1:].replace("<", "&lt;").replace(">", "&gt;")
                        parts.append(f'<div class="diff-del">- {esc}</div>')
                    else:
                        esc = line.replace("<", "&lt;").replace(">", "&gt;")
                        parts.append(f'<div style="font-family:monospace;font-size:0.85rem;color:#475569">&nbsp; {esc}</div>')
                st.markdown(
                    '<div style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:8px;padding:8px;'
                    'max-height:300px;overflow-y:auto;margin:4px 0 12px 0">'
                    + "\n".join(parts) + '</div>',
                    unsafe_allow_html=True,
                )

# =====================================================================
# Apply changes — merge polish + citations
# =====================================================================
st.divider()
st.subheader("📝 应用修改")

has_accepted_polish = bool(accepted)
has_accepted_cite = st.session_state.accept_citations and has_citations

if not has_accepted_polish and not has_accepted_cite:
    st.warning("尚未接受任何修订。请在上方审阅并接受需要保留的修改。")
else:
    parts_desc = []
    if has_accepted_polish:
        parts_desc.append(f"{len(accepted)} 项润色")
    if has_accepted_cite:
        parts_desc.append(f"{len(cite_results)} 条引用插入")
    st.success(f"已接受 **{'、'.join(parts_desc)}**，点击下方按钮写入文件。")

    st.caption(
        "ℹ️ 引用插入已在执行时直接写入源文件。此处「应用修改」主要用于将**润色修订**写入源文件。"
    )

    if st.button("✅ 应用所有已接受的修改到 LaTeX", type="primary", key="btn_apply"):
        content = main_tex.read_text(encoding="utf-8", errors="ignore")

        if has_accepted_polish:
            from core.latex_parser import replace_section_content, _extract_sections
            import re as _re_apply

            lines = content.split("\n")
            current_sections = _extract_sections(content, lines)
            sec_by_title = {s.title: s for s in current_sections}

            if "__abstract__" in accepted and "__abstract__" in polished:
                abs_text = polished["__abstract__"]
                abs_marker_start = content.find(r"\begin{abstract}")
                abs_marker_end = content.find(r"\end{abstract}")
                if abs_marker_start != -1 and abs_marker_end != -1:
                    content = (
                        content[:abs_marker_start + len(r"\begin{abstract}")]
                        + "\n" + abs_text + "\n"
                        + content[abs_marker_end:]
                    )
                    lines = content.split("\n")
                    current_sections = _extract_sections(content, lines)
                    sec_by_title = {s.title: s for s in current_sections}

            sorted_keys = sorted(
                [(idx, s) for idx, s in enumerate(doc.sections)
                 if _section_key(idx, s.title) in accepted and _section_key(idx, s.title) in polished],
                key=lambda t: t[1].line_start,
                reverse=True,
            )
            for idx, orig_sec in sorted_keys:
                sec_key = _section_key(idx, orig_sec.title)
                current_sec = sec_by_title.get(orig_sec.title)
                if current_sec:
                    content = replace_section_content(content, current_sec, polished[sec_key])
                    lines = content.split("\n")
                    current_sections = _extract_sections(content, lines)
                    sec_by_title = {s.title: s for s in current_sections}

        main_tex.write_text(content, encoding="utf-8")
        st.success(f"已保存到源文件: `{main_tex.name}`")
        st.balloons()

# =====================================================================
# Selective download
# =====================================================================
st.divider()
st.subheader("📦 下载文件")

# Collect available files by category
_bib_files = sorted(project_dir.rglob("*.bib"))
_fig_exts = {".png", ".jpg", ".jpeg", ".pdf", ".eps", ".svg", ".tikz"}
_fig_files = sorted(
    f for f in project_dir.rglob("*")
    if f.is_file() and f.suffix.lower() in _fig_exts
    and ".git" not in str(f)
)
_tex_files = sorted(
    f for f in project_dir.rglob("*.tex")
    if f.is_file() and ".git" not in str(f)
)

st.markdown("选择要下载的内容：")

dl_mode = st.radio(
    "下载方式",
    ["📄 仅修改后的文档 (.tex)", "📚 仅参考文献 (.bib)", "🖼️ 仅图片",
     "📄+📚 文档 + 参考文献", "📦 完整项目 ZIP"],
    horizontal=False,
    key="dl_mode_radio",
)

if dl_mode == "📄 仅修改后的文档 (.tex)":
    _available_tex = []
    _available_tex.append((main_tex, f"📄 {main_tex.name}（主文档）"))
    for tf in _tex_files:
        if tf != main_tex:
            _available_tex.append((tf, f"  {tf.relative_to(project_dir)}"))

    _selected_tex = st.multiselect(
        "选择 .tex 文件",
        options=range(len(_available_tex)),
        default=[0] if _available_tex else [],
        format_func=lambda i: _available_tex[i][1],
        key="dl_tex_select",
    )

    if _selected_tex and st.button("⬇️ 下载选中的 .tex 文件", key="btn_dl_tex"):
        if len(_selected_tex) == 1:
            f = _available_tex[_selected_tex[0]][0]
            st.download_button(
                label=f"⬇️ {f.name}",
                data=f.read_bytes(),
                file_name=f.name,
                mime="text/x-tex",
                key="dl_single_tex",
            )
        else:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for idx in _selected_tex:
                    f = _available_tex[idx][0]
                    zf.write(f, f.name)
            buf.seek(0)
            st.download_button(
                label="⬇️ 下载 .tex 打包",
                data=buf,
                file_name=f"{project_dir.name}_tex.zip",
                mime="application/zip",
                key="dl_tex_zip",
            )

elif dl_mode == "📚 仅参考文献 (.bib)":
    if not _bib_files:
        st.info("项目中未找到 .bib 文件。")
    else:
        _do_norm = st.checkbox(
            "🔧 下载前自动标准化（修复共一标记、会议简写、entry 类型等）",
            value=False, key="dl_bib_normalize",
        )
        for bf in _bib_files:
            rel = bf.relative_to(project_dir)
            bib_data = bf.read_bytes()
            file_name = bf.name
            size_kb = len(bib_data) / 1024

            if _do_norm:
                from core.bib_normalizer import normalize_bib
                norm_result = normalize_bib(bib_data.decode("utf-8", errors="ignore"))
                bib_data = norm_result.normalized_bib.encode("utf-8")
                extra = f" → 标准化后 {norm_result.changed_count} 个条目修改" if norm_result.changes else " → 无需修改"
            else:
                extra = ""

            st.download_button(
                label=f"⬇️ {rel}（{size_kb:.1f} KB）{extra}",
                data=bib_data,
                file_name=file_name,
                mime="text/plain",
                key=f"dl_bib_{bf.name}",
            )

elif dl_mode == "🖼️ 仅图片":
    if not _fig_files:
        st.info("项目中未找到图片文件。")
    else:
        st.caption(f"共 {len(_fig_files)} 个图片文件")
        _sel_figs = st.multiselect(
            "选择图片",
            options=range(len(_fig_files)),
            default=list(range(len(_fig_files))),
            format_func=lambda i: str(_fig_files[i].relative_to(project_dir)),
            key="dl_fig_select",
        )
        if _sel_figs and st.button("⬇️ 下载选中的图片", key="btn_dl_figs"):
            if len(_sel_figs) == 1:
                f = _fig_files[_sel_figs[0]]
                st.download_button(
                    label=f"⬇️ {f.name}",
                    data=f.read_bytes(),
                    file_name=f.name,
                    key="dl_single_fig",
                )
            else:
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for idx in _sel_figs:
                        f = _fig_files[idx]
                        zf.write(f, str(f.relative_to(project_dir)))
                buf.seek(0)
                st.download_button(
                    label=f"⬇️ 下载 {len(_sel_figs)} 张图片",
                    data=buf,
                    file_name=f"{project_dir.name}_figures.zip",
                    mime="application/zip",
                    key="dl_figs_zip",
                )

elif dl_mode == "📄+📚 文档 + 参考文献":
    _doc_bib_files = []
    _doc_bib_files.append(main_tex)
    _doc_bib_files.extend(_bib_files)
    st.caption(f"将下载: {', '.join(f.name for f in _doc_bib_files)}")
    if st.button("⬇️ 下载文档 + 参考文献", key="btn_dl_doc_bib"):
        if len(_doc_bib_files) == 1:
            f = _doc_bib_files[0]
            st.download_button(
                label=f"⬇️ {f.name}",
                data=f.read_bytes(),
                file_name=f.name,
                key="dl_single_docbib",
            )
        else:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in _doc_bib_files:
                    zf.write(f, f.name)
            buf.seek(0)
            st.download_button(
                label="⬇️ 下载 .tex + .bib",
                data=buf,
                file_name=f"{project_dir.name}_doc_bib.zip",
                mime="application/zip",
                key="dl_docbib_zip",
            )

else:  # 完整项目 ZIP
    if st.button("📦 生成完整项目 ZIP", key="btn_zip"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in sorted(project_dir.rglob("*")):
                if file_path.is_file() and ".git" not in str(file_path):
                    arcname = file_path.relative_to(project_dir)
                    zf.write(file_path, arcname)
        buf.seek(0)
        st.download_button(
            label="⬇️ 下载完整项目 ZIP",
            data=buf,
            file_name=f"{project_dir.name}_final.zip",
            mime="application/zip",
            key="dl_zip",
        )

# =====================================================================
# Git push
# =====================================================================
st.divider()
st.subheader("🔀 推送到 Overleaf (Git)")

commit_msg = st.text_input(
    "提交信息",
    value="Polish and cite paper with PaperAgent",
    key="git_commit_msg",
)

if st.button("🚀 Git Push", key="btn_git_push"):
    import subprocess
    git_dir = project_dir / ".git"
    if not git_dir.exists():
        st.error("此项目不是通过 Git 克隆的，无法推送。请使用 ZIP 下载方式导出。")
    else:
        try:
            subprocess.run(["git", "add", "-A"], cwd=str(project_dir), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", commit_msg], cwd=str(project_dir), check=True, capture_output=True)
            result = subprocess.run(["git", "push"], cwd=str(project_dir), check=True, capture_output=True, text=True)
            st.success("已成功推送到 Overleaf！")
            st.code(result.stdout or result.stderr)
        except subprocess.CalledProcessError as e:
            st.error(f"Git push 失败: {e.stderr}")

# =====================================================================
# Diff report
# =====================================================================
st.divider()
st.subheader("📄 完整 Diff 报告")

_has_any = has_polished or has_citations
if _has_any and st.button("📄 生成 Diff 报告", key="btn_diff_report"):
    from core.diff_generator import unified_diff

    report_parts = []

    if has_polished:
        report_parts.append("=" * 60)
        report_parts.append("润色修订")
        report_parts.append("=" * 60)

        if "__abstract__" in polished:
            report_parts.append("-" * 40)
            report_parts.append("摘要 (ABSTRACT)")
            report_parts.append("-" * 40)
            report_parts.append(unified_diff(doc.abstract, polished["__abstract__"], "abstract.tex"))

        for idx, section in enumerate(doc.sections):
            sec_key = _section_key(idx, section.title)
            if sec_key in polished:
                report_parts.append("-" * 40)
                report_parts.append(f"章节: {section.title}")
                report_parts.append("-" * 40)
                report_parts.append(unified_diff(section.content, polished[sec_key], f"{section.title}.tex"))

    if has_citations:
        report_parts.append("")
        report_parts.append("=" * 60)
        report_parts.append("引用插入")
        report_parts.append("=" * 60)
        for r in cite_results:
            report_parts.append(f"\n\\cite{{{r.cite_key}}} → {r.section_title}")
            report_parts.append(unified_diff(r.original_snippet, r.modified_snippet, r.section_title))

    full_report = "\n\n".join(report_parts)
    st.text_area("Diff 报告", full_report, height=400, key="diff_report_area", label_visibility="collapsed")
    st.download_button(
        label="⬇️ 下载 Diff 报告",
        data=full_report,
        file_name="paperagent_diff_report.txt",
        mime="text/plain",
        key="dl_diff",
    )

# --- Navigation ---
st.divider()
col_l, col_r = st.columns(2)
with col_l:
    st.page_link("pages/6_citations.py", label="← 引用管理", icon="📚")
with col_r:
    st.page_link("pages/7_arxiv.py", label="arXiv 提交 →", icon="🚀")
