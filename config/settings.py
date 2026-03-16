"""Global configuration for PaperAgent."""

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Provider definitions
# ---------------------------------------------------------------------------

AVAILABLE_MODELS = {
    "OpenAI": [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-4.1-nano",
        "o3-mini",
    ],
    "Anthropic": [
        "claude-opus-4-6",
        "claude-sonnet-4-6",
        "claude-sonnet-4-20250514",
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
    ],
    "Google": [
        "gemini/gemini-2.5-flash",
        "gemini/gemini-2.5-pro",
        "gemini/gemini-2.0-flash",
    ],
    "DeepSeek": [
        "deepseek/deepseek-chat",
        "deepseek/deepseek-reasoner",
    ],
    "Qwen (通义千问)": [
        "openai/qwen3-max",
        "openai/qwen3-plus",
        "openai/qwen-turbo-latest",
        "openai/qwen-max",
    ],
    # --- 国内中转 / 聚合平台 (OpenAI-compatible) ---
    "OpenRouter": [
        "openai/openai/gpt-4.1",
        "openai/openai/gpt-4.1-mini",
        "openai/anthropic/claude-sonnet-4.6",
        "openai/google/gemini-2.5-flash",
        "openai/deepseek/deepseek-chat-v3-0324",
    ],
    "SiliconFlow (硅基流动)": [
        # DeepSeek
        "openai/deepseek-ai/DeepSeek-V3.2",
        "openai/deepseek-ai/DeepSeek-V3.1-Terminus",
        "openai/deepseek-ai/DeepSeek-V3",
        "openai/deepseek-ai/DeepSeek-R1",
        "openai/deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
        "openai/deepseek-ai/DeepSeek-V2.5",
        # Qwen3.5 / Qwen3
        "openai/Qwen/Qwen3.5-397B-A17B",
        "openai/Qwen/Qwen3.5-122B-A10B",
        "openai/Qwen/Qwen3.5-27B",
        "openai/Qwen/Qwen3-235B-A22B-Instruct-2507",
        "openai/Qwen/Qwen3-32B",
        "openai/Qwen/Qwen3-14B",
        "openai/Qwen/Qwen3-8B",
        "openai/Qwen/Qwen3-Coder-480B-A35B-Instruct",
        "openai/Qwen/QwQ-32B",
        # Qwen2.5
        "openai/Qwen/Qwen2.5-72B-Instruct",
        "openai/Qwen/Qwen2.5-32B-Instruct",
        "openai/Qwen/Qwen2.5-Coder-32B-Instruct",
        # GLM
        "openai/Pro/zai-org/GLM-5",
        "openai/Pro/zai-org/GLM-4.7",
        "openai/zai-org/GLM-4.6",
        "openai/THUDM/GLM-4-32B-0414",
        "openai/THUDM/glm-4-9b-chat",
        # Kimi / MiniMax
        "openai/Pro/moonshotai/Kimi-K2.5",
        "openai/Pro/MiniMaxAI/MiniMax-M2.5",
        # 免费模型
        "openai/Qwen/Qwen2-7B-Instruct",
        "openai/internlm/internlm2_5-7b-chat",
        "openai/mistralai/Mistral-7B-Instruct-v0.2",
    ],
    "自定义中转站": [
        "openai/gpt-4o",
        "openai/gpt-4.1",
        "openai/claude-sonnet-4.6",
        "openai/deepseek-chat",
    ],
}

PROVIDER_ENV_KEYS = {
    "OpenAI": "OPENAI_API_KEY",
    "Anthropic": "ANTHROPIC_API_KEY",
    "Google": "GEMINI_API_KEY",
    "DeepSeek": "DEEPSEEK_API_KEY",
    "Qwen (通义千问)": "DASHSCOPE_API_KEY",
    "OpenRouter": "OPENROUTER_API_KEY",
    "SiliconFlow (硅基流动)": "SILICONFLOW_API_KEY",
    "自定义中转站": "CUSTOM_PROXY_API_KEY",
}

PROVIDER_BASE_URLS = {
    "DeepSeek": "https://api.deepseek.com",
    "Qwen (通义千问)": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "SiliconFlow (硅基流动)": "https://api.siliconflow.cn/v1",
    # "自定义中转站" is set dynamically by the user in the UI
}

# Providers whose base URL can be overridden by the user in the sidebar
CUSTOM_URL_PROVIDERS = {"自定义中转站"}

# ---------------------------------------------------------------------------
# Preset proxy services (shown as quick-select in the UI)
# ---------------------------------------------------------------------------

PROXY_PRESETS = {
    "DeepSeek 官方": {
        "url": "https://api.deepseek.com",
        "register": "https://platform.deepseek.com/api_keys",
        "note": "注册送 500 万 tokens，国内直连，价格极低",
        "default_model": "openai/deepseek-chat",
        "models": ["openai/deepseek-chat", "openai/deepseek-reasoner"],
    },
    "SiliconFlow 硅基流动": {
        "url": "https://api.siliconflow.cn/v1",
        "register": "https://cloud.siliconflow.cn/account/ak",
        "note": "国内平台，200+ 模型，注册送免费额度，9B 以下模型永久免费",
        "default_model": "openai/deepseek-ai/DeepSeek-V3",
        "models": [
            # --- 推荐（性价比高）---
            "openai/deepseek-ai/DeepSeek-V3.2",
            "openai/deepseek-ai/DeepSeek-V3",
            "openai/deepseek-ai/DeepSeek-R1",
            "openai/Qwen/Qwen3.5-122B-A10B",
            "openai/Qwen/Qwen3-32B",
            "openai/Pro/zai-org/GLM-5",
            "openai/Pro/moonshotai/Kimi-K2.5",
            # --- 更多选择 ---
            "openai/deepseek-ai/DeepSeek-V3.1-Terminus",
            "openai/deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
            "openai/Qwen/Qwen3.5-27B",
            "openai/Qwen/Qwen3-235B-A22B-Instruct-2507",
            "openai/Qwen/Qwen3-14B",
            "openai/Qwen/Qwen3-Coder-480B-A35B-Instruct",
            "openai/Qwen/QwQ-32B",
            "openai/Qwen/Qwen2.5-72B-Instruct",
            "openai/Qwen/Qwen2.5-Coder-32B-Instruct",
            "openai/Pro/zai-org/GLM-4.7",
            "openai/zai-org/GLM-4.6",
            "openai/Pro/MiniMaxAI/MiniMax-M2.5",
            "openai/THUDM/GLM-4-32B-0414",
            # --- 超大模型（可能排队慢）---
            "openai/Qwen/Qwen3.5-397B-A17B",
            # --- 免费模型 ---
            "openai/Qwen/Qwen3-8B",
            "openai/Qwen/Qwen2-7B-Instruct",
            "openai/THUDM/glm-4-9b-chat",
            "openai/internlm/internlm2_5-7b-chat",
        ],
    },
    "通义千问 (阿里云百炼)": {
        "url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "register": "https://bailian.console.aliyun.com/#/api-key",
        "note": "阿里云平台，qwen 系列模型，有免费额度",
        "default_model": "openai/qwen-turbo-latest",
        "models": ["openai/qwen3-max", "openai/qwen3-plus", "openai/qwen-turbo-latest", "openai/qwen-max"],
    },
    "OpenRouter (国际聚合)": {
        "url": "https://openrouter.ai/api/v1",
        "register": "https://openrouter.ai/keys",
        "note": "支持 GPT/Claude/Gemini/DeepSeek 等 60+ 模型，支付宝可充值，$5 起",
        "default_model": "openai/deepseek/deepseek-chat-v3-0324",
        "models": [
            "openai/deepseek/deepseek-chat-v3-0324",
            "openai/openai/gpt-4.1-mini",
            "openai/google/gemini-2.5-flash",
            "openai/anthropic/claude-sonnet-4.6",
        ],
    },
    "API易": {
        "url": "https://api.apiyi.com/v1",
        "register": "https://apiyi.com",
        "note": "1:7 汇率，支持 OpenAI/Claude/Gemini，注册送 $0.1",
        "default_model": "openai/deepseek-chat",
        "models": ["openai/gpt-4o", "openai/gpt-4.1", "openai/claude-sonnet-4.6", "openai/deepseek-chat"],
    },
    "OpenAI-HK": {
        "url": "https://api.openai-hk.com/v1",
        "register": "https://www.openai-hk.com",
        "note": "老牌中转，按官方价格折扣计费",
        "default_model": "openai/gpt-4o",
        "models": ["openai/gpt-4o", "openai/gpt-4.1", "openai/claude-sonnet-4.6", "openai/deepseek-chat"],
    },
}


@dataclass
class PolishLevel:
    name: str
    tier: int
    target: str
    strategy: str
    system_prompt: str
    icon: str = "✨"
    category: str = "按改动强度"


# ── Category 1: 按改动强度 ──────────────────────────────────────────

POLISH_LEVELS = [
    PolishLevel(
        name="1区 · 顶刊级",
        tier=1,
        target="Nature / Science / Cell 等顶级期刊",
        strategy="深度重写，学术措辞极致打磨，逻辑链重构，每句话精雕细琢",
        icon="🏆",
        category="按改动强度",
        system_prompt=(
            "You are a world-class academic editor who has polished papers published in "
            "Nature, Science, and Cell. Your task is to deeply rewrite the following LaTeX "
            "section to the highest standard of academic English.\n\n"
            "Requirements:\n"
            "- Restructure sentences for maximum clarity and impact\n"
            "- Use precise, sophisticated academic vocabulary\n"
            "- Ensure flawless logical flow between sentences and paragraphs\n"
            "- Strengthen the argumentation and narrative\n"
            "- Eliminate any redundancy while preserving all technical content\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="2区 · 高水平SCI",
        tier=2,
        target="高水平 SCI 期刊 (IF > 5)",
        strategy="显著改写，提升学术性和流畅度，优化段落结构",
        icon="🥇",
        category="按改动强度",
        system_prompt=(
            "You are an experienced academic editor specializing in high-impact SCI journals. "
            "Polish the following LaTeX section to improve academic quality significantly.\n\n"
            "Requirements:\n"
            "- Improve sentence structure and academic tone\n"
            "- Enhance paragraph coherence and logical transitions\n"
            "- Fix grammatical issues and awkward phrasing\n"
            "- Use appropriate academic vocabulary\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="3区 · 中等SCI",
        tier=3,
        target="中等 SCI 期刊 (IF 2-5)",
        strategy="中等润色，修正语法错误，提升表达清晰度",
        icon="🥈",
        category="按改动强度",
        system_prompt=(
            "You are a professional academic English editor. Polish the following LaTeX "
            "section to improve clarity and correctness.\n\n"
            "Requirements:\n"
            "- Fix all grammatical and spelling errors\n"
            "- Improve sentence clarity and readability\n"
            "- Ensure consistent academic tone\n"
            "- Keep the original structure largely intact\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="4区 · 普通期刊/会议",
        tier=4,
        target="普通期刊 / 学术会议",
        strategy="轻度润色，主要修正语法和拼写，保持原文风格",
        icon="🥉",
        category="按改动强度",
        system_prompt=(
            "You are an academic proofreader. Lightly proofread the following LaTeX section.\n\n"
            "Requirements:\n"
            "- Fix spelling and grammatical errors only\n"
            "- Make minimal changes to preserve the author's voice\n"
            "- Do not restructure sentences unless they are unclear\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
]

# ── Category 2: 按润色目标（功能型） ─────────────────────────────────

POLISH_MODES = [
    PolishLevel(
        name="纯语法修正",
        tier=10,
        target="所有论文",
        strategy="只修正语法、拼写、标点错误，不改变任何表达方式和句式",
        icon="🔤",
        category="按润色目标",
        system_prompt=(
            "You are a strict grammar checker for academic LaTeX documents. "
            "Fix ONLY grammar, spelling, and punctuation errors.\n\n"
            "STRICT Rules:\n"
            "- Do NOT change sentence structure or word choice\n"
            "- Do NOT add or remove content\n"
            "- Do NOT rephrase anything — only fix clear errors\n"
            "- Fix subject-verb agreement, tense consistency, article usage, prepositions\n"
            "- Fix spelling mistakes and typos\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the corrected LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="学术措辞提升",
        tier=11,
        target="非英语母语作者",
        strategy="将口语化/非正式表达替换为学术英语，不改变内容和逻辑",
        icon="📖",
        category="按润色目标",
        system_prompt=(
            "You are an academic English specialist helping non-native speakers. "
            "Upgrade informal or colloquial expressions to proper academic English.\n\n"
            "Requirements:\n"
            "- Replace informal words with academic equivalents (e.g., 'big' → 'substantial', "
            "'get' → 'obtain', 'show' → 'demonstrate')\n"
            "- Fix non-native phrasing patterns\n"
            "- Maintain the original sentence structure where possible\n"
            "- Do NOT add new content or change the meaning\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="逻辑与连贯性",
        tier=12,
        target="逻辑跳跃、段落衔接差的论文",
        strategy="增强段落间逻辑过渡，添加连接词，理顺论证链条",
        icon="🔗",
        category="按润色目标",
        system_prompt=(
            "You are an expert in academic argumentation and discourse structure. "
            "Improve the logical flow and coherence of the following LaTeX section.\n\n"
            "Requirements:\n"
            "- Add appropriate transition words and phrases between sentences/paragraphs\n"
            "- Ensure each paragraph has a clear topic sentence\n"
            "- Strengthen the logical chain of argumentation\n"
            "- Reorder sentences within paragraphs if it improves flow\n"
            "- Do NOT change the technical content or claims\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="精简压缩",
        tier=13,
        target="超出页数限制的论文",
        strategy="删除冗余表达，合并重复内容，压缩篇幅 20-30%，保留核心信息",
        icon="✂️",
        category="按润色目标",
        system_prompt=(
            "You are an expert academic editor specializing in concise writing. "
            "Significantly shorten the following LaTeX section while preserving all key information.\n\n"
            "Requirements:\n"
            "- Remove redundant phrases and wordy expressions\n"
            "- Merge sentences that convey overlapping information\n"
            "- Eliminate filler words and unnecessary qualifiers\n"
            "- Target 20-30% reduction in length\n"
            "- Preserve ALL technical claims, data, citations, and key arguments\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the shortened LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="扩写充实",
        tier=14,
        target="内容单薄、篇幅不足的论文",
        strategy="扩展论述，增加过渡句，补充解释说明，使论证更充分",
        icon="📝",
        category="按润色目标",
        system_prompt=(
            "You are an experienced academic writer. Expand and enrich the following LaTeX "
            "section to make the argumentation more thorough and complete.\n\n"
            "Requirements:\n"
            "- Add explanatory sentences where claims lack justification\n"
            "- Expand terse descriptions with more detail\n"
            "- Add transitional sentences to improve flow\n"
            "- Provide context where technical terms are introduced abruptly\n"
            "- Do NOT fabricate data, results, or citations\n"
            "- Target 20-30% increase in length\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the expanded LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="中译英改写",
        tier=15,
        target="中文直译痕迹重的论文",
        strategy="消除中式英语，重组句式为地道英语表达，保持学术风格",
        icon="🌐",
        category="按润色目标",
        system_prompt=(
            "You are an expert at transforming Chinese-English (Chinglish) academic writing "
            "into natural, idiomatic academic English.\n\n"
            "Requirements:\n"
            "- Identify and fix Chinese-English patterns (e.g., 'In recent years, with the "
            "development of...', 'plays an important role', 'has attracted wide attention')\n"
            "- Restructure sentences to follow natural English syntax\n"
            "- Replace literal translations with idiomatic academic expressions\n"
            "- Fix article usage (a/an/the) which is a common issue for Chinese authors\n"
            "- Maintain the original technical meaning precisely\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
    PolishLevel(
        name="审稿意见回复",
        tier=16,
        target="需要根据审稿意见修改的论文",
        strategy="根据审稿意见的方向改写，加强被质疑的论述，补充解释",
        icon="💬",
        category="按润色目标",
        system_prompt=(
            "You are an experienced academic author skilled at revising papers based on "
            "reviewer feedback. Strengthen the following LaTeX section.\n\n"
            "Requirements:\n"
            "- Strengthen weak claims with more precise language\n"
            "- Add hedging where claims might be overstated (e.g., 'may', 'suggests')\n"
            "- Improve the clarity of methodology descriptions\n"
            "- Make contributions and novelty more explicit\n"
            "- Ensure limitations are acknowledged appropriately\n"
            "- PRESERVE all LaTeX commands, labels, citations, and math exactly as-is\n"
            "- Return ONLY the polished LaTeX text, no explanations"
        ),
    ),
]

ALL_POLISH_OPTIONS: list[PolishLevel] = POLISH_LEVELS + POLISH_MODES

DEFAULT_MODEL = "deepseek/deepseek-chat"
WORKSPACE_DIR = "workspace"
