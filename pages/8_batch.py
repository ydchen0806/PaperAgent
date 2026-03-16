"""Page 8: 批量处理 — 批量润色/引用插入 50+ 篇论文。"""

import tempfile
import time
import zipfile
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="批量处理 - PaperAgent", page_icon="📦", layout="wide")
st.title("📦 批量处理")

st.info(
    "**功能说明：** 批量处理多篇论文，支持同时润色 50+ 篇。\n"
    "- **上传 ZIP**：每个 ZIP 包含一个完整 LaTeX 项目\n"
    "- **并行处理**：多篇论文同时润色，自动限速防止 API 超限\n"
    "- **实时监控**：仪表盘展示每篇文章的处理进度\n"
    "- **一键下载**：处理完成后打包下载所有结果\n\n"
    "**需要先在侧边栏配置 API Key。**",
    icon="💡",
)

if not st.session_state.get("api_keys"):
    st.error("⚠️ 尚未配置 API Key，请先在左侧边栏「快速配置」中填写。")
    st.stop()

from core.batch_engine import (
    submit_batch, get_batch, cancel_batch, clear_batch,
    DocStatus, BatchJob,
)
from config.settings import POLISH_LEVELS

# --- State init ---
if "batch_workspace" not in st.session_state:
    st.session_state.batch_workspace = None
if "batch_projects" not in st.session_state:
    st.session_state.batch_projects = []

BATCH_JOB_ID = "main_batch"

# =====================================================================
# Step 1: Upload
# =====================================================================
st.subheader("📁 上传论文")

upload_method = st.radio(
    "选择上传方式", ["上传多个 ZIP 文件", "指定服务器目录"],
    horizontal=True, key="batch_upload_method",
)

if upload_method == "上传多个 ZIP 文件":
    uploaded = st.file_uploader(
        "上传 ZIP 文件（每个 ZIP 包含一个 LaTeX 项目）",
        type=["zip"], accept_multiple_files=True,
        key="batch_zip_upload",
    )
    if uploaded and st.button("📂 解压并准备", key="btn_batch_extract"):
        workspace = Path(tempfile.mkdtemp(prefix="paperagent_batch_"))
        projects = []
        for zf in uploaded:
            proj_name = Path(zf.name).stem
            proj_dir = workspace / proj_name
            proj_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zf) as z:
                z.extractall(proj_dir)
            tex_files = list(proj_dir.rglob("*.tex"))
            if tex_files:
                projects.append(proj_dir)
            else:
                top_dirs = [d for d in proj_dir.iterdir() if d.is_dir()]
                for d in top_dirs:
                    if list(d.rglob("*.tex")):
                        projects.append(d)
        st.session_state.batch_workspace = workspace
        st.session_state.batch_projects = projects
        st.rerun()
else:
    dir_path = st.text_input(
        "服务器目录路径（包含多个子文件夹，每个子文件夹是一个 LaTeX 项目）",
        placeholder="/path/to/papers/",
        key="batch_dir_input",
    )
    if dir_path and st.button("📂 扫描目录", key="btn_batch_scan"):
        base = Path(dir_path)
        if not base.exists():
            st.error("目录不存在。")
        else:
            projects = []
            for sub in sorted(base.iterdir()):
                if sub.is_dir() and list(sub.rglob("*.tex")):
                    projects.append(sub)
            if not projects:
                tex_in_root = list(base.glob("*.tex"))
                if tex_in_root:
                    projects = [base]
            st.session_state.batch_workspace = base
            st.session_state.batch_projects = projects
            st.rerun()

# --- Show discovered projects ---
projects = st.session_state.batch_projects
if projects:
    st.success(f"发现 **{len(projects)}** 个 LaTeX 项目")
    with st.expander("查看项目列表", expanded=len(projects) <= 10):
        for i, p in enumerate(projects):
            tex_count = len(list(p.rglob("*.tex")))
            st.caption(f"{i+1}. `{p.name}` — {tex_count} 个 .tex 文件")

# =====================================================================
# Step 2: Configuration
# =====================================================================
if projects:
    st.divider()
    st.subheader("⚙️ 批量配置")

    bc1, bc2, bc3 = st.columns(3)
    with bc1:
        tier_labels = [f"{l.icon} {l.name}" for l in POLISH_LEVELS]
        tier_idx = st.selectbox("润色等级", range(len(POLISH_LEVELS)),
                                format_func=lambda i: tier_labels[i], key="batch_tier")
        tier = POLISH_LEVELS[tier_idx].tier
    with bc2:
        max_concurrent = st.slider("并行文档数", 1, 10, 3, key="batch_concurrent",
                                   help="同时处理的文档数，建议 3-5")
    with bc3:
        do_cite = st.checkbox("同时插入引用", value=False, key="batch_do_cite")

    bc4, bc5 = st.columns(2)
    with bc4:
        do_arxiv = st.checkbox("arXiv 打包", value=False, key="batch_arxiv",
                               help="润色完成后自动生成 .bbl、清理不兼容包、打包 .tar.gz")
    with bc5:
        do_flatten = st.checkbox("展开为单文件", value=True, key="batch_flatten",
                                 help="将 \\input/\\include 展开为单个 .tex 文件（arXiv 推荐）",
                                 disabled=not do_arxiv)

    model = st.session_state.get("selected_model", "deepseek/deepseek-chat")
    provider = st.session_state.get("selected_provider", "自定义中转站")
    st.caption(f"🤖 模型: **{model.split('/')[-1]}** | 平台: **{provider}**")

    # =====================================================================
    # Step 3: Run
    # =====================================================================
    st.divider()
    st.subheader("🚀 执行批量处理")

    batch = get_batch(BATCH_JOB_ID)
    is_running = batch is not None and not batch.is_done

    run_col, cancel_col = st.columns(2)
    with run_col:
        if st.button(
            "⏳ 处理中..." if is_running else f"🚀 开始处理 {len(projects)} 篇论文",
            type="primary", key="btn_batch_run",
            disabled=is_running,
        ):
            config = {
                "model": model,
                "provider": provider,
                "tier": tier,
                "polish": True,
                "cite": do_cite,
                "max_citations": 5,
                "arxiv_package": do_arxiv,
                "flatten": do_flatten,
                "sanitize": do_arxiv,
                "auto_bbl": do_arxiv,
            }
            submit_batch(BATCH_JOB_ID, [Path(p) for p in projects], config, max_concurrent)
            st.rerun()

    with cancel_col:
        if is_running:
            if st.button("⏹️ 取消批量处理", key="btn_batch_cancel"):
                cancel_batch(BATCH_JOB_ID)
                st.rerun()

    # =====================================================================
    # Step 4: Progress dashboard
    # =====================================================================
    batch = get_batch(BATCH_JOB_ID)
    if batch and batch.docs:
        st.divider()
        st.subheader("📊 处理进度")

        overall = st.progress(batch.progress, text=(
            f"总进度: {batch.completed_count}/{batch.total} 完成"
            f"{'  |  ' + str(batch.failed_count) + ' 失败' if batch.failed_count else ''}"
            f"  |  耗时 {batch.elapsed:.0f}s"
        ))

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("总文档", batch.total)
        m2.metric("已完成", batch.completed_count)
        m3.metric("失败", batch.failed_count)
        m4.metric("耗时", f"{batch.elapsed:.0f}s")

        _status_icons = {
            DocStatus.QUEUED: "⏳",
            DocStatus.PARSING: "📄",
            DocStatus.POLISHING: "✨",
            DocStatus.CITING: "📚",
            DocStatus.EXPORTING: "📦",
            DocStatus.PACKAGING: "🚀",
            DocStatus.COMPLETED: "✅",
            DocStatus.FAILED: "❌",
        }

        for doc_id, doc_task in batch.docs.items():
            icon = _status_icons.get(doc_task.status, "❓")
            name = doc_task.source_path.name
            with st.container():
                dc1, dc2, dc3 = st.columns([3, 1, 1])
                with dc1:
                    st.progress(doc_task.progress, text=f"{icon} **{name}** — {doc_task.message}")
                with dc2:
                    if doc_task.sections_count:
                        st.caption(f"📄 {doc_task.sections_count} 节 | ✨ {doc_task.polished_count} 润色")
                with dc3:
                    if doc_task.elapsed > 0:
                        st.caption(f"⏱️ {doc_task.elapsed:.0f}s")
                    if doc_task.error:
                        st.error(doc_task.error)

        if not batch.is_done:
            time.sleep(2)
            st.rerun()
        else:
            st.success(
                f"🎉 批量处理完成！{batch.completed_count}/{batch.total} 成功"
                f"{'，' + str(batch.failed_count) + ' 失败' if batch.failed_count else ''}"
                f"，总耗时 {batch.elapsed:.0f}s"
            )

            # Download all results
            import io
            buf = io.BytesIO()
            result_count = 0
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for doc_task in batch.docs.values():
                    if doc_task.result_path and doc_task.result_path.exists():
                        for fp in sorted(doc_task.source_path.rglob("*")):
                            if fp.is_file():
                                arcname = f"{doc_task.source_path.name}/{fp.relative_to(doc_task.source_path)}"
                                zf.write(fp, arcname)
                        result_count += 1
            buf.seek(0)
            if result_count:
                st.download_button(
                    f"⬇️ 下载全部结果 ({result_count} 篇)",
                    data=buf,
                    file_name="paperagent_batch_results.zip",
                    mime="application/zip",
                    key="dl_batch_zip",
                )

            archives = [d for d in batch.docs.values() if d.archive_path and d.archive_path.exists()]
            if archives:
                st.markdown("---")
                st.markdown(f"**🚀 arXiv 提交包 ({len(archives)} 篇)**")
                abuf = io.BytesIO()
                with zipfile.ZipFile(abuf, "w", zipfile.ZIP_DEFLATED) as azf:
                    for dt in archives:
                        azf.write(dt.archive_path, dt.archive_path.name)
                abuf.seek(0)
                st.download_button(
                    f"⬇️ 下载全部 arXiv 包 ({len(archives)} 篇)",
                    data=abuf,
                    file_name="arxiv_packages_batch.zip",
                    mime="application/zip",
                    key="dl_batch_arxiv_zip",
                )

            if st.button("🗑️ 清除批次记录", key="btn_batch_clear"):
                clear_batch(BATCH_JOB_ID)
                st.rerun()

# --- Navigation ---
st.divider()
st.page_link("app.py", label="← 返回主页", icon="🏠")
