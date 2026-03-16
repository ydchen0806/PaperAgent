"""Page 1: 项目导入 — 从 ZIP、Overleaf 等方式加载 LaTeX 项目。"""

import streamlit as st
from pathlib import Path

st.set_page_config(page_title="导入项目 - PaperAgent", page_icon="📁", layout="wide")
st.title("📁 导入项目")

st.info(
    "**功能说明：** 将你的 LaTeX 论文项目导入 PaperAgent。支持以下方式：\n"
    "- **本地 ZIP**：直接上传包含 `.tex` 文件的压缩包\n"
    "- **Overleaf Cookie**：通过浏览器 Cookie 下载 Overleaf 项目\n"
    "- **Overleaf URL**：粘贴项目链接 + Cookie 下载\n"
    "- **Overleaf Git**：通过 Git 克隆 Overleaf 项目（支持后续推送）\n\n"
    "导入后系统会自动识别主文档（`\\documentclass` 所在文件），如有多个 `.tex` 文件会让你手动确认。",
    icon="💡",
)


def _on_project_loaded(project_dir: Path):
    """Common handler after a project is loaded."""
    from core.project_loader import rank_tex_candidates
    from core.latex_parser import parse_tex_file

    st.session_state.project_dir = project_dir

    ranked = rank_tex_candidates(project_dir)
    if not ranked:
        st.error("项目中未找到任何 .tex 文件！")
        return

    if len(ranked) == 1:
        chosen = ranked[0][0]
        st.session_state.main_tex_path = chosen
        st.session_state.doc_structure = parse_tex_file(chosen)
        st.success(f"项目加载成功！主文档: `{chosen.name}`")
        st.balloons()
        return

    st.session_state._tex_candidates = ranked
    st.info(f"检测到 {len(ranked)} 个 .tex 文件，请确认主文档。")


def _show_tex_selector():
    """Render the main-tex selector when multiple candidates exist."""
    ranked = st.session_state.get("_tex_candidates")
    if not ranked:
        return

    project_dir = Path(st.session_state.project_dir)

    st.markdown("#### 📄 选择主文档")
    st.caption("系统已按可能性排序，推荐选择排名第一的文件。")

    display_items = []
    for path, score, reason in ranked:
        rel = str(path.relative_to(project_dir))
        tag = ""
        if score >= 70:
            tag = " ⭐ 推荐"
        elif score >= 40:
            tag = " 👍 可能"
        display_items.append(f"{rel}{tag}  ({reason})")

    selected_idx = st.selectbox(
        "主 .tex 文件",
        range(len(ranked)),
        format_func=lambda i: display_items[i],
        key="tex_selector",
    )

    if st.button("✅ 确认选择", key="btn_confirm_tex", type="primary"):
        from core.latex_parser import parse_tex_file
        chosen = ranked[selected_idx][0]
        st.session_state.main_tex_path = chosen
        st.session_state.doc_structure = parse_tex_file(chosen)
        del st.session_state._tex_candidates
        st.success(f"主文档已设为: `{chosen.name}`")
        st.balloons()
        st.rerun()


tab_zip, tab_cookie, tab_url, tab_git = st.tabs([
    "📦 本地 ZIP 上传",
    "🍪 Overleaf Cookie",
    "🔗 Overleaf URL",
    "🔀 Overleaf Git",
])

# --- Tab 1: Local ZIP ---
with tab_zip:
    st.markdown("上传包含 LaTeX 项目的 `.zip` 压缩包。")
    uploaded = st.file_uploader("选择 ZIP 文件", type=["zip"], key="zip_upload")
    if uploaded and st.button("📥 加载项目", key="btn_zip"):
        with st.spinner("正在解压项目..."):
            from core.project_loader import load_from_zip
            project_dir = load_from_zip(uploaded.getvalue(), uploaded.name)
            _on_project_loaded(project_dir)

# --- Tab 2: Overleaf Cookie ---
with tab_cookie:
    st.markdown(
        "通过 Overleaf 会话 Cookie 下载项目。\n\n"
        "**如何获取 Cookie：**\n"
        "1. 在浏览器中登录 Overleaf\n"
        "2. 按 F12 打开开发者工具 → Application → Cookies\n"
        "3. 复制 `overleaf_session2` 的值"
    )
    col1, col2 = st.columns(2)
    with col1:
        project_id = st.text_input("项目 ID", placeholder="如 65a1b2c3d4e5f6...", key="ol_pid")
    with col2:
        cookie = st.text_input("Session Cookie", type="password", key="ol_cookie")
    host = st.text_input("Overleaf 地址", value="https://www.overleaf.com", key="ol_host")

    if st.button("📥 从 Overleaf 下载", key="btn_cookie"):
        if not project_id or not cookie:
            st.error("请同时填写项目 ID 和 Session Cookie。")
        else:
            with st.spinner("正在从 Overleaf 下载..."):
                try:
                    from core.project_loader import load_from_overleaf_cookie
                    project_dir = load_from_overleaf_cookie(project_id, cookie, host)
                    _on_project_loaded(project_dir)
                except Exception as e:
                    st.error(f"下载失败: {e}")

# --- Tab 3: Overleaf URL ---
with tab_url:
    st.markdown(
        "粘贴 Overleaf 项目链接（如 `https://www.overleaf.com/project/abc123`）。\n\n"
        "仍需要 Session Cookie 进行身份验证。"
    )
    url = st.text_input("Overleaf 项目 URL", placeholder="https://www.overleaf.com/project/...", key="ol_url")
    cookie_url = st.text_input("Session Cookie", type="password", key="ol_cookie_url")
    host_url = st.text_input("Overleaf 地址", value="https://www.overleaf.com", key="ol_host_url")

    if st.button("📥 从 URL 下载", key="btn_url"):
        if not url or not cookie_url:
            st.error("请同时填写 URL 和 Session Cookie。")
        else:
            with st.spinner("正在从 Overleaf 下载..."):
                try:
                    from core.project_loader import load_from_overleaf_url
                    project_dir = load_from_overleaf_url(url, cookie_url, host_url)
                    _on_project_loaded(project_dir)
                except Exception as e:
                    st.error(f"下载失败: {e}")

# --- Tab 4: Overleaf Git ---
with tab_git:
    st.markdown(
        "通过 Overleaf 的 Git 集成克隆项目。\n\n"
        "**Git URL 格式：** `https://git.overleaf.com/<project_id>`\n\n"
        "**Token：** 你的 Overleaf 密码或 Git 认证令牌。\n\n"
        "此方式支持后续将润色结果推送回 Overleaf。"
    )
    git_url = st.text_input("Git URL", placeholder="https://git.overleaf.com/abc123", key="ol_git_url")
    git_token = st.text_input("Git Token / 密码", type="password", key="ol_git_token")
    git_name = st.text_input("项目名称（可选）", key="ol_git_name")

    if st.button("📥 克隆项目", key="btn_git"):
        if not git_url:
            st.error("请填写 Git URL。")
        else:
            with st.spinner("正在克隆项目..."):
                try:
                    from core.project_loader import load_from_overleaf_git
                    project_dir = load_from_overleaf_git(
                        git_url, git_token or None, git_name or None
                    )
                    _on_project_loaded(project_dir)
                except Exception as e:
                    st.error(f"克隆失败: {e}")

# --- Show tex selector if multiple candidates ---
if st.session_state.get("_tex_candidates"):
    st.divider()
    _show_tex_selector()

# --- Show current project status ---
st.divider()
if st.session_state.get("doc_structure"):
    st.success("✅ 项目已加载，主文档已确认！")
    st.page_link("pages/2_analysis.py", label="下一步: 文档分析 →", icon="📊")
elif st.session_state.get("project_dir"):
    st.warning("项目已导入，请在上方选择主文档。")
else:
    st.info("尚未加载项目，请使用上方任一方式导入 LaTeX 项目。")
