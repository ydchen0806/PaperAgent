"""Page 4: 图表重绘 — 分析、上传替换、智能重绘论文图表。"""

import time
import shutil
import streamlit as st
from pathlib import Path

st.set_page_config(page_title="图表重绘 - PaperAgent", page_icon="🎨", layout="wide")

st.markdown("""
<style>
.fig-card {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 1rem 1.2rem;
    margin: 0.5rem 0;
}
.fig-type-data { border-left: 4px solid #3b82f6; }
.fig-type-diagram { border-left: 4px solid #8b5cf6; }
.fig-type-other { border-left: 4px solid #6b7280; }
.tag { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 0.8rem; font-weight: 600; margin-right: 6px; }
.tag-data { background: #dbeafe; color: #1e40af; }
.tag-diagram { background: #ede9fe; color: #5b21b6; }
.tag-sub { background: #f1f5f9; color: #475569; }
.suggestion-item { padding: 4px 0; border-bottom: 1px solid #f1f5f9; }
</style>
""", unsafe_allow_html=True)

st.title("🎨 图表重绘")

st.info(
    "**功能说明：** AI 辅助分析、替换和重新生成论文中的图表。\n"
    "- **深度分析**：AI 识别图表类型（数值图 / 框图），评估质量并给出详细建议\n"
    "  - 数值图：自动估算数据、生成 Matplotlib 绘制代码\n"
    "  - 框图/架构图：自动从论文上下文生成详细 prompt（元素多、文字少）\n"
    "- **上传替换**：拖拽上传本地图片，自动重命名替换原图\n"
    "- **图表重绘**：根据分析结果，使用 Matplotlib 或 TikZ 重新生成\n"
    "- **新建图表**：从零创建数据图或方法论图\n\n"
    "**需要先在侧边栏配置 API Key。**",
    icon="💡",
)

if not st.session_state.get("doc_structure"):
    st.warning("请先导入论文项目。")
    st.page_link("pages/1_project_import.py", label="← 导入项目", icon="📁")
    st.stop()

if not st.session_state.get("api_keys"):
    st.error("⚠️ 尚未配置 API Key，请先在左侧边栏「快速配置」中填写。")
    st.stop()

doc = st.session_state.doc_structure
project_dir = Path(st.session_state.project_dir)

from core.page_utils import inline_model_selector
model, provider = inline_model_selector("figures")

output_dir = project_dir / "generated_figures"

# =====================================================================
# Helper: resolve image path
# =====================================================================
def _resolve_img(img_path_str: str) -> Path | None:
    full = project_dir / img_path_str
    if full.exists():
        return full
    for ext in (".png", ".jpg", ".jpeg", ".pdf", ".PNG", ".JPG", ".JPEG"):
        c = project_dir / (img_path_str + ext)
        if c.exists():
            return c
    return None

# =====================================================================
# Existing figures
# =====================================================================
st.subheader("🖼️ 现有图表")

if not doc.figures:
    st.caption("文档中未检测到图表。")
else:
    for i, fig in enumerate(doc.figures):
        fig_type_tag = ""
        analysis = st.session_state.get(f"fig_analysis_{i}")
        if analysis:
            t = analysis.get("type", "")
            if t == "data_plot":
                fig_type_tag = f'<span class="tag tag-data">📊 数值图</span>'
                if analysis.get("subtype"):
                    fig_type_tag += f'<span class="tag tag-sub">{analysis["subtype"]}</span>'
            elif t == "diagram":
                fig_type_tag = f'<span class="tag tag-diagram">🏗️ 框图/架构图</span>'
                if analysis.get("subtype"):
                    fig_type_tag += f'<span class="tag tag-sub">{analysis["subtype"]}</span>'
            else:
                fig_type_tag = f'<span class="tag tag-sub">{t}</span>'

        exp_label = f"Figure {i+1}: {fig.caption[:60] or fig.label or '未命名'}"
        with st.expander(exp_label):
            if fig_type_tag:
                st.markdown(fig_type_tag, unsafe_allow_html=True)

            st.markdown(f"**标题：** {fig.caption}")
            st.markdown(f"**标签：** `{fig.label}`")
            st.markdown(f"**文件：** `{', '.join(fig.image_paths)}`")

            # --- Show current image ---
            for img_path in fig.image_paths:
                resolved = _resolve_img(img_path)
                if resolved:
                    suffix = resolved.suffix.lower()
                    if suffix in (".png", ".jpg", ".jpeg"):
                        st.image(str(resolved), caption="当前图表", width=450)
                    elif suffix == ".pdf":
                        from core.pdf_preview import pdf_to_png
                        png_path = pdf_to_png(resolved)
                        if png_path:
                            st.image(str(png_path), caption="当前图表 (PDF)", width=450)

            # =============================================================
            # Upload & Replace
            # =============================================================
            st.markdown("---")
            st.markdown("##### 📤 上传替换图片")
            st.caption("拖拽或点击上传本地图片，自动重命名并替换原图文件。")

            uploaded = st.file_uploader(
                f"上传新图片替换 Figure {i+1}",
                type=["png", "jpg", "jpeg", "pdf"],
                key=f"upload_fig_{i}",
                label_visibility="collapsed",
            )

            if uploaded is not None:
                if fig.image_paths:
                    original_path_str = fig.image_paths[0]
                    original_resolved = _resolve_img(original_path_str)

                    if original_resolved:
                        target_path = original_resolved
                    else:
                        up_ext = Path(uploaded.name).suffix
                        target_path = project_dir / (original_path_str + up_ext)

                    target_path.parent.mkdir(parents=True, exist_ok=True)

                    up_ext = Path(uploaded.name).suffix.lower()
                    target_ext = target_path.suffix.lower()
                    if up_ext != target_ext:
                        target_path = target_path.with_suffix(up_ext)

                    if original_resolved and original_resolved.exists():
                        backup = original_resolved.with_suffix(original_resolved.suffix + ".bak")
                        shutil.copy2(str(original_resolved), str(backup))

                    target_path.write_bytes(uploaded.getvalue())

                    st.success(f"已替换图片 → `{target_path.relative_to(project_dir)}`")
                    if original_resolved and original_resolved != target_path and original_resolved.exists():
                        st.caption(f"原文件已备份为 `{backup.name}`")

                    if target_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                        st.image(str(target_path), caption="新上传的图片", width=450)
                else:
                    st.warning("此 figure 环境中未检测到 \\includegraphics 路径。")

            # =============================================================
            # Deep Analysis
            # =============================================================
            st.markdown("---")
            st.markdown("##### 🔍 AI 深度分析")

            from core.background import submit_task, get_task, clear_task, TaskStatus

            _task_id = f"fig_deep_{i}"
            _bg = get_task(_task_id)
            _running = bool(_bg and _bg.status == TaskStatus.RUNNING)

            if st.button(
                "⏳ 分析中..." if _running else "🔍 深度分析",
                key=f"btn_deep_{i}",
                disabled=_running,
            ):
                from agents.figure_agent import analyze_figure_deep
                submit_task(
                    _task_id, analyze_figure_deep,
                    args=(fig,),
                    kwargs={"doc": doc, "model": model, "provider": provider},
                )
                st.rerun()

            _bg = get_task(_task_id)
            if _bg:
                if _bg.status == TaskStatus.RUNNING:
                    st.progress(_bg.progress, text=f"AI 深度分析中... {_bg.elapsed:.0f}s")
                    time.sleep(2)
                    st.rerun()
                elif _bg.status == TaskStatus.COMPLETED:
                    st.session_state[f"fig_analysis_{i}"] = _bg.result
                    clear_task(_task_id)
                    st.rerun()
                elif _bg.status == TaskStatus.FAILED:
                    st.error(f"分析失败: {_bg.error}")
                    clear_task(_task_id)

            # --- Display analysis results ---
            if analysis:
                fig_t = analysis.get("type", "unknown")
                fig_st = analysis.get("subtype", "")

                st.markdown(f"**类型：** {fig_t}" + (f" / {fig_st}" if fig_st else ""))

                if analysis.get("assessment"):
                    st.markdown("**质量评估：**")
                    st.markdown(
                        f'<div class="fig-card fig-type-{"data" if fig_t == "data_plot" else "diagram" if fig_t == "diagram" else "other"}">'
                        f'{analysis["assessment"]}</div>',
                        unsafe_allow_html=True,
                    )

                if analysis.get("suggestions"):
                    st.markdown("**改进建议：**")
                    for line in analysis["suggestions"].split("\n"):
                        line = line.strip()
                        if line and (line.startswith("-") or line.startswith("•") or line.startswith("*")):
                            st.markdown(f"  {line}")
                        elif line:
                            st.markdown(f"  - {line}")

                if analysis.get("description"):
                    with st.expander("📝 详细描述（可用于重绘）"):
                        st.text_area(
                            "Description", analysis["description"], height=120,
                            key=f"desc_{i}", disabled=True, label_visibility="collapsed",
                        )

                # --- Type-specific actions ---
                st.markdown("---")

                if fig_t == "data_plot":
                    st.markdown("##### 📊 数值图专属操作")

                    if analysis.get("data_estimate") and analysis["data_estimate"].strip().upper() != "N/A":
                        st.markdown("**AI 估算的数据值：**")
                        st.code(analysis["data_estimate"], language="markdown")

                    col_code, col_regen = st.columns(2)
                    with col_code:
                        if st.button("🧮 生成 Matplotlib 代码", key=f"btn_gen_code_{i}"):
                            from agents.figure_agent import generate_numeric_figure_code
                            from figures.matplotlib_gen import _clean_code
                            _p = st.progress(0, text="AI 正在生成绘图代码...")
                            t0 = time.time()
                            _p.progress(20, text="分析数据并生成代码...")
                            try:
                                raw_code = generate_numeric_figure_code(
                                    analysis, fig, doc, model, provider
                                )
                                code = _clean_code(raw_code)
                                elapsed = time.time() - t0
                                _p.progress(100, text=f"代码生成完成！耗时 {elapsed:.1f}s")
                                st.session_state[f"fig_code_{i}"] = code
                                st.rerun()
                            except Exception as exc:
                                _p.empty()
                                st.error(f"代码生成失败: {exc}")

                    code = st.session_state.get(f"fig_code_{i}", "")
                    if code:
                        st.markdown("**生成的 Matplotlib 代码：**")
                        edited_code = st.text_area(
                            "编辑代码", code, height=300,
                            key=f"code_edit_{i}", label_visibility="collapsed",
                        )

                        if st.button("▶️ 执行代码生成图表", key=f"btn_exec_code_{i}", type="primary"):
                            from figures.matplotlib_gen import execute_figure_code
                            out_path = output_dir / f"{fig.label or f'fig_{i}'}_regen.pdf"
                            _pe = st.progress(0, text="正在执行代码...")
                            _pe.progress(50, text="Matplotlib 渲染中...")
                            success, error = execute_figure_code(edited_code, out_path)
                            if success:
                                _pe.progress(100, text="生成成功！")
                                st.session_state.generated_figures[fig.label or f"fig_{i}"] = str(out_path)
                                png_out = out_path.with_suffix(".png")
                                if png_out.exists():
                                    st.image(str(png_out), caption="重绘结果", width=500)
                                elif out_path.exists():
                                    st.success(f"图表已保存: `{out_path.name}`")
                            else:
                                _pe.empty()
                                st.error(f"执行失败: {error}")

                    with col_regen:
                        if st.button("🔄 一键重绘数值图", key=f"btn_regen_data_{i}"):
                            from figures.matplotlib_gen import generate_and_execute
                            out_path = output_dir / f"{fig.label or f'fig_{i}'}_regen.pdf"
                            desc = analysis.get("description", fig.caption)
                            data_est = analysis.get("data_estimate", "")
                            full_desc = f"Caption: {fig.caption}\nDetailed: {desc}"
                            if data_est and data_est.strip().upper() != "N/A":
                                full_desc += f"\n\nEstimated data:\n{data_est}"
                            _pr = st.progress(0, text="正在重绘数值图...")
                            t0 = time.time()
                            _pr.progress(15, text="AI 生成代码并执行...")
                            try:
                                success, regen_code, error = generate_and_execute(
                                    description=full_desc,
                                    output_path=out_path,
                                    data_context=data_est if data_est.strip().upper() != "N/A" else "",
                                    model=model, provider=provider,
                                )
                                elapsed = time.time() - t0
                                _pr.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                                if success:
                                    st.session_state.generated_figures[fig.label or f"fig_{i}"] = str(out_path)
                                    st.session_state[f"fig_code_{i}"] = regen_code
                                    if out_path.exists():
                                        st.success("数值图重绘成功！")
                                    st.rerun()
                                else:
                                    st.error(f"重绘失败: {error}")
                            except Exception as exc:
                                _pr.empty()
                                st.error(f"重绘失败: {exc}")

                elif fig_t == "diagram":
                    st.markdown("##### 🏗️ 框图/架构图专属操作")

                    col_prompt, col_regen_d = st.columns(2)
                    with col_prompt:
                        if st.button("🤖 生成详细 Prompt", key=f"btn_diag_prompt_{i}"):
                            from agents.figure_agent import generate_diagram_prompt_from_context
                            _pp = st.progress(0, text="AI 正在从论文提取信息...")
                            t0 = time.time()
                            _pp.progress(25, text="生成详细图表描述...")
                            try:
                                prompt_text = generate_diagram_prompt_from_context(
                                    fig, doc, model, provider
                                )
                                elapsed = time.time() - t0
                                _pp.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                                st.session_state[f"fig_diag_prompt_{i}"] = prompt_text
                                st.rerun()
                            except Exception as exc:
                                _pp.empty()
                                st.error(f"Prompt 生成失败: {exc}")

                    diag_prompt = st.session_state.get(f"fig_diag_prompt_{i}", "")
                    if diag_prompt:
                        st.markdown("**生成的详细 Prompt（元素多、文字少）：**")
                        edited_prompt = st.text_area(
                            "编辑 Prompt", diag_prompt, height=250,
                            key=f"diag_prompt_edit_{i}", label_visibility="collapsed",
                        )

                        diag_method = st.radio(
                            "生成方式",
                            ["自动 (PaperBanana → TikZ)", "仅 TikZ (LLM)"],
                            key=f"diag_method_{i}",
                            horizontal=True,
                        )
                        method_val = "auto" if "自动" in diag_method else "tikz"

                        if st.button("🏗️ 生成框图", key=f"btn_gen_diag_{i}", type="primary"):
                            from figures.paperbanana_gen import generate_diagram
                            out_path = output_dir / f"{fig.label or f'diag_{i}'}.png"
                            gemini_key = st.session_state.api_keys.get("Google", "")
                            _pd = st.progress(0, text="正在生成框图...")
                            t0 = time.time()
                            _pd.progress(15, text="AI 构建图表...")
                            try:
                                success, result, error = generate_diagram(
                                    description=edited_prompt,
                                    output_path=out_path,
                                    method=method_val,
                                    model=model, provider=provider,
                                    gemini_api_key=gemini_key,
                                )
                                elapsed = time.time() - t0
                                _pd.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                                if success:
                                    result_path = Path(result)
                                    if result_path.exists() and result_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                                        st.image(str(result_path), caption="重绘结果", width=500)
                                    else:
                                        st.markdown("**TikZ 代码：**")
                                        st.code(result, language="latex")
                                    st.success("框图生成成功！")
                                else:
                                    st.error(f"生成失败: {error}")
                            except Exception as exc:
                                _pd.empty()
                                st.error(f"生成失败: {exc}")

                    with col_regen_d:
                        if st.button("🔄 一键重绘框图", key=f"btn_regen_diag_{i}"):
                            from agents.figure_agent import regenerate_figure
                            _pr2 = st.progress(0, text="正在重绘框图...")
                            t0 = time.time()
                            _pr2.progress(15, text="AI 生成中...")
                            try:
                                gemini_key = st.session_state.api_keys.get("Google", "")
                                success, result, error = regenerate_figure(
                                    fig, output_dir, analysis=analysis,
                                    model=model, provider=provider,
                                    gemini_api_key=gemini_key,
                                )
                                elapsed = time.time() - t0
                                _pr2.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                                if success:
                                    result_path = Path(result)
                                    if result_path.exists() and result_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                                        st.image(str(result_path), caption="重绘结果", width=500)
                                    else:
                                        st.code(result, language="latex")
                                    st.success("框图重绘成功！")
                                else:
                                    st.error(f"重绘失败: {error}")
                            except Exception as exc:
                                _pr2.empty()
                                st.error(f"重绘失败: {exc}")

                else:
                    if st.button("🔄 重绘", key=f"btn_regen_other_{i}"):
                        from agents.figure_agent import regenerate_figure
                        _po = st.progress(0, text="正在重绘...")
                        t0 = time.time()
                        _po.progress(15)
                        try:
                            gemini_key = st.session_state.api_keys.get("Google", "")
                            success, result, error = regenerate_figure(
                                fig, output_dir, analysis=analysis,
                                model=model, provider=provider,
                                gemini_api_key=gemini_key,
                            )
                            elapsed = time.time() - t0
                            _po.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
                            if success:
                                st.success("重绘成功！")
                            else:
                                st.error(f"重绘失败: {error}")
                        except Exception as exc:
                            _po.empty()
                            st.error(f"重绘失败: {exc}")

st.divider()

# =====================================================================
# New data figure
# =====================================================================
st.subheader("📊 新建数据图")
st.caption("描述你想要的图表，可选粘贴数据，AI 自动生成 Matplotlib 代码并执行。")

fig_desc = st.text_area(
    "图表描述",
    placeholder="例如：柱状图对比 5 种方法在 3 个数据集上的准确率...",
    key="new_fig_desc",
)
fig_data = st.text_area(
    "数据（可选，CSV 或 JSON 格式）",
    placeholder="Method,Dataset1,Dataset2\nOurs,95.2,87.3\nBaseline,91.1,83.5",
    key="new_fig_data",
)
fig_name = st.text_input("输出文件名", value="new_figure.pdf", key="new_fig_name")

if st.button("🎨 生成图表", key="btn_gen_new"):
    if not fig_desc:
        st.error("请填写图表描述。")
    else:
        from figures.matplotlib_gen import generate_and_execute
        out_path = output_dir / fig_name
        _pg = st.progress(0, text="正在生成图表...")
        t0 = time.time()
        _pg.progress(10, text="AI 正在生成 matplotlib 代码...")
        success, code, error = generate_and_execute(
            description=fig_desc,
            output_path=out_path,
            data_context=fig_data,
            model=model,
            provider=provider,
        )
        elapsed = time.time() - t0
        _pg.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
        if success:
            if out_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                st.image(str(out_path), caption=fig_name, width=500)
            st.success(f"图表已保存到 `{out_path}`")
            with st.expander("查看生成的代码"):
                st.code(code, language="python")
        else:
            st.error(f"生成失败: {error}")
            with st.expander("查看失败的代码"):
                st.code(code, language="python")

st.divider()

# =====================================================================
# New methodology diagram
# =====================================================================
st.subheader("🏗️ 新建方法论图")
st.caption(
    "AI 自动从论文中提取方法描述，生成英文 prompt（强调视觉元素多、文字少），"
    "再生成 TikZ 方法论图。也可以手动编写描述。"
)

btn_col_auto, btn_col_clear = st.columns([1, 1])
with btn_col_auto:
    auto_gen_clicked = st.button("🤖 一键从论文生成描述", key="btn_auto_diag_prompt")
with btn_col_clear:
    if st.session_state.get("_auto_diag_prompt") and st.button("🗑️ 清除自动描述", key="btn_clear_diag"):
        st.session_state._auto_diag_prompt = ""
        st.session_state.diag_desc = ""
        st.rerun()

if auto_gen_clicked:
    from figures.paperbanana_gen import auto_generate_prompt
    _pa = st.progress(0, text="正在从论文中提取方法信息...")
    t0 = time.time()
    try:
        _pa.progress(20, text="AI 正在分析论文结构...")
        prompt_text = auto_generate_prompt(doc, model=model, provider=provider)
        elapsed = time.time() - t0
        _pa.progress(100, text=f"描述生成完成！耗时 {elapsed:.1f}s")
        if prompt_text:
            st.session_state._auto_diag_prompt = prompt_text
            st.session_state.diag_desc = prompt_text
            st.rerun()
        else:
            _pa.empty()
            st.warning("未能从论文中提取到足够的方法信息，请手动填写描述。")
    except Exception as exc:
        _pa.empty()
        st.error(f"自动生成描述失败: {exc}")

auto_prompt = st.session_state.get("_auto_diag_prompt", "")
if auto_prompt:
    st.info("✅ 已自动生成英文描述，可直接生成图表，也可在下方编辑修改。")

diag_desc = st.text_area(
    "方法描述（英文）",
    placeholder="例如：The diagram should show an encoder-decoder architecture with a transformer backbone...",
    height=200,
    key="diag_desc",
)
diag_method = st.radio(
    "生成方式",
    ["自动 (PaperBanana → TikZ 回退)", "仅 PaperBanana", "仅 TikZ (LLM)"],
    key="diag_method",
)
diag_name = st.text_input("输出文件名", value="method_diagram.png", key="diag_name")

method_map = {
    "自动 (PaperBanana → TikZ 回退)": "auto",
    "仅 PaperBanana": "paperbanana",
    "仅 TikZ (LLM)": "tikz",
}

if st.button("🏗️ 生成方法论图", key="btn_gen_diag"):
    if not diag_desc:
        st.error("请先点击「一键从论文生成描述」或手动填写方法描述。")
    else:
        from figures.paperbanana_gen import generate_diagram
        out_path = output_dir / diag_name
        gemini_key = st.session_state.api_keys.get("Google", "")
        _pd = st.progress(0, text="正在生成方法论图...")
        t0 = time.time()
        _pd.progress(10, text="AI 正在构建图表...")
        try:
            success, result, error = generate_diagram(
                description=diag_desc,
                output_path=out_path,
                method=method_map[diag_method],
                model=model,
                provider=provider,
                gemini_api_key=gemini_key,
            )
            elapsed = time.time() - t0
            _pd.progress(100, text=f"完成！耗时 {elapsed:.1f}s")
            if success:
                result_path = Path(result)
                if result_path.exists() and result_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                    st.image(str(result_path), caption=diag_name, width=500)
                else:
                    st.markdown("**生成的 TikZ 代码：**")
                    st.code(result, language="latex")
                st.success("方法论图生成成功！")
            else:
                st.error(f"生成失败: {error}")
        except Exception as exc:
            _pd.empty()
            st.error(f"生成失败: {exc}")

# --- Navigation ---
st.divider()
col_l, col_r = st.columns(2)
with col_l:
    st.page_link("pages/3_polish.py", label="← 文本润色", icon="✨")
with col_r:
    st.page_link("pages/6_citations.py", label="引用管理 →", icon="📚")
