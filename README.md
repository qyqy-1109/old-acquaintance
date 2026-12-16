# 旧识（old-acquaintance） V2.1

一个跑在本机的**低耦合 AI 陪伴应用**：以单一深描主角（**沈知微**）、微信式连续时间线、按需唤醒的生活世界书与零存在感多模态感官工具为核心，彻底告别浮夸数值状态机与客服工单腔，兼顾真人呼吸感、可核验长期记忆、手机端 PWA 体验与严格六层单向架构。

> 单机自用优先，本机默认只监听 `127.0.0.1`；局域网模式（`--lan`）自动开启强制登录墙。前端全量本地编译、零外部 CDN，离线/内网可完整运行；工具与模型失败显式可见，不假装正常掩盖降级。

---

## 核心特性

### 1. Plan E「晴日青釉 · 杏花暖玉」全端适配前端 + PWA
- **技术栈**：React 19 + Vite 6 + Motion 12 + Tailwind CSS v4（源码位于 `frontend/`，静态产物编译至 `app/views/`，零外部字体或 CDN 依赖）。
- **两段式「推窗见光」开屏**：首屏双开宣纸木格窗 3D 推开，渐显晴窗斜阳、双角水彩枝叶与浮尘微光，浮出「旧识」与时段轻语后无缝融进主画布；支持轻触/按键秒跳过、顶部灵动岛随时重放，遵循系统 `prefers-reduced-motion`。
- **微信级手机端与桌面端体验**：
  - 顶部暖炭 **Dynamic Island（灵动岛）** 呈现角色头像、呼吸状态与工具动作；桌面端悬浮玻璃侧栏，手机端切换为底部贴合导航栏；
  - 聊天区采用单一连续时间线（头像气泡、15 分钟微信式时间分隔线、极轻工具脚注），输入栏采用**零遮挡 Flex 纵向停靠布局** + `interactive-widget=resizes-content` + 软键盘基线检测与 `ResizeObserver` 自动滚底，兼顾 Android/iOS 软键盘不遮挡气泡；
  - 内置 `/manifest.webmanifest` 与纯标准库生成 180×180 `/apple-touch-icon.png`，支持手机浏览器「添加到主屏幕」全屏运行；纯 HTTP 局域网环境自动启用剪贴板降级，语音播放与 SSE 流式异常完全隔离不中断文字回复；
  - 支持拖拽与 `Ctrl/Cmd+V` 粘贴图片/短视频、`Cmd/Ctrl+K` 翻找聊天记录；未配 Key 亦可一键进入**演示模式**预览完整界面。

### 2. 单主角深描「沈知微」与按需生活世界书
- **唯一真源极简内核（`app/domain/kernel.py` → `kernel.json`）**：
  - 彻底砍掉 V1 主动心跳、好感度打分、情绪状态机与多预设选单墙，默认聚焦单一深描主角**沈知微**（25 岁独居自由绘本插画师，称呼留空默认叫「你」）；
  - 向后兼容扩展 `life_notes`（日常作息与怪癖）、`speech_style`（打字节奏、口癖与禁用词）、`emotional_pattern`（真实雷点与软肋）、`relationship`、`principles`、`voice_samples`、`greeting`；空字段零 Token 渲染；
  - **口吻示范防串台常驻**：`voice_samples` 常驻在 System Prompt 的明确示范区（声明不作为真实已发生历史），彻底根治把示范内容当真事串台与聊满 3 轮语感蒸发的顽疾；
  - **三层防填表「她」页**：首屏仅展示专属档案与「她的生活世界」入口卡；「说几句话微调/重塑她（`mode="expand"`） / 粘贴 SillyTavern JSON 导入（`mode="parse"`）」与「细节工坊」默认折叠，既保留深度自定义能力又无填表焦虑。
- **12 条互文生活世界书（`app/domain/world.py` → `world_entries`）**：
  - 内置沈知微的 12 处互文生活切片（北向画室、洗笔水乌龙、编辑老陈、发小许安、馄饨摊阿婆、三花猫芝麻、老家父母、辞掉设计公司、个人小画集、凌晨改稿卡壳、雨天旧书店、睡前收笔报备），经过零误伤别名过滤；
  - 平时闲聊 **0 Token 零打扰**，仅在聊到精准实体或二轮代词追问时静默唤醒，并提示模型「心里有数顺口带过、不背设定」；支持 `POST /api/world/seed` 一键幂等载入与首轮真实对话惰性载入，不覆盖用户手写小记，也不影响空账号旧数据认领；
  - 后台 `MemoryExtractor` 同步提炼**双方近况与小约定**（含她自己随口聊起的琐事与后续小计划），零状态机实现日常续集感。

### 3. 严格六层单向架构（AST 守卫锁死）
- 后端严格划分为 `config / utils → storage → domain → tools → services → controllers` 六层，由 [`tests/test_v2_architecture_and_core.py`](tests/test_v2_architecture_and_core.py) 的 AST 守卫强制禁止向上反向依赖，且 `domain` 内部 `kernel / loops / world / memory / prompt` 彼此零互引。
- **7 表极简 SQLite（`memory_v2.db`）**：仅保留 `chat_sessions`、`messages`、`summaries`、`memories`（`fact` / `constraint` 向量检索与软删归档）、`world_entries`、`open_loops`（自动 TTL 退租未完话头）、`meta`；首次启动检测到旧版 V1 数据自动执行**一次性只读无损迁移**，绝不改动原文件。

### 4. 按需感官工具与中转兼容
- 平时零存在感，仅按需调用并在灵动岛与气泡脚注轻柔呈现（视觉工具仅在含图/视频/链接时挂载，`ToolRegistry.execute_batch` 强校验 `allowed_tools` 白名单）：
  - `recall_memory`：语义向量 + 中文双字切片词法混合检索当前时间线长期记忆与世界书；
  - `get_location`：优先使用浏览器按需授权的 500m 模糊位置（仅驻留内存），支持城市级脱敏输出与常驻城市兜底；
  - `get_weather` / `search_places`：高德 Web 服务实时天气与周边真实地点（内置 WGS-84 → GCJ-02 离线转换）；
  - `view_image` / `watch_video`：独立视觉模型（`WB_VISION_*`）驱动，支持看图、本地短视频抽帧（`ffmpeg`）与公开视频链接解析（带 SSRF 防护与失败原因透传）。
- **多供应商与中转反代兼容**：主对话默认温和采样（`temperature=0.88`、`top_p=0.92`、`presence_penalty=0.35`、`frequency_penalty=0.25`），遇到不支持工具或采样参数的端点自动缓存降级；内置 **`WB_SYSTEM_IN_USER`** 开关兼容会静默吞掉 `role: "system"` 的第三方反代/中转；JSON 提炼自动剥离 `<think>` 思考块并容错重试。

### 5. 四层运行健康度与多用户安全隔离
- `/api/state` 与 `/api/healthz`（`version: "2.1"`）统一观测 `memory_write`、`summary`、`recall`、`tools` 四层状态（`ok` / `empty` / `degraded` / `disabled` / `unknown`）；日志按 `real` / `bench` / `snapshot` / `test` 分源滚动。
- 独立用户目录 `DATA_DIR/users/<id>/`、PBKDF2-HMAC-SHA256 密码哈希、SHA256 令牌鉴权、按 IP + 用户名双重登录限流、同源 CSRF 校验、流式上传限额（超限 `413`）、原子每日轮数配额与远程管理令牌 `WB_ADMIN_TOKEN`。

---

## 架构分层

```text
浏览器 / 手机 PWA（Plan E · React 19 + Vite + Motion + Tailwind v4 · SSE）
        │
controllers   app/controllers/   HTTP / SSE 路由、Schema 契约、公共鉴权/同源/流式上传依赖（deps.py）
        │
services      app/services/      ChatService 纯编排、LLM/视觉客户端、鉴权、原子配额、分片后台队列、媒体暂存
        │
tools         app/tools/         按需感官工具（recall_memory / location / weather / places / view_image / watch_video）
        │
domain        app/domain/        记忆治理、沈知微内核、12条世界书、未完话头、防注入提示词与双向提炼器（零互引）
        │
storage       app/storage/       SQLite V2（BEGIN IMMEDIATE + 嵌套 SAVEPOINT）与一次性只读 V1 迁移
        │
config/utils  app/config.py      配置加载与重载钩子；时钟、气泡切分、地理/天气/地点、TTS、原子 JSON、PWA 图标生成
              app/utils/
```

---

## 快速开始

环境要求：**Python 3.13+**（兼容 3.13 / 3.14）；修改或重新构建前端需要 **Node.js >= 22.6.0**；本地短视频抽帧需要系统已安装 **ffmpeg**（解析公开视频链接还可选装 **yt-dlp**）。

### 1. 本机桌面启动

Windows 用户可直接双击仓库根目录的 **`启动旧识.bat`**（自动选虚拟环境并打开浏览器），或手动启动：

```bash
pip install -r requirements.txt
python web.py                     # 默认监听 http://127.0.0.1:8765
```

打开 `http://127.0.0.1:8765`：
- 首次使用可直接在页面填写 API Key（写入本地 `DATA_DIR/settings.json`），也可复制 `.env.example` 为 `.env` 配置；
- 暂未配置 Key 时，可直接点击引导页底部的 **「先看看界面（演示模式）」** 浏览完整界面。

### 2. 手机局域网 / 远程访问

Windows 用户直接双击 **`启动旧识（手机局域网）.bat`**，或命令行运行：

```bash
python web.py --lan               # 监听 0.0.0.0:8765，自动强制开启 WB_AUTH_REQUIRED=1 并打印局域网地址
```

- 首次建号请先在**电脑本机**访问 `http://127.0.0.1:8765` 创建账号（安全限制：首次建号默认仅允许本机访问，远程管理需设 `WB_ADMIN_TOKEN`）；
- 手机连同一路由器 Wi-Fi，用控制台打印的 `http://192.168.x.x:8765` 登录即可，并在浏览器菜单选择「添加到主屏幕」获得独立 App 体验；
- **常见连不上排查**：
  - *局域网手机打不开*：检查 Windows 防火墙是否存在针对 `python.exe` 的入站阻止（`Block`）规则，并为专用网络放行 TCP `8765`；
  - *Tailscale `100.x.x.x:8765` 连不上*：若电脑同时开启了代理软件的 **TUN 模式**，可能会劫持 Tailscale 协调流量导致本机离线——关闭 TUN（改用系统代理）或在代理规则中绕过 `100.64.0.0/10` 与 `tailscaled.exe`。

### 3. 前端开发与构建

仓库已包含编译好的 `app/views/`，日常运行无需 Node。二次开发 `frontend/` 时：

```bash
npm ci
npm run dev:frontend              # Vite 热更新开发服（默认 :5173，/api 自动代理到 :8765）
npm run typecheck:frontend        # TypeScript 静态类型检查
npm run build:frontend            # 编译静态产物到 app/views/
npm run test:frontend             # Node 42 项前端单元与契约测试
```

---

## 配置说明

配置优先级：**真实环境变量 > `DATA_DIR/settings.json` > `.env` > 代码默认值**。
网页设置页仅展示脱敏密钥；由真实环境变量注入的字段在页面只读。

| 变量 | 必填 | 用途 |
|---|---|---|
| `WB_API_KEY` / `WB_BASE_URL` | 是 | 后台整理（记忆提炼、话头、长会话摘要）及主对话默认端点 |
| `WB_CHAT_API_KEY` / `WB_CHAT_BASE_URL` | 否 | 主对话独立端点；留空复用 `WB_API_KEY` / `WB_BASE_URL` |
| `WB_MODEL` / `WB_EXTRACT_MODEL` | 否 | 主对话模型与后台提炼模型 |
| `WB_SYSTEM_IN_USER` | 否 | 设为 `1`（或在「她 → 高级设置」中打开）将 `role: "system"` 折入首条 User 消息；**若使用会静默丢弃 system role 的反代/中转接口，必须开启此项，否则人设与记忆不会生效** |
| `WB_EMBED_API_KEY` / `WB_EMBED_BASE_URL` | 是 | Embedding 向量服务（支撑长期记忆与世界书语义召回） |
| `WB_VISION_API_KEY` / `WB_VISION_BASE_URL` / `WB_VISION_MODEL` | 否 | 独立视觉模型（驱动 `view_image` 与 `watch_video`） |
| `WB_AMAP_KEY` / `WB_AMAP_CITY` | 否 | 高德天气与 POI 查询、未授权定位时的常驻城市兜底 |
| `WB_TTS_ENABLED` / `WB_TTS_API_KEY` | 否 | 流式语音朗读（默认复用 `WB_EMBED_API_KEY`） |
| `WB_AUTH_REQUIRED` / `WB_ADMIN_TOKEN` | 否 | 多用户强制鉴权（`--lan` 或对外部署必设 `1`）与远程管理接口令牌 |
| `HOST` / `PORT` | 否 | 监听地址与端口（本机默认 `127.0.0.1` / `8765`；`--lan` 与 Docker 默认 `0.0.0.0`） |

更多可选调优项（`WB_CHAT_TEMPERATURE`、`WB_CHAT_TOP_P`、`WB_CHAT_NO_THINK`、`WB_MEDIA_MAX_MB`、`WB_MEDIA_TTL_SEC`、`WB_VIDEO_MAX_DURATION_SEC`、`WB_TOOL_MAX_ROUNDS`、`WB_DAILY_TURNS`、`WB_WORKERS`、`WB_LOG_LEVEL` 等）详见 [`.env.example`](.env.example)。

---

## Docker 部署

[`Dockerfile`](Dockerfile) 采用**两阶段构建**：Stage 1（`node:22-slim`）编译 React + Vite 前端产物，Stage 2（`python:3.13-slim`）安装 `ffmpeg` 与 Python 依赖，以非 root 用户运行并内置 `/api/healthz` 健康检查。

```bash
docker build -t old-acquaintance .
docker run -d --name old-acquaintance \
  -p 8765:8765 \
  --env-file .env \
  -v wb-data:/data \
  -e WB_AUTH_REQUIRED=1 \
  old-acquaintance
```

- 必须挂载 `/data` 持久化卷：`memory_v2.db`、`accounts.db`、`kernel.json`、`settings.json` 与 `logs/` 均存于此。
- 对外暴露端口前务必开启 `WB_AUTH_REQUIRED=1` 并配合 HTTPS 反向代理；如需远程访问设置/用户管理接口，请设置 `WB_ADMIN_TOKEN`。

---

## 测试与质量门禁

所有测试均离线运行，不依赖外部真实 API Key：

```bash
# Python 语法与 lint
python -m compileall -q app tests
ruff check --select E9,F63,F7,F82 app tests scripts

# 后端全量测试（14 套核心/安全/架构/角色单测）
python tests/test_pure.py
python -m unittest \
  tests.test_v2_architecture_and_core \
  tests.test_v2_character_roleplay \
  tests.test_v2_chat_service \
  tests.test_v2_tools_and_security \
  tests.test_chat_stream \
  tests.test_password_auth \
  tests.test_identity_transport \
  tests.test_identity_boundaries \
  tests.test_legacy_lifecycle \
  tests.test_settings_and_persona \
  tests.test_secret_hygiene \
  tests.test_memory_accuracy \
  tests.test_memory_check

# 前端契约、构建产物守卫（零 CDN / 无旧演人残留）与 42 项 Node 单测
python tests/test_frontend_contract.py
python tests/test_frontend_build.py
npm ci
npm run typecheck:frontend
npm run build:frontend
npm run test:frontend
```

---

## 目录结构

```text
frontend/                  Plan E React 19 + Vite + Motion + Tailwind v4 前端源码
app/
  config.py                配置加载与重载钩子（Layer 0）
  controllers/             HTTP / SSE 路由与公共依赖（deps / schema / chat / auth / settings / session / search / export / media）
  services/                ChatService、LLM/视觉客户端、鉴权、原子配额、分片后台队列、层健康、媒体暂存
  tools/                   按需感官工具（memory / location / weather / places / media）
  domain/                  记忆治理、沈知微深描内核、12条世界书、未完话头、防注入提示词与双向提炼器
  storage/                 SQLite V2 底座（7 表）与一次性只读 V1 无损迁移
  utils/                   气泡切分、时钟、地理/天气/地点、相似度、TTS、安全 JSON、PWA 图标生成与配置存储
  views/                   Vite 编译静态产物（零外部 CDN）
web.py                     本机 / 局域网（--lan）Web 启动入口
启动旧识.bat               Windows 本机一键启动脚本
启动旧识（手机局域网）.bat  Windows 局域网手机访问一键启动脚本（自动开启认证墙）
tests/                     16 套 Python + 42 项 Node 自动化测试
docs/                      历史架构与设计文档
```

---

## 安全与隐私

- `.env`、`settings.json`、`memory_v2.db*`、`accounts.db*`、`kernel.json*`、`*.bak-*`、`_tmp_media/`、`users/`、`logs/` 均被 `.gitignore` 与 `.dockerignore` 排除，绝不进入仓库或镜像。
- **SSRF 防护**：`watch_video` 在调用 `yt-dlp` 或网页抓取前，会校验初始 URL（仅允许公网 `http` / `https`，拦截回环、私网、链路本地、CGNAT `100.64.0.0/10`、NAT64 与 IPv4 映射地址），并通过禁止自动跟随的预检请求逐跳校验最多 3 次 HTTP 重定向；`ffmpeg` 启用 `-protocol_whitelist file`。因 `yt-dlp` 等外部 CLI 子进程独立解析 DNS，若部署在不可信多租户环境，建议配合容器/出口防火墙共同加固。
- **上传与接口防护**：媒体上传经魔数校验与分块流式字节计数（超限立即返回 `413`）；所有写接口启用同源检查；`/api/healthz` 不泄露本地目录或用户 ID。

---

## 已知限制

- 单机 SQLite 架构，面向个人或小范围信任场景，不支持多节点并发水平写库。
- `watch_video` 本地短视频抽帧依赖系统 `ffmpeg`；未安装时仅支持公开链接元数据/封面解析并给出明确降级说明。
- 四层健康度为进程内实时观测，重启初期显示 `unknown`，待对应层首次运行后更新。
- 对话质感、工具调用准确度与视觉/语音效果取决于所选模型供应商及中转兼容性（吞 `system` 的中转须开启 `WB_SYSTEM_IN_USER`）。

---

## 更新日志与许可

- 详细变更见 [CHANGELOG.md](CHANGELOG.md)。
- 开源许可：MIT，详见 [LICENSE](LICENSE)。
