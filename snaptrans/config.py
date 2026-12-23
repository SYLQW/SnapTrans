"""配置管理、服务商预设、Prompt 模板与 Windows 开机自启."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List


PROVIDER_PRESETS: Dict[str, Dict[str, object]] = {
    "硅基流动 (SiliconFlow)": {
        "base_url": "https://api.siliconflow.cn/v1",
        "models": [
            "Qwen/Qwen2.5-VL-72B-Instruct",
            "Qwen/Qwen2.5-VL-7B-Instruct",
            "Pro/Qwen/Qwen2.5-VL-7B-Instruct",
            "THUDM/GLM-4.1V-9B-Thinking",
        ],
        "hint": "国内直连速度快，支持 Qwen2.5-VL 系列视觉大模型",
    },
    "阿里云百炼 (DashScope)": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": [
            "qwen-vl-max",
            "qwen-vl-plus",
            "qwen2.5-vl-7b-instruct",
            "qwen2.5-vl-72b-instruct",
        ],
        "hint": "通义千问官方平台，中英文论文理解与排版识别优秀",
    },
    "智谱开放平台 (BigModel)": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": [
            "glm-4v-flash",
            "glm-4v-plus-0111",
            "glm-4.5v",
        ],
        "hint": "glm-4v-flash 免费额度充足，响应迅速",
    },
    "Google Gemini (OpenAI 兼容)": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "models": [
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.0-flash",
        ],
        "hint": "视觉与学术论文理解极强（如直连不通可在下方配置本地代理）",
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "models": [
            "gpt-4o-mini",
            "gpt-4o",
            "gpt-4.1-mini",
        ],
        "hint": "gpt-4o-mini 性价比高、首字极快",
    },
    "OpenRouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "models": [
            "google/gemini-2.5-flash",
            "openai/gpt-4o-mini",
            "qwen/qwen2.5-vl-72b-instruct",
        ],
        "hint": "聚合多模型统一接口",
    },
    "火山方舟 (Volcengine Ark)": {
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": [
            "doubao-1-5-vision-pro-32k-250115",
        ],
        "hint": "可填入模型名或你的推理接入点 Endpoint ID",
    },
    "本地 Ollama": {
        "base_url": "http://localhost:11434/v1",
        "models": [
            "qwen2.5vl:7b",
            "qwen2.5vl:3b",
            "llama3.2-vision",
        ],
        "hint": "完全离线本地运行，API Key 可留空或填 ollama",
    },
    "自定义 (OpenAI 兼容)": {
        "base_url": "",
        "models": [],
        "hint": "任意兼容 OpenAI Chat Completions (Vision) 协议的接口",
    },
}


@dataclass
class AppConfig:
    provider: str = "硅基流动 (SiliconFlow)"
    base_url: str = "https://api.siliconflow.cn/v1"
    api_key: str = ""
    model: str = "Qwen/Qwen2.5-VL-72B-Instruct"
    hotkey: str = "Alt+Q"
    style: str = "academic"  # academic | concise | custom
    custom_prompt: str = ""
    auto_context: bool = True
    context_threshold_w: int = 320
    context_threshold_h: int = 96
    context_pad_x: int = 320
    context_pad_y: int = 180
    max_image_side: int = 1600
    timeout_sec: int = 60
    temperature: float = 0.2
    popup_opacity: float = 0.96
    proxy: str = ""
    auto_start: bool = False
    recent_models: List[str] = field(default_factory=list)

    def is_configured(self) -> bool:
        if not self.base_url.strip() or not self.model.strip():
            return False
        # 本地 Ollama 允许不填 API Key
        if "localhost" in self.base_url or "127.0.0.1" in self.base_url:
            return True
        return bool(self.api_key.strip())


def get_config_dir() -> Path:
    env_override = os.environ.get("SNAPTRANS_CONFIG_DIR")
    if env_override:
        d = Path(env_override)
    else:
        appdata = os.environ.get("APPDATA")
        if appdata:
            d = Path(appdata) / "SnapTrans"
        else:
            d = Path.home() / ".snaptrans"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def load_config() -> AppConfig:
    path = get_config_path()
    if not path.exists():
        return AppConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        valid_keys = {f.name for f in AppConfig.__dataclass_fields__.values()}
        filtered = {k: v for k, v in raw.items() if k in valid_keys}
        return AppConfig(**filtered)
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> Path:
    path = get_config_path()
    path.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def get_prompts(mode: str, style: str, custom_prompt: str = "") -> tuple[str, str]:
    """根据识别模式与翻译风格返回 (system_prompt, user_prompt)."""
    if style == "custom" and custom_prompt.strip():
        sys_prompt = custom_prompt.strip()
        if mode == "word_with_context":
            user_prompt = (
                "图片中红色矩形框内是我精准选中的目标英文词/短语，周围区域是它所在的上下文。"
                "请严格围绕红框内的目标词，结合周围上下文按要求进行翻译和解释。"
            )
        else:
            user_prompt = "请识别并翻译这张截图中的英文内容。"
        return sys_prompt, user_prompt

    if mode == "word_with_context":
        if style == "concise":
            sys_prompt = (
                "你是一位精准、高效的英汉双语阅读助手。用户截图时会用【红色矩形框】圈出想要查询的"
                "英文单词、词组或缩写，红框外是它所在的原文上下文。\n"
                "请直接用简洁清晰的中文 Markdown 回复，不要废话，严格按以下格式：\n"
                "### <红框内英文原文> `音标(如有)`\n"
                "**语境释义**：<结合周围语境最准确的中文含义>\n\n"
                "**语境关联**：<1句话点明它在当前句子里的具体所指或语义>\n\n"
                "**所在句译文**：<红框所在完整句子的自然中文翻译>"
            )
        else:
            # academic (默认：适合论文与专业网页精读)
            sys_prompt = (
                "你是一位精通学术论文与技术文档的英汉双语专家助手。用户在阅读论文或英文网页时，"
                "用【红色矩形框】标出了不懂的英文单词、词组或专业术语，红框外是它所在的上下文段落。\n"
                "你的任务是：先精准辨认红框内的目标文本，再紧密结合周围上下文语境（学科领域、前后句逻辑、公式或图表语义）"
                "给出最贴切的专业中文解释，避免脱离语境的词典机械直译。\n"
                "请直接输出结构清晰的中文 Markdown（无需寒暄），推荐格式如下：\n"
                "### <红框内英文原文>  `音标 / 词性（若是单词）`\n"
                "**当前语境释义**：<最贴合上下文的精准中文释义>\n\n"
                "**上下文语义解析**：<1~2句解释该词在这段话中具体指代什么、起什么语义作用>\n\n"
                "**所在句参考译文**：<包含该词的完整句子的流畅中文翻译>\n\n"
                "**常见义对比**：<仅当该词在学术语境与日常词典含义差异明显时，用1行补充常见义；否则省略此项>"
            )
        user_prompt = (
            "请识别图片中【红色矩形框】内圈出的英文词/短语，并结合周围上下文给出精准中文释义与语境解析。"
        )
        return sys_prompt, user_prompt

    # passage mode (句子 / 段落 / 图表截图)
    if style == "concise":
        sys_prompt = (
            "你是一位精准、流畅的英汉双语翻译助手。请直接识别截图中的英文内容并翻译成自然地道的中文。"
            "若图中包含公式符号或代码变量请保持准确，不要输出无关寒暄。\n"
            "如果文本中存在 1~4 个关键生词或专业术语，可在译文后用极简列表附注 `**词**：语境义`。"
        )
    else:
        sys_prompt = (
            "你是一位精通学术论文与专业英文网页阅读的英汉双语翻译专家。请识别截图中的英文段落、句子、标题或图表说明，"
            "结合整体上下文逻辑，输出准确、流畅、符合中文专业表达习惯的翻译。\n"
            "要求：\n"
            "1. 关键专业术语可在中文译名后括号保留英文原词；数学符号、公式变量、缩写保持清晰准确。\n"
            "2. 请直接输出结构清晰的 Markdown（无需寒暄）：\n"
            "**中文译文**\n"
            "<流畅自然的中文翻译>\n\n"
            "**重点术语 / 生词速览**\n"
            "- **<英文词/术语>**：<结合本段语境的精准中文含义>（挑出 2~6 个最有价值的难点词或术语；若原文极短且无难点词可省略此节）"
        )
    user_prompt = "请结合上下文语境，识别并翻译截图中的英文内容。"
    return sys_prompt, user_prompt


# ---------------- Windows 开机自启 ----------------

_RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE_NAME = "SnapTrans"


def _build_autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    project_root = Path(__file__).resolve().parent.parent
    launch_pyw = project_root / "launch.pyw"
    python_exe = Path(sys.executable)
    pythonw = python_exe.with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else python_exe
    return f'"{exe}" "{launch_pyw}"'


def set_auto_start(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(
                    key, _RUN_VALUE_NAME, 0, winreg.REG_SZ, _build_autostart_command()
                )
            else:
                try:
                    winreg.DeleteValue(key, _RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def is_auto_start_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_READ
        ) as key:
            winreg.QueryValueEx(key, _RUN_VALUE_NAME)
            return True
    except Exception:
        return False
