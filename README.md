# 班迹 ClassTrace · 班级工作台系统

班迹 ClassTrace 是一个面向高校班集体的班级事务与协作平台：把班级成员与岗位、通知回执、资料归档、活动全流程、群相册、课表日程、会议纪要、诉求公示、班委工作台和外部平台数据同步集中在一个网页系统中。后端为**单文件 Python 标准库 HTTP 服务 + SQLite**，前端为**原生 JavaScript 单页应用**，无需前端构建工具与数据库服务，开箱即可运行与部署。

- 仓库：<https://github.com/wbydxx/ClassTrace>
- **线上访问地址：<https://classtrace.app.workbuddy.host/?sharecode=SKHLSYMXKU>**
- 访问控制：本站为班级内部工作台，采用**访问口令 + 本人账号**双重验证。打开链接后先输入班长分享的访问口令，再使用班委本人姓名 / 学号登录（老师与助学导师同理）；普通同学账号与无关人员无法进入查看，任何数据接口在未通过口令或未登录时均返回 401。
- 账号与初始密码：班委学生账号使用姓名或学号登录，初始密码为学号后 6 位；辅导员 / 班导师 / 助学导师初始密码为 `hhu@2026`；首次登录后可在左下角修改密码。
- 数据管理员：部署时可配置 `CLASSTRACE_OWNER_ACCOUNT`（默认 `admin`）与 `CLASSTRACE_OWNER_PASSWORD`（或未入库的 `deploy_owner.json`），管理员账号登录后映射为班长身份，保留全部管理权限。
- 部署与数据说明：公开仓库仅附带**脱敏示例种子**（`seed/`，虚拟姓名与占位附件），不含任何真实班级信息；实际运行的线上/本地实例可使用真实班级数据（数据库、上传资料、课表原件、活动照片均位于已 `.gitignore` 的 `data/` 目录），真实数据不会提交到 Git。当前线上实例已加载真实班级数据，仅对班委与老师开放。

## 功能概览

- **首页工作台**：渐变主视觉横幅、班级数据看板、待我处理、最新通知、近期活动、班级相册、班迹时间轴、个人待办、月历（按通知/活动/会议/公示/待办打点，可翻月与选日）、今日课表、常用网址、全局搜索与「＋ 发布」快捷入口。
- **通知公告与回执**：按类别与归口岗位发布通知，自动生成回执名单，支持确认收到、请假、补交材料与截止提醒，可导出回执 CSV。
- **资料文件**：按 11 个分类归口到岗位，多文件上传、在线预览/下载、替换、编辑、删除、可见范围控制，并支持与活动关联归档。
- **活动与资料库归档**：资料库策划书按 10 个类别归档为 37 项活动，按「进行中 / 策划中 / 已归档」展示；活动详情展示关联策划书，资料文件可按活动筛选。
- **相册与 QQ 群相册**：活动相册上传、审核、水印外发；QQ 群相册条目扫描、分类匹配活动并可导入为班级相册。
- **课表与日程**：5 大节 × 7 天周网格，支持切换教学周、导入 `.xls` 课表；按教学周汇总课程、通知截止、活动开始、会议与公示。**课表模块不展示任何来源字段、文字或标识**。
- **班级事务**：成员与岗位管理、会议纪要与决定事项、诉求与建议（实名/匿名回执码）、公示管理、个人待办、班委分岗位工作台。
- **对接平台**：QQ 群相册 / 智慧团建 / PU 口袋校园 / 学校 OA 四个平台支持手工导入、本地清单与 HTTP 中转接口三种接入方式；内置本机 HTTP 中转接口网关（`gateway.py`）提供带令牌校验的标准 JSON 接口，页面支持测试连接、配置保存、一键同步与同步记录。
- **系统管理**：管理设置、数据来源说明、审计日志、修改密码。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.9+（`http.server`、`sqlite3`、`hashlib` 等标准库）单文件 `server.py` |
| 前端 | 原生 HTML / CSS / JavaScript 单页应用（hash 路由，无构建步骤） |
| 数据库 | SQLite（`<数据目录>/classtrace.db`，自动建表、迁移与种子初始化） |
| 图片处理 | Pillow（缩放、去除 EXIF、水印） |
| 课表解析 | xlrd（仅解析旧版 `.xls` 二进制格式） |
| 接口网关 | `gateway.py`（随主服务自动启动于 `127.0.0.1:8770`，也可单独运行） |
| 测试 | `tools/api_smoke.py`（接口端到端断言）、`tools/cdp_check.mjs`（无头 Edge 页面自检）、`tools/ui_readonly_check.mjs`（只读页面一致性核对） |

## 项目结构

```text
ClassTrace/
├── server.py                 # 单文件后端：表结构/迁移/种子、REST 路由、鉴权、文件处理、审计
├── gateway.py                # 本机 HTTP 中转接口网关（QQ 群相册 / 智慧团建 / PU / OA）
├── web/
│   ├── index.html            # 单页应用外壳
│   ├── app.js                # 前端路由、视图、交互与表单
│   └── style.css             # 全站样式与响应式布局
├── seed/                     # 首次启动自动复制到 data/ 的脱敏示例数据
│   ├── imports/              # 班级课表 .xls、活动策划书归档清单与 40 份占位附件
│   └── gateway/              # 四平台接口数据 JSON 与 7 张占位活动照片
├── tools/
│   ├── api_smoke.py          # 323 项接口端到端冒烟测试
│   ├── cdp_check.mjs         # 无头浏览器页面渲染与表单自检
│   ├── ui_readonly_check.mjs # 只读页面与接口一致性核对
│   └── _fx_b64.txt           # 页面自检用测试小图（base64）
├── data/                     # 运行时数据（已 .gitignore：数据库、上传文件、日志等）
├── requirements.txt          # Python 依赖
├── .env.example              # 环境变量示例
├── Dockerfile / .dockerignore
├── Procfile                  # 通用 PaaS / Heroku 风格启动声明
├── .gitignore
└── README.md
```

## 环境要求

- **Python 3.9 及以上**（推荐 3.11 / 3.12）
- Python 依赖：`Pillow>=9.0`、`xlrd>=2.0.1`（见 `requirements.txt`）
- 无需 Node.js 即可运行；仅执行页面自检脚本时需要 Node.js 18+ 与本机 Microsoft Edge
- 操作系统：Windows / Linux / macOS 均可；数据目录需可写

## 本地运行与构建

本项目**没有前端打包或编译步骤**，安装依赖后可直接运行：

```bash
# 1) 安装依赖（建议在虚拟环境中）
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# 2) 启动服务（首次启动自动建库、写入脱敏示例种子数据并复制 seed/ 到 data/）
# 发布副本默认公开只读模式：访客免登录只读，数据管理员凭部署配置登录管理
CLASSTRACE_OWNER_PASSWORD='换成足够长的随机密码' python server.py
# 打开 http://127.0.0.1:8765

# 如需完整成员账号登录模式（学生 / 督导按岗位权限操作）：
CLASSTRACE_PUBLIC_READONLY=0 python server.py

# 3) 可选：单独启动本机 HTTP 中转接口网关（server.py 已自动启动，端口被占用时自动复用）
python gateway.py

# 4) 重置为初始示例数据（会清空数据库与上传文件，请谨慎）
python server.py --reset
```

> 说明：本仓库发布副本的 `server.py` 默认启用**公开只读模式**（`CLASSTRACE_PUBLIC_READONLY=1`）：访客打开首页即可免登录查看、搜索与下载，所有写操作需数据管理员登录；若用于本地完整成员协作，请设置 `CLASSTRACE_PUBLIC_READONLY=0` 或 `CLASSTRACE_ACCESS_MODE=private`。

语法 / 构建校验（提交前执行）：

```bash
python -m py_compile server.py gateway.py tools/api_smoke.py
node --check web/app.js tools/cdp_check.mjs tools/ui_readonly_check.mjs
```

### 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `PORT` | `8765` | HTTP 监听端口；设置该变量时自动绑定 `0.0.0.0`，否则默认 `127.0.0.1` |
| `CLASSTRACE_HOST` | `127.0.0.1`（设置 `PORT` 时为 `0.0.0.0`） | 监听地址，可显式覆盖 |
| `CLASSTRACE_DATA` | `./data` | 数据目录：SQLite 数据库、上传文件、导入与导出文件、网关数据；需持久化时挂载持久磁盘 |
| `CLASSTRACE_PUBLIC_READONLY` | 发布副本 `1` / 本地完整版 `0` | `1` 启用公开只读模式：访客免登录查看 / 查询 / 下载，仅数据管理员可写；`0` 为完整成员登录模式 |
| `CLASSTRACE_ACCESS_MODE` | 无 | 可用 `public`（等同 `CLASSTRACE_PUBLIC_READONLY=1`）或 `private`（等同 `0`） |
| `CLASSTRACE_OWNER_ACCOUNT` | `admin` | 公开只读模式的数据管理员账号 |
| `CLASSTRACE_OWNER_PASSWORD` | 无（公开模式必须配置） | 公开只读模式的数据管理员密码；也可放在部署目录未入库的 `deploy_owner.json`（`{"account":"admin","password":"..."}`） |
| `CLASSTRACE_GATEWAY_HOST` | `127.0.0.1` | 本机中转接口网关监听地址 |
| `CLASSTRACE_GATEWAY_PORT` | `8770` | 本机中转接口网关端口 |
| `CLASSTRACE_GATEWAY_TOKEN` | `classtrace-local-gateway-token` | 网关接口令牌（`Authorization: Bearer <token>` / `X-Gateway-Token` / `?token=`），**生产环境务必改为随机长令牌** |
| `CLASSTRACE_GATEWAY_DATA` | `<数据目录>/gateway` | 网关 JSON 数据与图片目录 |

示例配置见 `.env.example`。

### 数据目录说明

- 运行时数据全部位于 `data/`（已被 `.gitignore` 忽略，不会进入仓库）：`classtrace.db`、`uploads/`（相册原图、展示图、资料文件）、`imports/`、`exports/`、`gateway/`。
- 首次初始化（数据库不存在或 `--reset`）时，`seed/` 中的脱敏示例数据会被复制到 `data/`：班级课表 `.xls`、37 项活动 / 40 份占位策划书附件、四平台网关 JSON 与 7 张占位活动照片。
- 当前脱敏示例数据规模：27 名学生、10 个班委岗位、4 位督导；37 项归档活动（10 类）+ 40 份关联策划书附件；课表 23 条课程 + 4 条备注；同步后 QQ 群相册 7 条、学校 OA 6 条、智慧团建 6 条（新增 5 + 种子 1）、PU 口袋校园 6 条。

## 部署

服务只需要**单个 HTTP 端口**（默认 `8765`）并监听 `0.0.0.0`，直接运行 `python server.py` 即可；本机网关由主进程在后台自动启动（仅监听 `127.0.0.1:8770`），无需额外暴露端口。

### 方式一：托管平台（当前公开演示采用）

1. 推送仓库或上传项目目录到支持 Python HTTP 服务的平台（如 WorkBuddy 应用发布、Railway、Render 等）。
2. 构建命令：`pip install -r requirements.txt`；启动命令：`python server.py`；端口读取平台注入的 `PORT`。
3. 若平台不注入 `PORT`，请设置 `PORT=8765` 或 `CLASSTRACE_HOST=0.0.0.0`。
4. **公开只读与管理员配置**：发布副本默认 `CLASSTRACE_PUBLIC_READONLY=1`。请为数据管理员设置足够长的随机密码：在平台环境变量中配置 `CLASSTRACE_OWNER_PASSWORD`（可选 `CLASSTRACE_OWNER_ACCOUNT`，默认 `admin`），或提供未入库的 `deploy_owner.json`。访客无需任何账号；管理员通过首页「管理员登录」进入。
5. 需要持久化数据时，将 `CLASSTRACE_DATA` 指向持久化磁盘目录；服务端 SQLite 与上传目录保存管理员修改，重启后仍可加载。

公开演示环境即按此方式部署，地址：<https://classtrace.app.workbuddy.host/?sharecode=SKHLSYMXKU>。该环境默认以公开只读模式运行：访客打开即只读查看与查询，数据管理员登录后可管理。

### 方式二：Docker

```bash
docker build -t classtrace .
docker run -d --name classtrace -p 8765:8765 -v classtrace_data:/app/data classtrace
# 访问 http://127.0.0.1:8765
```

生产环境建议通过环境变量覆盖默认网关令牌与数据管理员密码：`-e CLASSTRACE_GATEWAY_TOKEN=<随机长令牌> -e CLASSTRACE_OWNER_PASSWORD=<随机长密码>`。Docker 镜像中发布副本同样默认公开只读模式，完整成员模式请加 `-e CLASSTRACE_PUBLIC_READONLY=0`。

### 方式三：通用 PaaS / Procfile

仓库根目录的 `Procfile` 已声明 `web: python server.py`，平台注入 `PORT` 后即可直接启动。

## 测试与验证

先在本地启动服务（默认 `http://127.0.0.1:8765`），再执行：

```bash
# 1) 接口冒烟：323 项端到端断言（登录、权限、成员岗位、通知回执、资料归档、活动、相册、群相册、课表、工作台、看板与日历、四平台网关同步、审计）
SMOKE_PORT=8765 python tools/api_smoke.py

# 2) 页面自检：无头 Edge 渲染 30 条路由 + 表单真实提交，截图输出到 data/shots/
CT_BASE=http://127.0.0.1:8765 node tools/cdp_check.mjs

# 3) 只读一致性核对：逐项比对页面卡片数、类别计数、资料行数与各接口数据
CT_BASE=http://127.0.0.1:8765 node tools/ui_readonly_check.mjs
```

验证结论（发布前实测）：

- 公开只读模式的访问控制实测：访客免登录即可读取首页看板、活动 37 项、资料 41 份（关联活动 40 份，可下载/预览）、课表 23 条 + 4 条备注、成员名录、会议、公示、日历与链接等只读数据；所有写接口（发布/上传/编辑/删除/同步等 13 类）未登录一律返回 `403 READ_ONLY`，敏感接口（工作台、管理、集成令牌、群相册原始数据、PU/智慧团建记录等）一律 403；成员、督导演示账号在公开模式下不能登录。
- 数据管理员说明：数据管理员账号在公开模式下可登录并执行全部写操作（发布、编辑、上传、同步、配置等），`/api/me/password` 在公开模式下关闭；退出登录后恢复访客身份。隔离端口上以私有模式运行冒烟测试为 **323 项通过、0 失败**。
- 页面自检（无头浏览器）：访客状态下 14 条路由均可正常渲染、无「加载失败/页面不存在」，无任何编辑/发布按钮，顶部显示「访客只读」横幅；管理员登录后进入完整班长界面（可发布、可上传），退出后回到访客首页；移动端 414px 横幅正常，全程 0 个 JS 错误。
- 课表相关接口与页面不返回、不展示任何来源字段或文字。

> 提示：冒烟测试会创建并清理测试数据，建议在独立数据目录或临时副本上执行，正式数据请先备份 `data/`。

## 访问控制配置

除环境变量外，可在部署目录放置**不入库**的 `deploy_access.json`（优先级低于环境变量）：

```json
{
  "public_readonly": false,
  "access_code": "访问口令（请使用足够长的随机字符串）",
  "login_scope": "committee"
}
```

- `public_readonly`：`true` 为公开只读（访客可看、仅数据管理员可写）；`false` 为受保护的完整模式（需登录）。
- `access_code`：访问口令门禁。启用后所有数据接口均要求 `ct_gate` Cookie，未通过验证时 `/api/login-info` 不返回任何班级或成员信息；分享链接可带 `?gate=访问口令` 自动通过验证并从地址栏移除口令参数。
- `login_scope`：`committee` 仅允许在岗班委与督导（老师 / 助学导师）登录；`all` 允许全部成员登录。推荐 `committee`。
- 对应环境变量：`CLASSTRACE_ACCESS_CODE`、`CLASSTRACE_LOGIN_SCOPE`、`CLASSTRACE_PUBLIC_READONLY`、`CLASSTRACE_OWNER_ACCOUNT`、`CLASSTRACE_OWNER_PASSWORD`。

## 安全与数据说明

- `.gitignore` 已排除 `data/`、SQLite 文件、上传文件、截图、日志、`__pycache__`、备份文件、虚拟环境以及 `.env`、`deploy_owner.json`、`deploy_access.json` 等敏感/临时内容。
- 仓库中的 `seed/` 为脱敏示例数据：成员姓名、学号、督导称呼均为虚拟值，活动策划书附件为占位 Word/PDF 文件，活动照片为程序生成的渐变占位图，不包含真实人物照片与真实策划书内容。
- 页面保存的对接平台令牌只存于后端数据库，接口不回显；生产环境请通过 `CLASSTRACE_GATEWAY_TOKEN` 覆盖默认演示令牌。
- 本仓库为公开分享版本，默认以 **公开只读模式** 运行：任何获得链接的访客无需登录即可查看全部公开数据，但服务端会拒绝一切写操作，且隐藏成员/督导登录入口与初始密码提示，避免他人修改或覆盖数据。
- 数据管理员账号仅通过环境变量 `CLASSTRACE_OWNER_ACCOUNT`（默认 `admin`）与 `CLASSTRACE_OWNER_PASSWORD` 配置，未配置密码时管理员登录返回 `503 OWNER_NOT_CONFIGURED`；请勿把真实密码写入仓库文件或提交到 Git。
- 如需恢复完整的多成员登录模式（学生用学号后 6 位、督导用初始密码登录），启动时设置 `CLASSTRACE_PUBLIC_READONLY=0`，并将该实例置于可信的内网/本地环境，不要直接公开到互联网。

## 线上访问地址

**<https://classtrace.app.workbuddy.host/?sharecode=SKHLSYMXKU>**

- 班委与老师：打开链接 → 输入班长分享的访问口令 → 使用本人姓名 / 学号及初始密码登录；登录后按岗位职责使用对应功能。
- 数据管理员：使用 `CLASSTRACE_OWNER_ACCOUNT` / `CLASSTRACE_OWNER_PASSWORD`（或 `deploy_owner.json`）配置的账号在登录页登录，获得班长全部权限。
- 访问口令与管理员密码不写入仓库，请由班长单独告知班委与老师，并定期更换；如发现泄露可修改 `deploy_access.json` 中的 `access_code` 后重新发布。
