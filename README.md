# 赛球仓 · 网球巡回赛场次球罐分配

湾线区域巡回赛在三块教学赛场排班，由球仓管理员与场边裁判配合。仓库曾把破封球罐与已抽样球误发给下一场，比赛条件改变后缺少回弹记录，换球手记也常填错场次。项目跟踪球罐及未开封证据、批次实测、场次逐盘领用和现场换球链。回弹要求为演示赛事内部范围，样例均为合成数据。

| 角色 | 操作 |
|---|---|
| operator | 录入库存封条证据和抽样数据、排场、算批次回弹、登记开罐和换球事件 |
| admin | 新增批次和序号罐、签逐盘领用或同盘换球 |
| viewer | 查罐和批次证据、回弹结果与场次消费链 |

## 当班剧本

1. 08:40 记录 `BL-ROUND` 的三只破封抽样罐，共 27 条 254 cm 高度落球观察。
2. 08:49 仓管确认 `CAN-101`、`CAN-102` 原厂罐封，保留独立未开罐记录。
3. 09:00 给 `BAY-01` 安排三盘赛，代表性开罐时长 60 分钟，相对湿度 55%。
4. 09:05 运行同批次高斯过程估计，核对预测区间在内部 135–151 cm 范围内。
5. 09:10 主管按第一盘签发 `CAN-101`，无对应原厂封证的 `CAN-103` 被拒领。
6. 09:12 场上裁判确认罐封 `F-101`，登记本场开封。
7. 09:25 球沾水，主裁登记事件。主管用未开罐证据把 `CAN-102` 发到同场同盘。
8. 09:30 签收替补罐封 `F-102`，耗用链保留原罐、替补罐与赛事归属。

seed 预置三场地、三批号、罐封证书以及正常和塌软两组回弹校样。场次、见证和更换由 API 写入。

## 下一站逐罐复核

上一站六只留样罐共用一只批次高斯过程，18 组读数落到 135–151 cm 内部区间外：整池回归把低回弹罐估高、高回弹罐估低。新流程给每只留样罐单独拟合一只固定核高斯过程，只用该罐自己的读数，逐罐判定 ±1.96σ 区间是否完整落在 135–151 cm 内，不再把高低罐拉向批次均值。

- `POST /lot-rechecks` 入队一次复核：带 `match` 时取该场次的开封时长与湿度；不带 `match` 时必须给 `target_open_minutes`、`target_humidity_pct`，用于无场次的整罐复核记录。
- 六只留样罐逐只出证据，至少五只落在各自区间内（且至少六只受检）才 `qualified`；读数不足、目标超出该罐实验覆盖、区间越界分别记为 `insufficient_readings`、`outside_coverage`、`outside_interval`，缺罐按失败计入而不是剔除。
- 同一 `match + lot` 一旦有复核在跑，旧资格立即失效，旧 GP 链路也不能再发罐；复核完成后追加一条新资格，历史行标记 `superseded` 保留不删。已签领的 `can_allocations` 不受影响。
- `GET /candidate-lots?surface=hard&transfer_minutes=120&deadline_minutes=90` 按"复核合格、是否在手、是否整罐复核"排序候选批，并标记邻站调货（120 分钟）能否赶上 90 分钟窗口。
- `GET /matches/{code}/lot-qualifications` 按场次回读每条资格所用的逐罐证据、证据哈希、目标条件和该批实际发出的罐；`GET /ball-lots/{lot}/rechecks` 读批次全部复核历史。
- 600 条落球、40 只罐的复核在 `python -m scripts.benchmark_recheck` 下 p95 远低于 4 秒、峰值内存低于 512 MiB；`python -m scripts.seed_rechecks` 可单独补装候选批的整罐复核记录。

## 启动

```sh
cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

`docker compose port gateway 80` 查询网关地址。`GET /health` 检查服务，`GET /openapi.json` 查请求契约。 `POST /auth/login` 接收 `username`、`password` 并返回 Bearer Token。演示账号是 `admin`、`operator`、`viewer`，对应密码为 `admin-wangxu-demo`、`operator-wangxu-demo`、`viewer-wangxu-demo`。

值班人员从 `GET /ball-stock` 核对罐封，`POST /matches` 建场次，`POST /matches/{code}/lot-qualifications` 指定批号，轮询 `GET /jobs/{id}` 后由主管用 `POST /matches/{code}/sets/{set_number}/cans` 按盘发球。裁判填写领用记录的 `/opening` 和 `/incidents`。主管完成 `/replacement` 后，`GET /matches/{code}/consumption` 读该场消耗链。

| 部件 | 职责 |
|---|---|
| Python 3.12 / FastAPI | 库存、赛事与消耗签收 |
| scikit-learn | 高斯过程均值和不确定性 |
| PostgreSQL | 罐证、作业、盘位及换球 |
| Redis | worker 心跳 |
| Nginx | HTTP 网关 |
| Compose | 五服务生命管理 |

`.env.example` 提供三个宿主端口、凭据示例、JWT 密钥与种子开关。初次种子可覆盖 `DEMO_ADMIN_PASSWORD`、`DEMO_OPERATOR_PASSWORD`、`DEMO_VIEWER_PASSWORD`；用 `SEED_DEMO=false` 关闭自动演示。本地在 `backend/` 安装 `requirements.txt` 后，通过 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`PROJECT_ID` 连接本地服务，运行 `uvicorn main:app` 和 `python -m core.queue_worker`。

## 模型

至少三只抽样罐和 12 条固定落高读数，为开罐累计分钟及相对湿度拟合标准化特征。固定 RBF 与白噪声核训练高斯过程，求该场次的回弹均值与标准差。均值的 ±1.96 个模型标准差完整落在内部区间才建议领用。缺失试验、变量不独立或超过观测范围时保留拒绝，清晰区分物理开封证和批次模型。新增弹跳证据会使旧资格失效，保留该作业历史。

逐罐复核（`domain/can_recheck.py`）不复用整池模型：每只留样罐单独训练一只同样固定核的高斯过程，独立给出均值、标准差和区间，低回弹与高回弹罐各自保留自己的水平。批次结论只做 5-of-6 计数，不用任何跨罐均值或收缩；读数少于 4 条的罐给不出自己的模型，按失败计数。复核编排、并发失效与候选批排序在 `domain/recheck_jobs.py`，路由在 `domain/recheck_routes.py`，表结构见迁移 040。

`backend/domain/` 包含仓库、实验、赛事和现场消费，`backend/migrations/` 建领域记录。场地面、罐类别和换球原因在 `domain/contracts.py` 定义，对应迁移 010 和 030。MIT License，见 [LICENSE](LICENSE)。

## 目录结构

```text
├── backend/                     FastAPI 应用、业务处理和后台任务
│   ├── main.py                  应用入口，注册 API 路由并在启动时执行数据库迁移
│   ├── Dockerfile               构建 API 和 worker 共用的 Python 镜像
│   ├── requirements.txt         Python 依赖清单
│   ├── core/                    运行配置、权限、数据库、审计与任务队列
│   │   ├── config.py            读取数据库、Redis 和应用运行配置
│   │   ├── auth_routes.py       登录和身份查询接口
│   │   ├── jobs.py              后台任务入队与状态查询
│   │   └── queue_worker.py      从 PostgreSQL 取任务，执行后记录结果并更新 Redis 心跳
│   ├── domain/                  球罐库存、回弹抽检、场次领用与现场换球
│   │   ├── routes.py            业务 API 的路由入口
│   │   ├── bounce_lab.py        记录抽样罐的回弹观测
│   │   ├── bounce_predictor.py  用台架观测估计比赛条件下的回弹
│   │   ├── allocations.py       按场次安排球罐领用
│   │   ├── ball_changes.py      保存场边逐次换球记录
│   │   ├── tasks.py             为 worker 注册本项目的异步任务
│   │   └── seed.py              准备业务演示数据
│   ├── migrations/              按编号执行的 PostgreSQL 迁移，覆盖球罐仓储、回弹观测和场次耗用
│   │   └── 001_core.sql         创建账号、审计事件和任务队列表
│   └── scripts/                 演示环境初始化命令
│       └── seed_demo.py         初始化演示账号并导入业务样例
├── gateway/                     Nginx 网关配置
│   └── default.conf             转发 HTTP 请求到 API，并限制登录频率
├── .env.example                 本地启动所需的环境变量示例
└── docker-compose.yml           编排网关、API、worker、PostgreSQL 与 Redis
```
