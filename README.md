# 旧识（old-acquaintance） V2.1

一个跑在本机的**低耦合 AI 亲密陪伴应用**：以微信式单一连续时间线、轻量可编辑角色卡（`kernel.json`）与按需多模态感官工具为核心，拒绝浮夸数值状态机与客服工单腔，兼顾活生生的角色沉浸感、可核验长期记忆与严格六层单向架构。

> 单机自用优先，本机默认只监听 `127.0.0.1`。前端全量本地编译、零外部 CDN，离线/内网可完整运行；工具与模型失败显式可见，不假装正常掩盖降级。

---

## 核心特性

### 1. Plan E「晴日青釉 · 杏花暖玉」全新前端
- **技术栈**：React 19 + Vite 6 + Motion 12 + Tailwind CSS v4（源码位于 `frontend/`，编译产物静态落入 `app/views/`，无外部字体或 CDN 依赖）。
- **两段式「推窗见光」开屏**：首屏双开宣纸木格窗 3D 推开，渐显晴窗斜阳、双角水彩枝叶与浮尘微光，浮出「旧识」与实时时段轻语后无缝融进主画布；支持轻触/按键秒跳过、顶部灵动岛随时重放，遵循系统 `prefers-reduced-motion`。
- **灵动交互与亲密单时间线**：顶部暖炭 **Dynamic Island（灵动岛）** 展示角色头像、在线呼吸光点与拟人状态；左侧悬浮液态玻璃三视图胶囊（聊天 / 回忆 / 她）；聊天区采用微信式单一连续时间线（带头像气泡、日期分隔线、极轻工具脚注），工程设置与维护能力统一收拢进二级设置抽屉；支持拖拽与 `Ctrl/Cmd+V` 剪贴板粘贴图片或短视频、`Cmd/Ctrl+K` 翻聊天记录；未填 Key 亦可一键进入**演示模式**体验完整界面。

### 2. 严格六层单向架构（AST 守卫锁死）
- 后端严格划分为 `config / utils → storage → domain → tools → services → controllers` 六层，由 `tests/test_v2_architecture_and_core.py` 的 AST 守卫强制禁止任何向上或跨层反向导入。
- **轻量角色卡与减法红线**：彻底告别 V1 的主动心跳、好感度数值打分、生活线与情绪状态机；角色档案以轻量 `kernel.json`（名字、双向称呼、性格底色、相处方式、对话示例、开场白）维护，对模型只读，内置 4 套角色预设与轻量文本/JSON 一键整理（`POST /api/kernel/parse`）。

### 3. 7 表极简持久化与一次性无损 V1 迁移
- SQLite V2 数据库 `memory_v2.db` 仅保留 7 张核心表：`chat_sessions`、`messages`、`summaries`、`memories`（`fact` / `constraint` 向量检索与软删归档）、`world_entries`（按需召回世界书）、`open_loops`（自动 TTL 退租未完话头）、`meta`。
- 首次启动若检测到旧版 `memory.db` / `world.json` / `personality.json`，自动在单一事务内执行**一次性只读无损迁移**，绝不修改原文件。

### 4. 按需感官工具（Tool Calling）
平时零 Prompt 存在感，仅在对话确实需要时由模型按需调用，并在灵动岛与气泡底部多色脚标中透明呈现：
- `recall_memory`：语义向量 + 中文双字切片词法混合检索长期记忆与世界书；
- `get_location`：优先采用浏览器按需授权的 500m 模糊位置（仅驻留内存），支持城市级脱敏输出与常驻城市兜底；
- `get_weather` / `search_places`：接入高德 Web 服务（内置 WGS-84 → GCJ-02 离线坐标转换）查询实时天气与附近真实地点；
- `view_image` / `watch_video`：由独立视觉模型（`WB_VISION_*`）驱动，支持上传图片、上传短视频（`ffmpeg` 抽帧）与公开视频链接解析（无视觉模型或无 `ffmpeg` 时优雅降级并明确告知原因）。

### 5. 四层运行健康度与多用户安全隔离
- `/api/state` 与 `/api/healthz` 统一汇报 `memory_write`、`summary`、`recall`、`tools` 四层运行状态（`ok` / `empty` / `degraded` / `disabled` / `unknown`）；日志按 `real` / `bench` / `snapshot` / `test` 分源滚动。
- 独立用户目录 `DATA_DIR/users/<id>/`、PBKDF2-HMAC-SHA256 密码哈希、SHA256 令牌鉴权、按 IP + 用户名双重登录限流、同源 CSRF 校验、流式上传限额（超限 `413`）、原子每日轮数配额与远程管理令牌 `WB_ADMIN_TOKEN`。

---

## 架构分层

```text
浏览器（Plan E · React 19 + Vite + Motion + Tailwind v4 · SSE）
        │
controllers   app/controllers/   HTTP / SSE 路由、公共鉴权/同源/流式上传依赖（deps.py）
        │
services      app/services/      ChatService 编排、LLM/视觉客户端、鉴权、原子配额、分片后台队列、媒体暂存
        │
tools         app/tools/         按需感官工具（recall_memory / location / weather / places / view_image / watch_video）
        │
domain        app/domain/        记忆治理、极简内核、世界书、未完话头、提示词防注入边界与提炼器
        │
storage       app/storage/       SQLite V2（BEGIN IMMEDIATE + 嵌套 SAVEPOINT）与一次性只读 V1 迁移
        │
config/utils  app/config.py      配置加载与重载钩子；时钟、气泡切分、地理/天气/地点、TTS、原子 JSON 写入
              app/utils/
```

---

## 快速开始

环境要求：**Python 3.13+**（兼容 3.13 / 3.14）；修改或重新构建前端需要 **Node.js >= 22.6.0**；本地短视频抽帧需要系统已安装 **ffmpeg**（解析公开视频链接还可选装 **yt-dlp**）。

### 1. 启动后端

Windows 用户可直接双击仓库根目录的 **`启动旧识.bat`**（自动选择虚拟环境并拉起浏览器），或手动启动：

```bash
pip install -r requirements.txt
python web.py                     # 默认监听 http://127.0.0.1:8765
```

打开 `http://127.0.0.1:8765`：
- 可直接在首次引导页填写 API Key（保存到本地 `DATA_DIR/settings.json`），也可提前复制 `.env.example` 为 `.env` 配置；
- 暂未配置 Key 时，可直接点击引导页底部的 **「先看看界面（演示模式）」** 浏览完整 Plan E 界面。

### 2. 前端开发与构建

仓库已包含编译好的 `app/views/`，日常启动无需 Node。二次开发 `frontend/` 时：

```bash
npm ci
npm run dev:frontend              # Vite 热更新开发服（默认 :5173，/api 自动代理到 :8765）
npm run typecheck:frontend        # TypeScript 静态类型检查
npm run build:frontend            # 编译静态产物到 app/views/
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
| `WB_EMBED_API_KEY` / `WB_EMBED_BASE_URL` | 是 | Embedding 向量服务（支撑长期记忆与世界书语义召回） |
| `WB_VISION_API_KEY` / `WB_VISION_BASE_URL` / `WB_VISION_MODEL` | 否 | 独立视觉模型（驱动 `view_image` 与 `watch_video`） |
| `WB_AMAP_KEY` / `WB_AMAP_CITY` | 否 | 高德天气与 POI 查询、未授权定位时的常驻城市兜底 |
| `WB_TTS_ENABLED` / `WB_TTS_API_KEY` | 否 | 流式语音朗读（默认复用 `WB_EMBED_API_KEY`） |
| `WB_AUTH_REQUIRED` / `WB_ADMIN_TOKEN` | 否 | 多用户强制鉴权（对外部署必设 `1`）与远程管理接口令牌 |
| `HOST` / `PORT` | 否 | 监听地址与端口（本机默认 `127.0.0.1` / `8765`；Docker 默认 `0.0.0.0`） |

更多可选调优项（`WB_MEDIA_MAX_MB`、`WB_MEDIA_TTL_SEC`、`WB_VIDEO_MAX_DURATION_SEC`、`WB_TOOL_MAX_ROUNDS`、`WB_DAILY_TURNS`、`WB_WORKERS`、`WB_LOG_LEVEL` 等）详见 [`.env.example`](.env.example)。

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

# 后端全量测试（13 个 unittest 套件 + 纯逻辑）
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

# 前端契约、构建产物守卫（零 CDN / 无旧演人残留）与单测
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
frontend/           Plan E React 19 + Vite + Motion + Tailwind v4 前端源码
app/
  config.py         配置加载与重载钩子（Layer 0）
  controllers/      HTTP / SSE 路由与公共依赖（deps / chat / auth / settings / session / search / export / media）
  services/         ChatService、LLM/视觉客户端、鉴权、原子配额、分片后台队列、层健康、媒体暂存
  tools/            按需感官工具（memory / location / weather / places / media）
  domain/           记忆治理、极简内核、世界书、未完话头、提示词与提炼器
  storage/          SQLite V2 底座（7 表）与一次性只读 V1 无损迁移
  utils/            气泡切分、时钟、地理/天气/地点、相似度、TTS、安全 JSON 与配置存储
  views/            Vite 编译静态产物（零外部 CDN）
web.py              本机 Web 启动入口
tests/              Python 与 Node 自动化测试
docs/               历史架构与设计文档
```

---

## 安全与隐私

- `.env`、`settings.json`、`memory_v2.db*`、`accounts.db*`、`kernel.json*`、`_tmp_media/`、`users/`、`logs/` 均被 `.gitignore` 与 `.dockerignore` 排除，绝不进入仓库或镜像。
- **SSRF 防护**：`watch_video` 在调用 `yt-dlp` 或网页抓取前，会校验初始 URL（仅允许公网 `http` / `https`，拦截回环、私网、链路本地、CGNAT `100.64.0.0/10`、NAT64 与 IPv4 映射地址），并通过禁止自动跟随的预检请求逐跳校验最多 3 次 HTTP 重定向；`ffmpeg` 启用 `-protocol_whitelist file`。因 `yt-dlp` 等外部 CLI 子进程独立解析 DNS，若部署在不可信多租户环境，建议配合容器/出口防火墙共同加固。
- **上传与接口防护**：媒体上传经魔数校验与分块流式字节计数（超限立即返回 `413`）；所有写接口启用同源检查；`/api/healthz` 不泄露本地目录或用户 ID。

---

## 已知限制

- 单机 SQLite 架构，面向个人或小范围信任场景，不支持多节点并发水平写库。
- `watch_video` 本地短视频抽帧依赖系统 `ffmpeg`；未安装时仅支持公开链接元数据/封面解析并给出明确降级说明。
- 四层健康度为进程内实时观测，重启初期显示 `unknown`，待对应层首次运行后更新。
- 对话质量、工具调用准确度与视觉/语音效果取决于所选模型供应商能力。

---

## 更新日志与许可

- 详细变更见 [CHANGELOG.md](CHANGELOG.md)。
- 开源许可：MIT，详见 [LICENSE](LICENSE)。
