<div align="center">

<img src="docs/assets/logo.png" width="88" height="88" alt="SnapTrans Logo" />

# SnapTrans

**像 Snipaste 一样顺手的桌面截图语义翻译工具**
<br />
<sub>专为读英文论文、技术文档与不可复制网页打造 · 视觉大模型直出 · 小框查词自动关联周围上下文</sub>

<br />

[![Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-2563EB?style=flat-square&logo=windows&logoColor=white)](https://github.com/SYLQW/SnapTrans)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20(Qt6)-41CD52?style=flat-square&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![OpenAI Compatible](https://img.shields.io/badge/Vision%20LLM-OpenAI%20Compatible-7C83F7?style=flat-square)](https://github.com/SYLQW/SnapTrans#-支持的视觉大模型)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](LICENSE)

[核心亮点](#-核心亮点) · [界面预览](#-界面预览) · [快速上手](#-快速上手) · [支持的大模型](#-支持的视觉大模型) · [快捷键与手势](#-快捷键与交互手势) · [打包 EXE](#-打包成独立-exe)

<br />

<img src="docs/assets/hero-showcase.png" width="880" alt="SnapTrans 语境查词与悬浮翻译演示" />

</div>

---

## 💡 为什么做 SnapTrans？

平时读英文论文（PDF）、看技术博客或网页图表时，经常会遇到两个痛点：
1. **想查的词复制不了，或者一复制就打乱格式/打断阅读节奏**；
2. **传统截图 OCR 工具“框哪里就只认哪里”**——如果你只框选一个单词（比如 `manifold`、`rollout`、`grounding`），传统工具拿不到周围语境，只能吐出一堆脱离论文语义的通用词典释义；想要语境就得把整段话都框下来。

**SnapTrans** 借鉴了 Snipaste 的丝滑直觉，直接把截图交给支持视觉（Vision）的大模型，并做了一个专门针对阅读场景的核心交互：

> **当你只框选一个很小的区域（单词/短语/术语）时，SnapTrans 会自动向四周扩展截取它所在的上下文段落，用醒目红框标出你的目标词一并发给视觉大模型**——让模型既知道“你要查哪一个词”，又能结合整段论文的学科语境、前后逻辑甚至公式符号给出精准释义。

| 对比维度 | 传统 OCR + 词典 / 文本翻译 | SnapTrans（视觉大模型直出） |
| :--- | :--- | :--- |
| **只框单个生词** | 丢失上下文，只能给孤立的通用词典义 | **自动扩圈附带周围上下文 + 红框标词**，精准给出当前语境义 |
| **论文公式 / 表格 / 图表** | OCR 容易识别乱码或丢弃排版 | 视觉模型直接看懂原图排版、变量与图表标注 |
| **等待响应体验** | 阻塞或单一弹窗覆盖，难以对比多处 | **即时弹出可拖动玻璃悬浮卡片 + 流式逐字渲染**，支持多卡贴图并存 |
| **日常常驻形态** | 部分 Electron 应用内存占用高 | 原生 PySide6 + Win32 热键，静默藏在系统托盘，轻巧不打扰 |

---

## ✨ 核心亮点

- **🎯 小框查词自动带上下文**：自动识别选区大小——小框进入「语境查词」模式（虚线实时预览附带的语境范围 + 红框指词），大框进入「段落翻译」模式（流畅译文 + 重点术语速览）；框选时按住 `Shift` 可随时手动切换。
- **🪟 极简玻璃悬浮卡片 & 多卡贴图**：选区松手立即弹出无边框暗炭玻璃卡片，翻译等待期间可随意拖动到屏幕角落继续阅读；支持像 Snipaste 贴图一样同时悬浮多张卡片、自由缩放、钉住置顶（Pin）、滚轮在顶栏微调透明度、一键复制与点击原图放大查看。
- **⚡ 流式 Markdown 渲染**：SSE 逐字流式输出，支持思考型模型（`reasoning_content`）状态提示，告别漫长白屏干等。
- **🔌 全面兼容 OpenAI Vision 协议**：内置硅基流动、阿里云百炼、智谱 GLM-4V、Google Gemini、OpenAI、OpenRouter、火山方舟、本地 Ollama 等一键预设，支持自定义代理与一键视觉连通性测试。
- **🖥️ 深度贴合 Windows 体验**：原生 Win32 `RegisterHotKey` 全局热键（免管理员权限、不与 Snipaste 的 `F1` 冲突）、多屏混合高 DPI 精准截屏、Windows 10/11 原生沉浸暗色标题栏、系统托盘静默驻留与一键开机自启。

---

## 📸 界面预览

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/settings-model.png" alt="模型接口配置" />
      <br />
      <sub><b>模型接口中心</b>：一键切换主流视觉模型预设，支持一键测试连通性</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/settings-capture.png" alt="截图与语境翻译设置" />
      <br />
      <sub><b>截图与语境设置</b>：按键直录全局热键，自定义上下文扩展范围与风格</sub>
    </td>
  </tr>
</table>

---

## 🚀 快速上手

### 环境要求
- Windows 10 / 11
- Python 3.10+

### 1. 克隆项目并安装依赖

```bash
git clone https://github.com/SYLQW/SnapTrans.git
cd SnapTrans
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### 2. 启动应用

- **日常后台静默使用（推荐）**：直接双击项目根目录下的 **`启动SnapTrans.bat`**（不弹黑框，直接常驻系统托盘）。
- **命令行调试运行**：
  ```bash
  .venv\Scripts\python.exe run.py
  ```

### 3. 配置视觉大模型

首次启动会自动打开偏好设置窗口：
1. 在 **模型接口** 页选择你常用的服务商预设（例如硅基流动、智谱 `glm-4v-flash`、阿里云百炼、Gemini 或本地 Ollama）；
2. 填入你的 `API Key`，点击 **「测试视觉连接」** 确认连通；
3. 点击 **「保存并生效」**，之后随时按 **`Alt + Q`** 即可框选翻译！

> 配置文件默认保存在 `%APPDATA%\SnapTrans\config.json`，不会写入代码目录，方便更新代码且避免泄露密钥。

---

## 🤖 支持的视觉大模型

所有兼容 OpenAI Chat Completions (Vision) 接口的服务均可直接接入，已内置以下开箱预设：

| 服务商 | 默认 Base URL | 推荐视觉模型 | 特点 |
| :--- | :--- | :--- | :--- |
| **硅基流动 (SiliconFlow)** | `https://api.siliconflow.cn/v1` | `Qwen/Qwen2.5-VL-72B-Instruct` | 国内直连速度快，论文理解强 |
| **阿里云百炼 (DashScope)** | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-vl-max` / `qwen-vl-plus` | 通义千问官方，中文润色自然 |
| **智谱开放平台 (BigModel)** | `https://open.bigmodel.cn/api/paas/v4` | `glm-4v-flash` / `glm-4.5v` | `glm-4v-flash` 免费额度充足、响应快 |
| **Google Gemini** | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-2.5-flash` | 学术论文与复杂公式理解极佳 |
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4o-mini` / `gpt-4o` | 稳定性高，首字延迟低 |
| **OpenRouter** | `https://openrouter.ai/api/v1` | `google/gemini-2.5-flash` | 多模型统一聚合 |
| **火山方舟 (Ark)** | `https://ark.cn-beijing.volces.com/api/v3` | `doubao-1-5-vision-pro-32k-250115` | 支持填写模型名或推理接入点 ID |
| **本地 Ollama** | `http://localhost:11434/v1` | `qwen2.5vl:7b` / `qwen2.5vl:3b` | 完全离线私密运行，自动绕过系统代理 |

---

## ⌨️ 快捷键与交互手势

| 操作 | 效果 |
| :--- | :--- |
| **`Alt + Q`**（可自定义） / **左键单击托盘图标** | 立即冻结全屏并进入选区截图模式 |
| **框选时按住 `Shift`** | 临时在「语境查词（带上下文）」与「段落翻译」模式间切换 |
| **右键 / `Esc`** | 取消选区截图，或关闭当前聚焦的翻译悬浮卡片 |
| **按住悬浮卡片拖动** | 翻译等待期间即可随意拖动，支持同时挂起多张贴图卡片 |
| **鼠标滚轮（悬停卡片顶栏）** | 实时微调单张卡片的透明度（45% ~ 100%） |
| **点击卡片内截图缩略图** | 弹出高清原图窗口（可核对发给大模型的红框上下文范围） |

---

## 📦 打包成独立 EXE

如果你希望把它打包成一个免 Python 环境的独立可执行文件，直接双击根目录的 `build_exe.bat` 即可：

```bat
build_exe.bat
```

打包完成后可在 `dist\SnapTrans.exe` 直接运行，并支持在设置中一键开启开机自启。

---

## 🗂️ 项目结构

```text
SnapTrans/
├── run.py                    # 命令行调试入口
├── launch.pyw                # Windows 无黑框静默启动入口
├── 启动SnapTrans.bat         # 一键后台启动脚本
├── build_exe.bat             # PyInstaller 单文件打包脚本
├── requirements.txt          # Python 依赖清单
└── snaptrans/
    ├── app.py                # 主控制器：单实例守护、系统托盘、多卡片管理
    ├── config.py             # 配置持久化、服务商预设、Prompt 模板、开机自启
    ├── hotkey.py             # Win32 原生 RegisterHotKey 全局快捷键监听
    ├── capture.py            # 多屏高 DPI 裁剪、小框自动扩圈上下文与红框标注
    ├── llm_client.py         # OpenAI 兼容视觉大模型 SSE 流式客户端
    └── ui/
        ├── theme.py          # 极简深炭色板、DWM 原生暗色标题栏、自定义控件
        ├── icons.py          # 2x 高清 QPainter 细线矢量图标库
        ├── overlay.py        # Snipaste 风格全屏选区与语境范围实时遮罩
        ├── popup.py          # 可拖动流式 Markdown 玻璃悬浮翻译卡片
        └── settings.py       # 侧边分栏偏好设置窗口
```

---

## 📄 License

本项目基于 [MIT License](LICENSE) 开源，欢迎 Star、Fork 或提 Issue 一起完善！
