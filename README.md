# PaperAgent

AI 驱动的学术论文全流程处理工具 — 文字润色 / 图表重绘 / 智能引用插入 / BibTeX 规范化 / arXiv 一键提交。

---

## 快速启动

```bash
# 1. 安装依赖（首次使用）
cd paperagent
pip install -r requirements.txt

# 2. 启动 Web 界面
streamlit run app.py --server.port 8501 --server.address 0.0.0.0
```

启动后浏览器打开：

- 本机访问：`http://localhost:8501`
- 局域网/远程访问：`http://<服务器IP>:8501`

> 如果端口 8501 被占用，换一个端口即可，例如 `--server.port 8502`。

---

## 三步上手

1. **获取 API Key** — 在左侧「快速配置」下拉框选择平台（推荐 DeepSeek，最便宜），注册获取 Key 后粘贴到输入框
2. **导入论文** — 进入「导入项目」页面，上传 LaTeX ZIP 或从 Overleaf 拉取
3. **一键润色** — 进入「文字润色」页面，选择润色等级（1-4 区），点击「Polish All Sections」

---

## 功能总览

### 1. 项目导入

| 导入方式 | 说明 |
|---------|------|
| 本地 ZIP | 直接上传包含 .tex 文件的 ZIP 压缩包 |
| Overleaf Cookie | 粘贴浏览器 session cookie + 项目 ID，自动下载 |
| Overleaf URL | 粘贴项目链接 + cookie，自动提取 ID 并下载 |
| Overleaf Git | 粘贴 Git URL + token，执行 git clone |

### 2. 文档分析

- 自动解析 LaTeX 文档结构（section / subsection / subsubsection）
- 统计图表数量、表格数量、引用数量、正文字数（排除注释）
- 检测 .bib 文件中的缺失引用和未使用条目
- 预览每个 figure 和 table 的内容
- **关键词提取**：若文档未含关键词，AI 自动从标题 + 摘要提取，可编辑后一键插入文档

### 3. 文字润色（按期刊分区分级）

| 等级 | 目标期刊 | 策略 |
|------|---------|------|
| **1 区** | Nature / Science / Cell | 深度重写，学术措辞极致打磨，逻辑链重构 |
| **2 区** | 高水平 SCI (IF > 5) | 显著改写，提升学术性和流畅度，优化段落结构 |
| **3 区** | 中等 SCI (IF 2-5) | 中等润色，修正语法错误，提升表达清晰度 |
| **4 区** | 普通期刊 / 会议 | 轻度润色，修正语法和拼写，保持原文风格 |

- 支持一键润色全文或逐段润色（高并发异步执行）
- 每段提供左右 Diff 对比（红色删除 / 绿色新增）
- 可逐段接受或拒绝修改

### 4. 图表重绘

- **数据图**：AI 生成 matplotlib / seaborn 代码，沙箱执行输出 PDF/PNG
- **方法论图**：通过 PaperBanana API 生成（需 Gemini Key），或降级为 LLM 生成 TikZ 代码
- 自动为当前论文方法生成图表提示词
- 支持本地图片上传并自动重命名
- 支持分析现有图表质量并重新生成

### 5. 智能引用插入

- **手动输入 BibTeX**：粘贴多条 BibTeX，自动解析
- **搜索学术文献**：通过 Semantic Scholar API 按作者名或关键词搜索，勾选添加
- **引用记忆库**：常用文献自动记忆，支持一键清除
- **强制插入**：指定文献强制写入指定位置，不受最大插入数限制
- **AI 智能插入**：
  - 设置最大插入数量（滑块控制）
  - 选择插入范围：全文最佳位置 / 指定 Section
  - 预览插入计划：查看 AI 决定在哪里插入及原因
  - 一键执行：精准在 `.tex` 中插入 `\cite{}`，自动追加到 `.bib` 文件
  - 智能匹配 `\bibitem` 插入位置（按引用出现顺序）
  - 自动检测并匹配现有 `\bibitem` 作者名格式（全名 / 缩写）

### 6. BibTeX 规范化

- 自动修正会议/期刊全称与缩写不一致
- 清除 co-first / oral / 通讯作者标记符号（`†`, `*`, `‡` 等）
- 修正 entry type（如 arXiv 预印本误标为 `@article`）
- 统一作者格式（`First Last` ↔ `Last, First`）
- 应用来源：`.bib` 文件 / 记忆库 / 当前待插入文献均支持

### 7. 表格优化

- 自动将 `\hline` 风格转为 booktabs（`\toprule` / `\midrule` / `\bottomrule`）
- 对齐数字列，加粗最优结果
- 从数据描述生成新表格

### 8. 导出

- 一键应用所有润色修改，直接覆盖原始 `.tex` 文件（保留原文件名）
- 选择性下载：修改后的 `.tex`、规范化后的 `.bib`、新生成的图片
- 下载整个项目为 ZIP（含所有修改）
- Git push 回 Overleaf（如果是 Git 方式导入）
- 生成完整 Diff 报告

### 9. arXiv / 预印本提交

- **元数据自动提取**：从 `.tex` 文件提取标题、摘要、作者、关键词
- **结构化作者信息**：支持多种 LaTeX 格式自动解析（见下方兼容格式）
- **分类推荐**：AI 推荐最合适的 arXiv 分类（cs.CV / cs.CL / cs.LG 等）
- **预检清单**：字数统计、图表质量、引用完整性、关键词检查
- **`.bbl` 生成**：自动执行 LaTeX 编译生成参考文献文件
- **提交包打包**：自动清理不必要文件，打包为 arXiv 要求的格式
- **自动化浏览器提交**（Playwright）：自动登录并上传（实验性功能）

#### 作者信息兼容格式

| 格式 | 典型期刊/模板 | 示例 |
|------|-------------|------|
| **IEEE** | IEEE Trans/CVPR/ICCV | `\IEEEauthorblockN{...}` + `\IEEEauthorblockA{...}` |
| **Elsevier** | Elsevier 系列期刊 | `\author[1]{Name}` + `\affiliation[1]{organization=...}` |
| **authblk** | 通用多单位 | `\author[1]{Name}` + `\affil[1]{...}` |
| **ACM** | ACM MM/SIGIR/WWW | `\author{Name}` + `\affiliation{\institution{...}}` |
| **LNCS/Springer** | ECCV/MICCAI | `\author{Name \inst{1}}` + `\institute{...}` |
| **Standard** | 通用 LaTeX | `\author{Name1 \and Name2}` + `\thanks{...}` |

### 10. 批处理

- 同时处理多篇论文（上传多个 ZIP）
- 并发润色，进度实时显示
- 批量导出结果

---

## 支持的 AI 模型（2026.03 更新）

### 官方直连

| Provider | 模型 |
|----------|------|
| OpenAI | gpt-4.1, gpt-4.1-mini, gpt-4.1-nano, gpt-4o, gpt-4o-mini, o3-mini |
| Anthropic | claude-opus-4-6, claude-sonnet-4-6, claude-sonnet-4, claude-3.5-sonnet, claude-3.5-haiku |
| Google | gemini-2.5-flash, gemini-2.5-pro, gemini-2.0-flash |
| DeepSeek | deepseek-chat (V3.2), deepseek-reasoner |
| Qwen（通义千问） | qwen3-max, qwen3-plus, qwen-turbo-latest, qwen-max |

### 聚合平台 / 中转站

| 平台 | 支持模型 | Base URL |
|------|---------|----------|
| OpenRouter | GPT / Claude / Gemini / DeepSeek 等 60+ | `https://openrouter.ai/api/v1` |
| SiliconFlow 硅基流动 | DeepSeek / Qwen / GLM-4 / Llama 等 200+ | `https://api.siliconflow.cn/v1` |
| 自定义中转站 | 取决于中转站 | 用户自定义 |

侧边栏支持输入自定义模型名（任意 LiteLLM 支持的标识），例如 `openai/gpt-4.1`。

---

## API Key 获取指南

### 最便宜：国产模型官方

| 平台 | 免费额度 | 价格 | 支付 | 注册链接 |
|------|---------|------|------|---------|
| **DeepSeek** | 500 万 tokens | ¥1/百万 tokens | 支付宝 | [platform.deepseek.com](https://platform.deepseek.com/api_keys) |
| **通义千问 百炼** | 有免费额度 | 极低 | 支付宝 | [bailian.console.aliyun.com](https://bailian.console.aliyun.com/#/api-key) |

### 多模型聚合：一个 Key 用所有模型

| 平台 | 免费额度 | 特点 | 支付 | 注册链接 |
|------|---------|------|------|---------|
| **SiliconFlow 硅基流动** | 注册送额度，9B 以下永久免费 | 200+ 模型 | 微信/支付宝 | [cloud.siliconflow.cn](https://cloud.siliconflow.cn/account/ak) |
| **OpenRouter** | 10K tokens | 60+ 模型，含 GPT/Claude | 支付宝，$5 起 | [openrouter.ai/keys](https://openrouter.ai/keys) |

### 中转站：用人民币访问 GPT / Claude

| 中转站 | Base URL | 特点 | 注册链接 |
|--------|----------|------|---------|
| **API易** | `https://api.apiyi.com/v1` | 1:7 汇率，注册送 $0.1 | [apiyi.com](https://apiyi.com) |
| **OpenAI-HK** | `https://api.openai-hk.com/v1` | 老牌中转，按官方折扣 | [openai-hk.com](https://www.openai-hk.com) |

### 官方直连（需科学上网 + 国际信用卡）

| Provider | 注册链接 |
|----------|---------|
| OpenAI | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| Anthropic | [console.anthropic.com](https://console.anthropic.com/settings/keys) |
| Google | [aistudio.google.com](https://aistudio.google.com/app/apikey) |

---

## 项目结构

```
paperagent/
├── app.py                       # Streamlit 主入口
├── requirements.txt
├── config/
│   └── settings.py              # 全局配置（模型列表、润色等级、中转站预设）
├── core/
│   ├── latex_parser.py          # LaTeX 文档解析（支持 \input / \include 递归）
│   ├── project_loader.py        # 项目加载（ZIP / Overleaf）
│   ├── llm_router.py            # LLM 统一路由（LiteLLM + 自定义 base URL）
│   ├── diff_generator.py        # Diff 对比生成
│   ├── arxiv_tools.py           # arXiv 提交工具（元数据提取、打包、提交）
│   ├── bib_normalizer.py        # BibTeX 规范化
│   ├── background.py            # 后台任务异步执行
│   ├── batch_engine.py          # 批处理引擎
│   ├── persistence.py           # 用户偏好 + 引用记忆库持久化
│   ├── rate_limiter.py          # Token 桶限流（防止 API 超速）
│   ├── pdf_preview.py           # PDF 预览生成
│   └── page_utils.py            # UI 公共组件
├── agents/
│   ├── polish_agent.py          # 文字润色 Agent（4 级分区）
│   ├── figure_agent.py          # 图表分析 + 重绘 Agent
│   ├── table_agent.py           # 表格优化 Agent
│   ├── bib_agent.py             # 参考文献检查 Agent
│   ├── citation_agent.py        # 智能引用插入 Agent
│   ├── checklist_agent.py       # 提交前预检（关键词、图表、引用质量）
│   ├── cite_quality_agent.py    # 引用质量评估
│   ├── journal_agent.py         # 期刊推荐 Agent
│   └── scholar_search.py        # Semantic Scholar 文献搜索
├── figures/
│   ├── matplotlib_gen.py        # matplotlib 数据图生成
│   └── paperbanana_gen.py       # PaperBanana 方法论图生成
└── pages/
    ├── 1_project_import.py      # 项目导入
    ├── 2_analysis.py            # 文档分析 + 关键词提取
    ├── 3_polish.py              # 文字润色
    ├── 4_figures.py             # 图表重绘
    ├── 5_export.py              # 导出结果（选择性下载 / 覆盖源文件）
    ├── 6_citations.py           # 引用管理 + BibTeX 规范化
    ├── 7_arxiv.py               # arXiv / 预印本提交
    └── 8_batch.py               # 批处理
```

---

## 常见问题

**Q: 服务启动时报 `Port 8501 is not available`？**

```bash
# 查找并杀掉占用进程
fuser -k 8501/tcp
# 重新启动
streamlit run app.py --server.port 8501 --server.address 0.0.0.0
```

**Q: 插入引用后编译报 `Misplaced alignment tab character &`？**

会议名中含有 `&`（如 `Big Data & AI`）未被转义。PaperAgent 会自动转义为 `\&`，如仍有问题请确保使用最新版本。

**Q: Overleaf 导入失败？**

Cookie 可能已过期。在浏览器中登录 Overleaf 后，打开开发者工具 → Application → Cookies → 复制 `overleaf_session2` 的值重新粘贴。

**Q: arXiv 自动提交失败？**

自动提交功能依赖 Playwright 浏览器自动化（实验性），建议使用「打包下载」功能后手动上传到 arXiv。

---

## License

MIT License
