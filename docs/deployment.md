# Linux 部署与运维

## 1. 推荐服务器

- Ubuntu 22.04/24.04 或其他支持 Docker 的 Linux
- 2 核 CPU、2 GB 内存起步
- 20 GB 可用磁盘
- 正式环境使用固定域名和 HTTPS

## 2. 首次部署

```bash
sudo mkdir -p /opt/student-risk
sudo chown "$USER":"$USER" /opt/student-risk
cd /opt/student-risk
git clone https://github.com/zoujiapeng/cjm-bysj.git .
cp .env.example .env
chmod 600 .env
```

编辑 `.env`：

- 使用不同的数据库密码、Flask 密钥和 JWT 密钥
- 正式环境设置 `SEED_DEMO=false`
- 修改首个管理员用户名和密码
- 设置正式域名到 `CORS_ORIGINS`
- 根据 CPU 核数设置 `GUNICORN_WORKERS`，小型部署建议 2

启动：

```bash
docker compose up -d --build
```

## 3. 检查

```bash
docker compose ps
curl -f http://127.0.0.1:8080/api/health
docker compose logs backend --tail=100
docker compose logs frontend --tail=100
docker compose logs db --tail=100
```

后台健康接口应返回数据库状态 `ok`。

## 4. HTTPS

当前 Compose 内的 Nginx 负责前端静态文件和 API 反向代理。正式环境建议在其前面再放置学校统一网关、Caddy 或宿主机 Nginx，负责：

- TLS 证书
- HTTP 到 HTTPS 跳转
- 域名访问
- 访问频率限制
- 校园网或 VPN 范围控制

正式环境不要直接把 PostgreSQL 端口暴露到公网。

## 5. 日志

```bash
docker compose logs -f --tail=200 backend
docker compose logs -f --tail=200 frontend
docker compose logs -f --tail=200 db
```

数据库中的 `audit_logs` 记录业务操作；Docker 日志记录服务运行和异常。两者用途不同。

## 6. 更新

```bash
git pull
./scripts/backup.sh
docker compose up -d --build
curl -f http://127.0.0.1:8080/api/health
```

当前版本使用幂等 `create_all` 创建缺失表，不会删除已有表。涉及字段修改时，应先备份数据库，并在后续版本引入 Alembic/Flask-Migrate 迁移脚本。

## 7. 备份策略

建议：

- 每天执行一次 `scripts/backup.sh`
- 保留最近 7 个日备份和 4 个周备份
- 备份文件存放在加密磁盘或受控对象存储
- 每月至少执行一次恢复演练
- 不要把备份提交到 Git 仓库

可使用 cron：

```cron
30 2 * * * cd /opt/student-risk && ./scripts/backup.sh >> /var/log/student-risk-backup.log 2>&1
```

## 8. 停机和清理

停止服务但保留数据库：

```bash
docker compose down
```

删除数据库卷会永久删除数据，不要在真实环境执行：

```bash
docker compose down -v
```

## 9. 上线前检查

- `SEED_DEMO=false`
- 所有默认密码均已修改
- HTTPS 正常
- `.env` 权限为 600
- 仅允许必要端口访问
- 学校心理中心联系方式已配置
- 明确紧急预警人工响应人和时限
- 明确谁可以查看敏感随访内容
- 完成备份和恢复测试
- 完成学生知情说明和权限审批
