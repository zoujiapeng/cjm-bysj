# 基于 React + Flask 的学生心理风险识别预警系统

这是一个面向高校辅导员、心理教师和学生的完整业务系统，覆盖：

> 问卷发布与填写 → 可解释风险评估 → 自动预警 → 人工确认 → 随访或转介 → 持续观察或关闭 → 统计与审计

项目不是医学诊断系统。所有风险等级都用于确定人工工作优先级，不能替代心理咨询、精神科诊断或现场应急处置。

## 1. 项目定位

系统重点解决实际管理问题，而不是只展示一个问卷分数：

- 学生可以完成问卷、查看填写记录、主动求助和获取支持资源。
- 辅导员只能查看自己负责的学生，处理预警并记录后续随访。
- 心理教师可以跨学院复核预警、配置风险规则、管理资源和查看敏感跟进内容。
- 系统管理员负责账号、基础数据和系统状态，但不能查看敏感随访正文及求助正文。
- 所有关键操作均写入审计日志。

前端没有使用复杂 UI 组件库，页面主要由表格、表单和状态流转组成，便于毕业设计阶段阅读、修改和答辩演示。

## 2. 已实现功能

### 学生端

- 登录及强制修改初始密码提示
- 查看开放问卷与历史填写记录
- 完成单选、多选、量表和文本题
- 主动提交一般、重要或紧急求助
- 查看个人求助处理状态并撤回未处理申请
- 查看心理支持与紧急帮助资源
- 不向学生直接展示“高风险”等内部标签

### 辅导员端

- 仅查看本人负责的学生
- 学生搜索、筛选、档案维护与 CSV 导出
- 查看学生评估、预警、随访和求助时间线
- 新增基于实际观察的人工辅助评估
- 处理待确认、跟进中、转介中、观察中等预警状态
- 新增面谈、电话、线上沟通或家校联系随访
- 设置下次随访时间和超期提醒
- 处理学生主动求助
- 查看本人范围内的统计报表

### 心理教师端

- 查看全部学生及全校预警
- 重新指派预警和求助处理人
- 查看敏感随访内容
- 创建、编辑、发布和关闭问卷
- 查看答卷和风险结果
- 配置风险权重、趋势阈值和等级阈值
- 管理心理资源
- 查看系统审计日志和全校统计

### 系统管理员端

- 创建、启用、停用和重置工作人员账号
- 批量导入学生，分配辅导员
- 查看系统运行数量统计
- 管理问卷、规则和公共资源
- 查看审计日志
- 可查看预警元数据，但敏感随访摘要和求助正文自动脱敏

### 风险识别与预警

系统采用可解释的规则组合，不直接输出疾病诊断：

- 问卷得分归一化
- 安全相关关键题直接进入紧急人工复核
- 与上次评估相比明显上升时加分
- 连续多次处于关注区间时加分
- 学生主动求助按紧急程度形成辅助评估
- 所有阈值和权重可在后台配置
- 每次评估保存触发原因和具体因素
- 非低风险评估自动创建或升级开放预警
- 一般关注、重点关注、紧急复核分别生成不同处理期限

## 3. 技术结构

```text
Browser
  │
  ▼
Nginx（React 静态页面 + /api 反向代理）
  │
  ▼
Gunicorn + Flask
  │
  ▼
PostgreSQL
```

主要技术：

- 前端：React、React Router、Axios、Vite
- 后端：Flask、Flask-SQLAlchemy、Flask-JWT-Extended
- 数据库：PostgreSQL；测试环境使用 SQLite
- 部署：Docker Compose、Nginx、Gunicorn
- 测试：Pytest

系统没有引入微服务、Kafka、复杂消息队列或黑盒深度学习模型，整体难度符合本科毕业设计，也便于后续扩展。

## 4. Linux 一键启动

### 4.1 环境要求

- Linux 服务器，推荐 Ubuntu 22.04 或更高版本
- Docker Engine
- Docker Compose v2
- 至少 2 GB 内存

### 4.2 启动演示环境

```bash
git clone https://github.com/zoujiapeng/cjm-bysj.git
cd cjm-bysj
cp .env.example .env
```

编辑 `.env`，至少修改以下配置：

```env
POSTGRES_PASSWORD=随机数据库密码
SECRET_KEY=至少32位随机字符串
JWT_SECRET_KEY=至少32位随机字符串
INITIAL_ADMIN_PASSWORD=新的管理员初始密码
SEED_DEMO=true
```

启动：

```bash
docker compose up -d --build
```

浏览器访问：

```text
http://服务器IP:8080
```

查看状态：

```bash
docker compose ps
docker compose logs -f --tail=200
curl http://127.0.0.1:8080/api/health
```

### 4.3 演示账号

只有 `SEED_DEMO=true` 时才会创建以下账号和示例业务数据：

| 角色 | 用户名 | 密码 |
|---|---|---|
| 系统管理员 | admin | 取决于 `INITIAL_ADMIN_PASSWORD`；未配置时为 `Admin123!` |
| 心理教师 | psych | `Psych123!` |
| 辅导员 | counselor | `Counselor123!` |
| 学生 | student | `Student123!` |

首次登录后应立即修改密码。

### 4.4 真实部署

真实环境必须修改：

```env
SEED_DEMO=false
INITIAL_ADMIN_USERNAME=自定义管理员用户名
INITIAL_ADMIN_PASSWORD=高强度临时密码
CORS_ORIGINS=https://你的正式域名
```

此模式只初始化：

- 首个管理员账号
- 风险规则
- 公共心理支持资源

不会创建示例学生、辅导员、心理教师、问卷、答卷或预警。管理员登录后可在系统中创建工作人员账号，再导入真实学生。

## 5. 本地开发

### 后端

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export DATABASE_URL=sqlite:///student_risk.db
export SECRET_KEY=local-development-secret-key-at-least-32-characters
export JWT_SECRET_KEY=local-development-jwt-key-at-least-32-characters

flask --app wsgi init-db
flask --app wsgi seed --demo
flask --app wsgi run --debug --port 5000
```

### 前端

```bash
cd frontend
npm install
npm run dev
```

Vite 开发服务器默认访问 `http://localhost:5173`，并将 `/api` 代理到 `http://localhost:5000`。

## 6. 测试与编译

后端测试：

```bash
cd backend
python -m pytest
```

当前测试覆盖：

- 学生只能查看自己的档案
- 学生不能访问内部预警接口
- 问卷关键题触发紧急预警
- 辅导员确认预警并创建转介随访
- 管理员查看敏感随访时自动脱敏
- 主动求助自动生成可解释预警
- 风险等级阈值校验

前端生产编译：

```bash
cd frontend
npm install
npm run build
```

也可执行：

```bash
make test-backend
make build-frontend
```

## 7. 业务状态机

预警状态：

```text
待确认
  ├── 已确认 → 跟进中 → 持续观察 → 已关闭
  │              └── 转介中 → 持续观察/跟进中 → 已关闭
  └── 误报
```

求助状态：

```text
待处理 → 联系中 → 已处理 → 已关闭
   └── 学生在尚未处理时可以撤回
```

关闭预警或标记误报时必须填写处理结论。未关闭预警的随访必须设置下一次跟进时间。

## 8. 学生批量导入

支持 `.csv` 和 `.xlsx`。可使用中文或英文列名：

| 字段 | 中文列名 | 英文列名 | 必填 |
|---|---|---|---|
| 学号 | 学号 | student_no | 是 |
| 姓名 | 姓名 | name | 是 |
| 学院 | 学院 | department | 是 |
| 专业 | 专业 | major | 否 |
| 年级 | 年级 | grade | 否 |
| 班级 | 班级 | class_name | 否 |
| 性别 | 性别 | gender | 否 |
| 手机 | 手机/联系电话 | phone | 否 |
| 邮箱 | 邮箱 | email | 否 |
| 辅导员 | 辅导员用户名 | counselor_username | 否 |

导入接口默认跳过已存在学号，并返回逐行错误，不会静默覆盖。

## 9. 权限与隐私设计

- 密码使用 Werkzeug 安全哈希保存，不存储明文密码。
- API 使用 Bearer JWT，不将令牌写入 Cookie。
- 学生只能访问自己的数据。
- 辅导员只能访问本人负责或分配给本人的学生和预警。
- 心理教师可以查看敏感跟进内容。
- 系统管理员不能查看敏感随访摘要和求助正文。
- 查看学生时间线、导出数据、修改预警、规则和账号都会写入审计日志。
- CSV 导出按当前角色权限范围生成。
- 初始化密码要求首次登录后修改。
- 上传文件限制为 5 MB，可通过环境变量调整。

实际投入使用前，学校还应确定数据保存期限、应急联络流程、授权范围、知情说明、备份策略和访问审计制度。

## 10. 数据备份与恢复

备份：

```bash
./scripts/backup.sh
# 或
make backup
```

恢复：

```bash
./scripts/restore.sh backups/student_risk_YYYYMMDD_HHMMSS.sql.gz
# 或
make restore FILE=backups/student_risk_YYYYMMDD_HHMMSS.sql.gz
```

恢复会替换当前数据库，脚本会要求输入 `RESTORE` 二次确认。

## 11. 项目目录

```text
cjm-bysj/
├── backend/
│   ├── app/
│   │   ├── models.py          # 数据模型
│   │   ├── services.py        # 风险引擎、通知与初始化
│   │   ├── api_auth.py        # 登录、通知、公共资源
│   │   ├── api_students.py    # 学生、问卷、答卷、评估
│   │   ├── api_workflow.py    # 工作台、预警、随访、求助
│   │   └── api_admin.py       # 报表、用户、规则、审计
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/pages/
│   ├── src/components.jsx
│   ├── src/api.js
│   ├── nginx/default.conf
│   └── Dockerfile
├── docs/
├── scripts/
├── docker-compose.yml
└── .env.example
```

## 12. 设计边界

本项目有意不实现以下高风险或不适合本科项目的功能：

- 不根据一次问卷自动诊断心理疾病
- 不读取学生私人聊天记录
- 不做人脸情绪识别或摄像头监控
- 不让大模型直接决定风险等级
- 不自动向家长发送敏感结论
- 不把管理员默认设置为可以查看所有心理记录

这些边界既降低误报风险，也使答辩时的系统定位更合理。

## 13. 更多文档

- [Linux 部署与运维](docs/deployment.md)
- [接口与角色权限](docs/api.md)
- [数据模型和风险规则](docs/data-model.md)
- [验收清单与答辩演示流程](docs/acceptance.md)
- [安全说明](SECURITY.md)
