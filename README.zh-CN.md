# Music Vibe

> **语言 / Language**: [English](README.md) | 简体中文

**专为笔记本本地轻量运行打造的自动乐理与人声演唱分析工作室。**

Music Vibe 接收一段音频录音（内置 **现代流行 Modern Pop**、**爵士 Jazz** 与 **R&B / 新灵魂乐 Neo-Soul**，并基于可扩展插件注册表支持更多风格），从同一条规范时间轴（Canonical Timeline）同步生成三大核心成果：

- **多格式同步乐谱**：西洋五线谱（Verovio）、首调**简谱（Jianpu）**，以及带和弦指法图的**吉他六线谱（TAB）**，支持双谱对照与打印/导出 PDF、SVG、MusicXML、MIDI。
- **小节溯源乐理与人声文章**：结构化乐理分析（曲式段落、和弦进行、终止式、调式借用、爵士 `ii–V–I` 与和弦音阶）外加**人声演唱表现分析**（音准、颤音、音域/音区、动态范围、情感表现），支持 **简体中文 / 英文** 双语生成与内嵌谱例。
- **4K 同步演奏解析视频（含交互式故事板与问答对比工作室）**：默认 **4K UHD (`3840×2160`)** 同步滚谱视频，集成**识别和弦进行条**、5 大**动态视觉焦点面板**（旋律走向、和弦键盘/指板、节奏摇摆拍轮、人声表现 HUD、乐器聚焦）以及 **暂停对比 A/B 和弦问答插播**，支持中英文视频字幕界面与实时浏览器预览。

更多文档请参考：[架构设计 docs/DESIGN.md](docs/DESIGN.md)、[移动端与对话指南 docs/MOBILE_GUIDE.md](docs/MOBILE_GUIDE.md)、[Web UI 视觉导览 docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) 以及 [笔记本性能基准 docs/BENCHMARKS.md](docs/BENCHMARKS.md)。

---

## 核心亮点

- **笔记本轻量单命令启动**：一行命令（`uv run music-vibe start`）即可启动，内置 **SQLite (WAL)**、本地文件缓存与串行任务队列（无需 Docker、Postgres、Redis 或 Celery 集群），启动过程实时输出各初始化步骤日志。
- **双模式 AI 执行**：
  - **Antigravity 插件模式（零额外 API Key）**：内置原生 Antigravity 插件（`.agents/plugins/music-vibe/`）与本地 stdio MCP 服务（`music-vibe-mcp`），Antigravity 可直接读取验证后的 `analysis.json`，在本地工作区撰写中/英文乐理文章、4K 故事板与 A/B 问答对比。
  - **独立云端 LLM 模式**：可插拔 `LLMProvider` 适配器，支持 **Gemini**（`google-genai`）与 **Claude**（`anthropic`）。
- **完整中文支持**：Web Studio 界面支持一键切换 **中文 / EN**，支持中文曲目标题与中文音频文件名下载（符合 RFC 5987 规范），支持生成简体中文乐理与人声文章、中文 A/B 和声问答对比、中文可读性字数预算与 4K 中文视频 HUD。
- **可移植阶段缓存（`.mvibe.zip`）**：随时将任意项目的分析阶段缓存（`analysis.json`、`overrides.json`、`essay.md`、`storyboard.json` 及可选音频）导出为 `.mvibe.zip` 压缩包，后续重新导入即可秒级恢复编辑，无需重复运行音频 MIR。

---

## 快速开始（本地笔记本）

### 环境要求
- Python **3.11+** 及 [`uv`](https://docs.astral.sh/uv/)
- Node.js **22+** 及 [`pnpm`](https://pnpm.io/)

### 1. 安装依赖

```bash
# 后端依赖
cd backend
uv sync --extra dev

# 可选：启用独立 Gemini / Claude 云端 SDK
# uv sync --extra dev --extra llm

# 可选：启用 PyTorch 深度 MIR 模型（Demucs 与 MuScriptor）
# uv sync --extra dev --extra mir-ml

# 前端依赖
cd ../frontend
pnpm install
```

### 2. 本地一键启动

```bash
cd backend
uv run music-vibe start
```

如需默认以简体中文模式生成文章与故事板：

```bash
uv run music-vibe start --language zh
```

启动后将自动运行 FastAPI 后端 + 内置串行工作线程（`http://127.0.0.1:8000`）以及 Next.js Web Studio（`http://localhost:3000`）。点击右上角 **中文 / EN** 按钮即可随时切换界面语言。

常用 CLI 命令：

```bash
uv run music-vibe start --backend-only                  # 仅启动 FastAPI 后端
uv run music-vibe start --language zh                   # 默认以中文输出启动
uv run music-vibe profiles                              # 查看已注册的音乐风格模板
uv run music-vibe mcp                                   # 运行本地 stdio MCP 服务
uv run music-vibe benchmark --markdown-out ../docs/BENCHMARKS.md  # 运行笔记本性能与准确率基准测试
uv run music-vibe evaluate --audio song.wav --chords song.lab --beats song.beats --key "Eb major"  # 用带标注的真实录音评估（mir_eval；需安装 eval 额外依赖）
uv run music-vibe analyze song.musicxml --audio song.wav --output-dir ./out  # 分析 MusicXML/MXL/MIDI 乐谱（可单独分析，也可配合原音频提取人声表现）
```

### 3. 可选环境变量

```bash
export MUSIC_VIBE_LANGUAGE=zh                  # "en" | "zh"
export MUSIC_VIBE_AI_MODE=gemini               # "antigravity" | "gemini" | "claude"
export GEMINI_API_KEY="your-gemini-key"
export ANTHROPIC_API_KEY="your-claude-key"

# 可选 MIR 后端覆盖（默认自动回退至笔记本轻量 CPU 引擎）
export MUSIC_VIBE_STEM_BACKEND=auto            # "auto" | "demucs" | "lightweight_hpss"
export MUSIC_VIBE_TRANSCRIPTION_BACKEND=auto   # "auto" | "muscriptor" | "lightweight_f0"
export MUSIC_VIBE_MUSCRIPTOR_MODEL_SIZE=small  # "small" (CPU) | "medium" (MPS/GPU) | "large"
```

### 4. 运行测试与构建验证

```bash
# 后端测试与代码检查
cd backend
uv run pytest -v
uv run ruff check src tests

# 前端检查与生产构建
cd ../frontend
pnpm run lint
pnpm run build
```
