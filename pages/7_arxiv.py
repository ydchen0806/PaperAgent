"""Page 7: arXiv / 预印本提交 — 智能预检、编译、打包、自动上传。"""

import time
import streamlit as st
from pathlib import Path

st.set_page_config(page_title="arXiv 提交 - PaperAgent", page_icon="🚀", layout="wide")
st.title("🚀 arXiv / 预印本提交")

st.info(
    "**一站式智能 arXiv 投稿流程：**\n"
    "1. **智能预检** — 自动提取元数据、检测包兼容性、.bbl 状态\n"
    "2. **编译 PDF** — 支持自动生成 .bbl，检测 bibtex/biber\n"
    "3. **智能打包** — 展开多文件、清理不兼容包、选择润色后文件\n"
    "4. **自动提交** — Playwright 自动登录上传 + 凭据管理\n\n"
    "**推荐流程：** 预检 → 编译 → 打包 → 提交",
    icon="💡",
)

if not st.session_state.get("doc_structure"):
    st.warning("请先导入论文项目。")
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
    st.stop()

doc = st.session_state.doc_structure
project_dir = Path(st.session_state.project_dir)
main_tex = st.session_state.main_tex_path

# =====================================================================
# Tab layout
# =====================================================================
tab_precheck, tab_compile, tab_package, tab_upload = st.tabs([
    "🔍 智能预检",
    "🔨 编译 PDF",
    "📦 智能打包",
    "🚀 自动提交",
])

# =====================================================================
# Tab 1: Smart Pre-check
# =====================================================================
with tab_precheck:
    st.markdown("#### 🔍 提交前智能预检")
    st.caption("自动提取元数据、分析包兼容性、检查 .bbl 状态。")

    tex_content = main_tex.read_text(encoding="utf-8", errors="ignore") if main_tex.exists() else ""

    # --- Metadata extraction ---
    from agents.checklist_agent import extract_keywords_from_tex as _extract_keywords_from_tex_check
    st.markdown("##### 📝 自动提取的元数据")

    if "arxiv_metadata" not in st.session_state:
        st.session_state.arxiv_metadata = None

    model = st.session_state.get("selected_model", "")
    provider = st.session_state.get("selected_provider", None)

    col_extract, col_reset = st.columns([3, 1])
    with col_extract:
        if st.button("🤖 提取元数据" + ("（含 AI 分类推荐）" if model else ""), type="primary",
                      key="btn_extract_meta"):
            from core.arxiv_tools import extract_arxiv_metadata
            with st.spinner("正在提取..."):
                meta = extract_arxiv_metadata(doc, tex_content, model=model, provider=provider)
            st.session_state.arxiv_metadata = meta
            st.rerun()
    with col_reset:
        if st.session_state.arxiv_metadata and st.button("🔄 重新提取", key="btn_reset_meta"):
            st.session_state.arxiv_metadata = None
            st.session_state.pop("meta_author_list", None)
            st.rerun()

    meta = st.session_state.arxiv_metadata
    if meta:
        st.session_state.meta_title = st.text_input("标题", value=meta.get("title", ""), key="_meta_title")
        st.session_state.meta_abstract = st.text_area(
            "摘要", value=meta.get("abstract", ""), height=120, key="_meta_abstract"
        )
        mc1, mc2, mc3 = st.columns(3)
        with mc1:
            st.session_state.meta_authors = st.text_input(
                "作者", value=meta.get("authors", ""), key="_meta_authors"
            )
        with mc2:
            from core.arxiv_tools import ARXIV_CATEGORIES
            cat_val = meta.get("category", "cs.AI")
            cat_idx = ARXIV_CATEGORIES.index(cat_val) if cat_val in ARXIV_CATEGORIES else 0
            st.session_state.meta_category = st.selectbox(
                "arXiv 分类", ARXIV_CATEGORIES, index=cat_idx, key="_meta_cat"
            )
        with mc3:
            kw = meta.get("keywords", "")
            _kw_source = "AI 自动提取" if not _extract_keywords_from_tex_check(tex_content) and kw else "文档提取"
            st.session_state.meta_keywords = st.text_input(
                f"关键词（{_kw_source}）", value=kw, key="_meta_kw",
                placeholder="keyword1, keyword2, ..."
            )
            ai_cats = meta.get("ai_categories", [])
            if ai_cats:
                st.caption(f"AI 推荐分类: {', '.join(ai_cats)}")

        st.session_state.meta_comments = st.text_input(
            "Comments (可选)", placeholder="e.g. 15 pages, 8 figures, accepted at CVPR 2026",
            key="_meta_comments"
        )

        author_list = meta.get("author_list", [])
        if author_list:
            st.markdown("##### 👥 作者列表（用于 Preprints.org / arXiv 等平台）")
            st.caption("First Name、Last Name、E-Mail、Affiliation 等，可编辑后复制到提交表单。")
            if "meta_author_list" not in st.session_state:
                st.session_state.meta_author_list = [dict(a) for a in author_list]

            for idx, a in enumerate(st.session_state.meta_author_list):
                _disp = f"{a.get('first_name','')} {a.get('last_name','')}".strip() or a.get("full_name", "") or "(未解析)"
                with st.expander(f"作者 {idx + 1}: {_disp}", expanded=(idx == 0)):
                    c1, c2 = st.columns(2)
                    with c1:
                        st.session_state.meta_author_list[idx]["first_name"] = st.text_input(
                            "First Name *", value=a.get("first_name", ""), key=f"_author_fn_{idx}"
                        )
                        st.session_state.meta_author_list[idx]["last_name"] = st.text_input(
                            "Last Name *", value=a.get("last_name", ""), key=f"_author_ln_{idx}"
                        )
                        st.session_state.meta_author_list[idx]["email"] = st.text_input(
                            "E-Mail *", value=a.get("email", ""), key=f"_author_email_{idx}",
                            placeholder="author@example.com"
                        )
                        st.session_state.meta_author_list[idx]["orcid"] = st.text_input(
                            "ORCID (可选)", value=a.get("orcid", ""), key=f"_author_orcid_{idx}",
                            placeholder="0000-0000-0000-0000"
                        )
                    with c2:
                        st.session_state.meta_author_list[idx]["affiliation"] = st.text_input(
                            "Affiliation *", value=a.get("affiliation", ""), key=f"_author_aff_{idx}",
                            placeholder="University / Institution"
                        )
                        st.session_state.meta_author_list[idx]["country"] = st.text_input(
                            "Country/Region", value=a.get("country", ""), key=f"_author_country_{idx}",
                            placeholder="e.g. China, United States"
                        )
                        st.session_state.meta_author_list[idx]["corresponding"] = st.checkbox(
                            "Corresponding Author", value=a.get("corresponding", False), key=f"_author_corr_{idx}"
                        )

            _ab1, _ab2 = st.columns(2)
            with _ab1:
                if st.button("➕ 添加作者", key="btn_add_author"):
                    st.session_state.meta_author_list.append({
                        "first_name": "", "last_name": "", "full_name": "", "email": "",
                        "orcid": "", "affiliation": "", "country": "", "corresponding": False,
                    })
                    st.rerun()
            with _ab2:
                import json
                _auth_export = json.dumps(st.session_state.meta_author_list, ensure_ascii=False, indent=2)
                st.download_button("📋 导出作者列表 (JSON)", data=_auth_export, file_name="authors.json",
                                   mime="application/json", key="dl_authors")

            st.session_state.arxiv_metadata["author_list"] = st.session_state.meta_author_list
    else:
        st.caption("点击上方按钮自动提取论文元数据。")

    # --- Pre-submission checks ---
    st.markdown("---")
    st.markdown("##### ✅ arXiv 提交检查")

    if st.button("🔍 运行预检", key="btn_precheck"):
        from core.arxiv_tools import run_presubmission_checks
        checks = run_presubmission_checks(project_dir, main_tex, tex_content)
        st.session_state._precheck_results = checks
        st.rerun()

    if st.session_state.get("_precheck_results"):
        level_icons = {"ok": "✅", "warn": "⚠️", "error": "❌"}
        for chk in st.session_state._precheck_results:
            icon = level_icons.get(chk["level"], "❓")
            st.markdown(f"- {icon} **{chk['item']}**: {chk['detail']}")

# =====================================================================
# Tab 2: Compile
# =====================================================================
with tab_compile:
    st.markdown("#### 🔨 LaTeX 编译")
    st.caption("编译当前项目 .tex → PDF，支持自动生成 .bbl 文件。")

    from core.arxiv_tools import check_latex_installation, detect_bib_backend
    tools = check_latex_installation()

    available_engines = [e for e in ["pdflatex", "xelatex", "lualatex"] if tools.get(e)]

    if not available_engines:
        st.error(
            "⚠️ 未检测到 LaTeX 编译器。请安装 TeX Live：\n"
            "```bash\n"
            "apt-get install texlive-latex-base texlive-latex-extra texlive-fonts-recommended texlive-science latexmk\n"
            "```"
        )
    else:
        tool_status = " · ".join(f"{'✅' if v else '❌'} {k}" for k, v in tools.items())
        st.caption(f"编译环境: {tool_status}")

        col_eng, col_tex = st.columns([1, 2])
        with col_eng:
            engine = st.selectbox("编译引擎", available_engines, key="compile_engine")
        with col_tex:
            tex_files = list(project_dir.rglob("*.tex"))
            tex_names = [str(f.relative_to(project_dir)) for f in tex_files]
            main_idx = 0
            main_rel = str(main_tex.relative_to(project_dir)) if main_tex else ""
            if main_rel in tex_names:
                main_idx = tex_names.index(main_rel)
            selected_tex = st.selectbox("编译文件", tex_names, index=main_idx, key="compile_tex")

        # --- .bbl auto-generation ---
        st.markdown("---")
        tex_content_for_bib = (project_dir / selected_tex).read_text(
            encoding="utf-8", errors="ignore"
        ) if (project_dir / selected_tex).exists() else ""
        backend = detect_bib_backend(tex_content_for_bib)
        bbl_path = (project_dir / selected_tex).parent / (Path(selected_tex).stem + ".bbl")

        bbl_c1, bbl_c2 = st.columns([2, 1])
        with bbl_c1:
            if backend == "none":
                st.caption("📚 使用 `thebibliography` 环境（无需 .bbl）")
            else:
                backend_label = "biber" if backend == "biber" else "bibtex"
                bbl_exists = bbl_path.exists()
                st.caption(
                    f"📚 检测到引用后端: **{backend_label}** | "
                    f".bbl 状态: {'✅ 已存在' if bbl_exists else '❌ 未生成'}"
                )
        with bbl_c2:
            if backend != "none":
                if st.button("📚 自动生成 .bbl", key="btn_gen_bbl"):
                    from core.arxiv_tools import generate_bbl
                    tex_path = project_dir / selected_tex
                    with st.spinner(f"正在运行 {engine} → {backend} → {engine} × 2 ..."):
                        success, log, bbl_result = generate_bbl(tex_path, engine=engine)
                    if success and bbl_result:
                        st.success(f"✅ 生成成功: `{bbl_result.name}` ({bbl_result.stat().st_size / 1024:.1f} KB)")
                    elif success:
                        st.info("无需生成 .bbl（文档使用 thebibliography 环境）")
                    else:
                        st.error("❌ .bbl 生成失败")
                    with st.expander("查看编译日志"):
                        st.text_area("日志", log[-3000:], height=200, key="bbl_gen_log",
                                     label_visibility="collapsed")

        # --- Full compile ---
        st.markdown("---")
        if st.button("🔨 开始编译", type="primary", key="btn_compile"):
            from core.arxiv_tools import compile_latex

            tex_path = project_dir / selected_tex
            _p = st.progress(0, text="正在编译...")
            t0 = time.time()
            _p.progress(20, text=f"使用 {engine} 编译中...")

            success, log, pdf_path = compile_latex(tex_path, engine=engine)
            elapsed = time.time() - t0
            _p.progress(100, text=f"编译{'成功' if success else '失败'}！耗时 {elapsed:.1f}s")

            if success:
                st.success(f"✅ 编译成功！PDF: `{pdf_path.name}` ({pdf_path.stat().st_size / 1024:.0f} KB)")
                st.session_state._compiled_pdf = pdf_path

                with open(pdf_path, "rb") as f:
                    st.download_button(
                        "⬇️ 下载 PDF", data=f.read(), file_name=pdf_path.name,
                        mime="application/pdf", key="dl_compiled_pdf",
                    )
            else:
                st.error("❌ 编译失败")

            with st.expander("查看编译日志", expanded=not success):
                error_lines = [l for l in log.split("\n") if "error" in l.lower() or "!" in l]
                if error_lines:
                    st.markdown("**错误摘要：**")
                    for line in error_lines[:20]:
                        st.code(line, language="text")
                st.text_area("完整日志", log[-5000:], height=300, key="compile_log",
                             label_visibility="collapsed")

# =====================================================================
# Tab 3: Smart Package
# =====================================================================
with tab_package:
    st.markdown("#### 📦 智能 arXiv 打包")
    st.caption("自动清理注释、修复不兼容包、展开多文件结构、选择润色后文件。")

    # --- Options ---
    st.markdown("##### ⚙️ 打包选项")

    pc1, pc2, pc3 = st.columns(3)
    with pc1:
        strip_comments = st.checkbox("去除 .tex 注释", value=True, key="arxiv_strip",
                                     help="移除 LaTeX 注释行和行内注释")
    with pc2:
        do_sanitize = st.checkbox("修复不兼容包", value=True, key="arxiv_sanitize",
                                  help="自动移除/修复 arXiv 不兼容的 LaTeX 包")
    with pc3:
        do_flatten = st.checkbox("展开为单文件", value=True, key="arxiv_flatten",
                                 help="将 \\input/\\include 展开为单个 .tex")

    pc4, pc5 = st.columns(2)
    with pc4:
        inline_bbl = st.checkbox("内联 .bbl", value=False, key="arxiv_inline_bbl",
                                 help="将 .bbl 内容嵌入 .tex 中（替换 \\bibliography 命令）")
    with pc5:
        include_bbl = st.checkbox("包含 .bbl 文件", value=True, key="arxiv_bbl",
                                  help="arXiv 要求包含编译好的 .bbl 文件")

    # --- Select final tex ---
    st.markdown("---")
    st.markdown("##### 📄 选择主文件")

    final_options: list[tuple[str, Path | None]] = [("原始主文件", None)]
    final_tex = main_tex.parent / f"{main_tex.stem}_final{main_tex.suffix}"
    cited_tex = main_tex.parent / f"{main_tex.stem}_cited{main_tex.suffix}"
    if final_tex.exists():
        final_options.append((f"润色后文件 ({final_tex.name})", final_tex))
    if cited_tex.exists():
        final_options.append((f"引用插入后文件 ({cited_tex.name})", cited_tex))

    selected_final_idx = st.radio(
        "选择要打包的主 .tex 文件",
        range(len(final_options)),
        format_func=lambda i: final_options[i][0],
        key="arxiv_final_choice",
        horizontal=True,
    )
    use_final = final_options[selected_final_idx][1]

    if include_bbl and not inline_bbl:
        bbl_path = main_tex.parent / (main_tex.stem + ".bbl")
        if not bbl_path.exists():
            st.warning(
                f"⚠️ 未找到 `{bbl_path.name}`。"
                "请先在「编译 PDF」中编译或点击「自动生成 .bbl」。"
            )

    # --- Package sanitize preview ---
    if do_sanitize:
        st.markdown("---")
        st.markdown("##### 🔧 包兼容性预览")
        tex_content_pkg = main_tex.read_text(encoding="utf-8", errors="ignore") if main_tex.exists() else ""
        if use_final and use_final.exists():
            tex_content_pkg = use_final.read_text(encoding="utf-8", errors="ignore")
        from core.arxiv_tools import sanitize_packages
        _, preview_changes = sanitize_packages(tex_content_pkg)
        if preview_changes:
            for chg in preview_changes:
                st.markdown(f"- 🔧 {chg}")
        else:
            st.success("未发现需要修复的包问题。")

    # --- Run packaging ---
    st.markdown("---")
    if st.button("📦 生成 arXiv 提交包", type="primary", key="btn_package"):
        from core.arxiv_tools import package_for_arxiv

        _p = st.progress(0, text="正在打包...")
        t0 = time.time()
        _p.progress(30, text="清理文件、收集依赖...")

        output_path = project_dir / f"{main_tex.stem}_arxiv.tar.gz"
        success, archive_path, msg, change_log = package_for_arxiv(
            project_dir, main_tex,
            output_path=output_path,
            strip_comments=strip_comments,
            do_flatten=do_flatten,
            do_sanitize=do_sanitize,
            use_final_tex=use_final,
            inline_bbl=inline_bbl,
        )
        elapsed = time.time() - t0
        _p.progress(100, text=f"{'打包成功' if success else '打包失败'}！耗时 {elapsed:.1f}s")

        if success:
            st.success(f"✅ {msg}")
            st.session_state._arxiv_archive = archive_path

            if change_log:
                with st.expander(f"📋 修改日志 ({len(change_log)} 项)", expanded=True):
                    for cl in change_log:
                        st.markdown(f"- {cl}")

            with open(archive_path, "rb") as f:
                st.download_button(
                    "⬇️ 下载 .tar.gz", data=f.read(), file_name=archive_path.name,
                    mime="application/gzip", key="dl_arxiv_tar",
                )

            st.markdown("---")
            st.markdown("**arXiv 提交检查清单：**")
            checks = [
                ("主文件", f"`{main_tex.name}`" + (f" → `{use_final.name}`" if use_final else ""), True),
                (".bbl 文件", f"`{main_tex.stem}.bbl`",
                 inline_bbl or (main_tex.parent / (main_tex.stem + ".bbl")).exists()),
                ("图片文件", f"{len(doc.figures)} 个 figure 环境", len(doc.figures) > 0),
                ("单文件结构", "已展开" if do_flatten else "多文件", do_flatten),
                ("包兼容性", "已修复" if do_sanitize else "未检查", do_sanitize),
                ("无编译错误", "请在编译标签确认", bool(st.session_state.get("_compiled_pdf"))),
            ]
            for label, detail, ok in checks:
                icon = "✅" if ok else "⚠️"
                st.markdown(f"- {icon} **{label}**: {detail}")
        else:
            st.error(f"❌ {msg}")

# =====================================================================
# Tab 4: Upload
# =====================================================================
with tab_upload:
    st.markdown("#### 🚀 提交到预印本平台")

    from core.arxiv_tools import PREPRINT_PLATFORMS

    platform = st.selectbox("选择平台", list(PREPRINT_PLATFORMS.keys()), key="upload_platform")
    info = PREPRINT_PLATFORMS[platform]
    st.caption(f"💡 {info['notes']}")

    archive = st.session_state.get("_arxiv_archive")

    if not archive or not Path(archive).exists():
        st.warning("⚠️ 请先在「智能打包」标签中生成提交包。")
    else:
        st.success(f"📦 提交包已就绪: `{Path(archive).name}`")

    # --- Method selector ---
    st.markdown("---")
    upload_method = st.radio(
        "上传方式",
        ["🖱️ 手动上传（推荐）", "🍪 Cookie 自动登录", "🔑 账号密码登录", "📜 生成 Selenium 脚本"],
        key="upload_method",
        horizontal=True,
    )

    # --- Method 1: Manual ---
    if upload_method == "🖱️ 手动上传（推荐）":
        st.markdown("##### 🖱️ 手动上传")
        st.markdown(
            "1. 下载 `.tar.gz` 提交包\n"
            "2. 打开平台提交页面\n"
            "3. 登录、上传文件、填写元数据\n"
            "4. 预览确认后提交"
        )
        if archive and Path(archive).exists():
            with open(archive, "rb") as f:
                st.download_button(
                    f"⬇️ 下载提交包", data=f.read(), file_name=Path(archive).name,
                    mime="application/gzip", key="dl_manual_tar",
                )
        st.link_button(f"🔗 打开 {platform} 提交页面", info["url"])

    # --- Method 2: Cookie login ---
    elif upload_method == "🍪 Cookie 自动登录":
        st.markdown("##### 🍪 Cookie 自动登录")
        st.caption(
            "从浏览器开发者工具 → Application → Cookies 中复制 arXiv 的 cookie 字符串。"
        )

        from core.arxiv_tools import load_arxiv_credentials, save_arxiv_credentials

        creds = load_arxiv_credentials()
        saved_cookie = creds.get("cookie", "")

        cookie_input = st.text_area(
            "arXiv Cookie", value=saved_cookie, height=80,
            key="cookie_input", placeholder="tapir_session=xxxx; browser=xxx; ...",
        )

        sc1, sc2 = st.columns(2)
        with sc1:
            if st.button("💾 保存 Cookie", key="btn_save_cookie"):
                save_arxiv_credentials(cookie=cookie_input)
                st.success("Cookie 已保存。")
        with sc2:
            _can_submit = bool(archive and Path(archive).exists() and cookie_input)
            if st.button("🚀 自动提交", key="btn_cookie_submit", type="primary",
                         disabled=not _can_submit):
                _run_auto_submit(archive, cookie=cookie_input)

    # --- Method 3: Username/Password ---
    elif upload_method == "🔑 账号密码登录":
        st.markdown("##### 🔑 账号密码登录")

        from core.arxiv_tools import load_arxiv_credentials, save_arxiv_credentials

        creds = load_arxiv_credentials()

        uc1, uc2 = st.columns(2)
        with uc1:
            username = st.text_input("arXiv 用户名/邮箱", value=creds.get("username", ""),
                                     key="arxiv_username")
        with uc2:
            password = st.text_input("arXiv 密码", value=creds.get("password", ""),
                                     type="password", key="arxiv_password")

        sc1, sc2 = st.columns(2)
        with sc1:
            if st.button("💾 保存凭据", key="btn_save_creds"):
                save_arxiv_credentials(username=username, password=password)
                st.success("凭据已保存（密码以 base64 编码存储）。")
        with sc2:
            _can_submit = bool(archive and Path(archive).exists() and username and password)
            if st.button("🚀 自动提交", key="btn_pass_submit", type="primary",
                         disabled=not _can_submit):
                _run_auto_submit(archive, username=username, password=password)

    # --- Method 4: Selenium script (legacy) ---
    elif upload_method == "📜 生成 Selenium 脚本":
        st.markdown("##### 📜 生成 Selenium 脚本（旧版）")
        st.caption("生成 Python 脚本，在本地用 Chrome 半自动上传。需安装 selenium + chromedriver。")

        meta = st.session_state.get("arxiv_metadata") or {}
        if archive and Path(archive).exists():
            if st.button("🤖 生成脚本", key="btn_gen_upload_script"):
                from core.arxiv_tools import generate_arxiv_upload_script
                script = generate_arxiv_upload_script(
                    archive_path=Path(archive),
                    metadata={
                        "title": meta.get("title", st.session_state.get("meta_title", "")),
                        "abstract": meta.get("abstract", st.session_state.get("meta_abstract", "")),
                        "authors": meta.get("authors", st.session_state.get("meta_authors", "")),
                        "category": meta.get("category", st.session_state.get("meta_category", "cs.CV")),
                    },
                )
                script_path = project_dir / "arxiv_upload.py"
                script_path.write_text(script, encoding="utf-8")
                st.success(f"脚本已生成: `{script_path.name}`")
                st.code(script, language="python")
                st.download_button(
                    "⬇️ 下载脚本", data=script, file_name="arxiv_upload.py",
                    mime="text/x-python", key="dl_upload_script",
                )

    # --- All platform links ---
    st.markdown("---")
    st.markdown("##### 📋 各平台提交链接")
    for name, pinfo in PREPRINT_PLATFORMS.items():
        st.markdown(f"- [{name}]({pinfo['url']}) — {pinfo['notes']}")


# =====================================================================
# Helper: run auto-submit via Playwright
# =====================================================================
def _run_auto_submit(archive: str, **cred_kwargs: str) -> None:
    """Execute Playwright-based arXiv submission with progress feedback."""
    from core.arxiv_tools import arxiv_auto_submit

    meta = st.session_state.get("arxiv_metadata") or {}
    metadata = {
        "title": st.session_state.get("meta_title", meta.get("title", "")),
        "abstract": st.session_state.get("meta_abstract", meta.get("abstract", "")),
        "authors": st.session_state.get("meta_authors", meta.get("authors", "")),
        "category": st.session_state.get("meta_category", meta.get("category", "cs.CV")),
        "comments": st.session_state.get("meta_comments", ""),
    }
    credentials = {k: v for k, v in cred_kwargs.items() if v}

    screenshot_dir = Path(st.session_state.project_dir) / ".arxiv_screenshots"

    progress_bar = st.progress(0, text="准备自动提交...")

    def _prog(step: int, total: int, msg: str) -> None:
        progress_bar.progress(step / total, text=msg)

    result = arxiv_auto_submit(
        archive_path=Path(archive),
        metadata=metadata,
        credentials=credentials,
        screenshot_dir=screenshot_dir,
        progress_callback=_prog,
    )

    progress_bar.progress(1.0, text="提交流程结束")

    if result["success"]:
        st.success(f"✅ {result['message']}")
        if result.get("submission_id"):
            st.info(f"📝 Submission ID: **{result['submission_id']}**")
    else:
        st.error(f"❌ {result['message']}")

    if result.get("screenshots"):
        with st.expander(f"📸 过程截图 ({len(result['screenshots'])} 张)"):
            for sp in result["screenshots"]:
                if Path(sp).exists():
                    st.image(sp, caption=Path(sp).stem)


# --- Navigation ---
st.divider()
col_l, col_r = st.columns(2)
with col_l:
    st.page_link("pages/5_export.py", label="← 导出结果", icon="📦")
with col_r:
    st.page_link("pages/1_project_import.py", label="重新导入 →", icon="📁")
