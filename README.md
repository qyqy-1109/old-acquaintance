# 旧识（old-acquaintance）

> 推窗见光，随时来聊两句。记得你的小事，也留得住安静。

**旧识**是一个运行在本机的轻量、低耦合 AI 陪伴应用。

相比堆叠好感度数值、情绪打分或脚本化表演，旧识选择做减法：用一份精炼的人物内核、一套按需唤醒的生活世界书、一条微信式的连续时间线，以及平时零存在感的感官工具，让对话回到自然、松弛、可长期延续的相处本身。

---

## 产品介绍

### 1. 「晴日青釉 · 杏花暖玉」界面与双端体验
- **两段式「推窗见光」开屏**：打开页面时木格窗缓缓推开、晴光浮尘淡入主画布，随时可轻触跳过，也支持点击顶部灵动岛重放。
- **微信式单一时间线**：以连续聊天流为主轴，搭配顶部动态灵动岛、柔和时间分隔线与极轻工具脚注，将配置与维护收纳进二级抽屉，不打断聊天氛围。
- **桌面与手机端自适应（PWA）**：支持局域网手机浏览器访问并「添加到主屏幕」以独立全屏模式运行；支持粘贴/上传图片与短视频、流式语音朗读；未配置密钥前亦可直接进入**演示模式**浏览完整界面。

### 2. 「沈知微」深描人格与生活世界书
- **极简常驻内核（`kernel.json`）**：默认主角为 25 岁自由绘本插画师**沈知微**，常驻内容只保留人物底色、日常作息、说话质感、情绪脾气与口吻示范，不靠长篇大论强行灌输；也支持用几句话微调角色、粘贴角色卡（含 SillyTavern V2 JSON）或展开细节工坊自由定制。
- **按需唤醒的生活世界（WorldBook）**：她的画室、编辑、发小、楼下夜宵摊、阳台三花猫等生活切片收纳在独立世界书中——平时闲聊完全不占上下文，仅在聊到相关人事物时悄然浮现，同时支持在「回忆 → 共同小本本」里随时查看、修改或添写你们新的共同故事。
- **自然长期记忆**：对话结束后在后台静默整理值得留存的偏好、相处默契、双方近期小事与「最近惦记的事」，跨天聊起来依然接得上话。

### 3. 按需感官能力
平时不主动刷存在感，只在真正聊到时自然调用：
- **回忆检索**：语义向量与关键词混合召回过往记忆与世界书；
- **看图与看视频**：对接独立视觉模型，支持图片、本地短视频与公开视频链接理解；
- **天气与周边**：接入高德服务查询实时天气与附近去处，支持浏览器模糊定位与常驻城市兜底；
- **流式语音朗读**：可选开启语音回复，边生成边播报。

### 4. 本地优先与隐私安全
- 前端静态产物全量本地构建，**零外部 CDN 依赖**，内网离线即可完整运行；
- 所有对话记录、记忆、世界书与密钥均保存在本地目录，不上传至任何第三方托管平台；
- 局域网与对外模式自动启用密码鉴权与同源防护，支持多账号数据隔离。

---

## 系统架构

后端采用**严格六层单向架构**（由 AST 静态测试锁死依赖方向，禁止跨层回指），领域层各核心模块彼此零互引，确保后续修改或扩展任何能力都不会牵一发而动全身。

```mermaid
flowchart TB
    UI["Web / 手机 PWA 前端<br/>React 19 · Vite 6 · Motion · Tailwind v4 · SSE"]
    C["Controllers（接口适配层）<br/>HTTP / SSE 路由 · 请求校验 · 鉴权与同源守卫"]
    S["Services（编排与运行时层）<br/>ChatService 纯编排 · LLM / 视觉运行时 · 账号与分片后台队列"]
    T["Tools（按需感官层）<br/>recall_memory · location · weather · places · view_image · watch_video"]
    D["Domain（纯领域层 · 模块间零互引）<br/>Kernel 角色内核 · World 世界书 · Memory 长期记忆 · Loops 未完话头 · Prompt · Extractor"]
    ST["Storage（持久化层）<br/>SQLite 7 表底座（memory_v2.db）· 一次性只读 V1 无损迁移"]
    U["Config & Utils（基础设施层）<br/>配置加载与热重载 · 时钟 · 气泡切分 · TTS · 地理/天气工具"]

    UI --> C
    C --> S
    S --> T
    S --> D
    T --> D
    D --> ST
    S --> ST
    ST --> U
    D --> U
    T --> U
    S --> U
    C --> U
```

### 记忆与上下文流转

| 层次 | 存储位置 | 注入策略 | 定位 |
|---|---|---|---|
| **角色内核** | `kernel.json` | 每轮精炼常驻 | 她的性格底色、作息习惯、说话口吻与脾气边界 |
| **生活世界书** | `world_entries` | **按需唤醒**（平时 0 Token） | 她的生活人际网、常去地点与你们的共同旧事 |
| **长期记忆与默契** | `memories` | 默契常驻 · 事实按需召回 | 记住的偏好、习惯、双方近况与相处约定 |
| **最近惦记的事** | `open_loops` | 带相对日期轻常驻 · 自动过期 | 近期约好的事与未完话头，了结后自动退场 |
| **对话与滚动回忆** | `messages` / `summaries` | 近窗原文 + 超窗滚动摘要 | 维系连续时间线的自然上下文 |

### 目录结构

```text
frontend/                  前端源码（React 19 + Vite + Motion + Tailwind v4）
app/
  config.py                全局配置与热重载
  controllers/             HTTP / SSE 路由与鉴权依赖
  services/                对话编排、模型运行时、账号、配额与后台队列
  tools/                   按需感官工具集
  domain/                  内核、世界书、记忆治理、话头、提示词与提炼器
  storage/                 SQLite 7 表存储与 V1 无损迁移
  utils/                   基础工具（时钟、气泡、TTS、地理、安全读写）
  views/                   前端静态编译产物（开箱即用，零外部 CDN）
web.py                     Web 服务启动入口
启动旧识.bat               Windows 本机一键启动
启动旧识（手机局域网）.bat  Windows 局域网手机访问启动（自动启用登录墙）
tests/                     全量离线自动化测试与架构守卫
```

---

## 快速开始

环境要求：**Python 3.13+**；如需二次开发前端需 **Node.js >= 22.6**；本地短视频抽帧需安装 **ffmpeg**。

### 1. 本机运行

Windows 可直接双击根目录的 **`启动旧识.bat`**，或通过命令行启动：

```bash
pip install -r requirements.txt
python web.py                     # 默认访问 http://127.0.0.1:8765
```

首次打开浏览器即可在页面内填写模型 API Key（也可参考 [`.env.example`](.env.example) 创建 `.env`），或直接点击「演示模式」先体验界面。

### 2. 手机局域网访问

Windows 可直接双击 **`启动旧识（手机局域网）.bat`**，或运行：

```bash
python web.py --lan               # 监听 0.0.0.0:8765，自动开启认证墙并打印局域网地址
```

先在电脑本机完成首次建号，再用同一局域网下的手机访问控制台输出的地址即可。

### 3. 常用配置项

| 变量 | 说明 |
|---|---|
| `WB_API_KEY` / `WB_BASE_URL` / `WB_MODEL` | 主对话与后台整理模型接口（支持独立拆分 `WB_CHAT_*`） |
| `WB_EMBED_API_KEY` / `WB_EMBED_BASE_URL` | Embedding 向量接口，用于长期记忆与世界书语义检索 |
| `WB_VISION_API_KEY` / `WB_VISION_BASE_URL` / `WB_VISION_MODEL` | 可选，独立视觉模型（看图与看视频） |
| `WB_AMAP_KEY` / `WB_AMAP_CITY` | 可选，高德天气、周边地点与兜底城市 |
| `WB_TTS_ENABLED` / `WB_TTS_API_KEY` | 可选，流式语音朗读 |
| `WB_SYSTEM_IN_USER` | 可选，设为 `1` 以兼容会忽略 `system` 角色的中转/反代接口 |
| `WB_AUTH_REQUIRED` / `WB_ADMIN_TOKEN` | 多用户强制登录墙与远程管理令牌 |

### 4. Docker 部署

```bash
docker build -t old-acquaintance .
docker run -d --name old-acquaintance \
  -p 8765:8765 \
  --env-file .env \
  -v wb-data:/data \
  -e WB_AUTH_REQUIRED=1 \
  old-acquaintance
```

---

## 开发与测试

```bash
# 前端开发与构建
npm ci
npm run dev:frontend
npm run build:frontend
npm run test:frontend

# 后端架构守卫与离线测试
python -m unittest discover -s tests -p "test_*.py"
```

---

## 更新日志与许可

- 版本演进记录见 [CHANGELOG.md](CHANGELOG.md)。
- 本项目基于 [MIT License](LICENSE) 开源。
