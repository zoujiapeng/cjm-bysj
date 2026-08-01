# API 与角色权限

所有内部接口以 `/api` 开头。除健康检查和已发布心理资源外，接口均要求 JWT。

## 公共接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务和数据库健康状态 |
| POST | `/api/auth/login` | 登录 |
| GET | `/api/resources` | 已发布的心理支持资源 |

## 登录用户

| 方法 | 路径 | 角色 |
|---|---|---|
| GET | `/api/auth/me` | 全部 |
| POST | `/api/auth/change-password` | 全部 |
| GET | `/api/dashboard` | 全部，按角色返回不同数据 |
| GET | `/api/notifications` | 全部 |
| PATCH | `/api/notifications/{id}/read` | 全部 |

## 学生与档案

| 方法 | 路径 | 角色 |
|---|---|---|
| GET | `/api/students` | 学生仅本人；辅导员仅负责范围；心理教师/管理员全局 |
| POST | `/api/students` | 心理教师、管理员 |
| GET/PATCH | `/api/students/{id}` | 按数据范围控制 |
| POST | `/api/students/import` | 心理教师、管理员 |
| GET | `/api/students/export` | 辅导员、心理教师、管理员 |
| GET | `/api/students/{id}/timeline` | 辅导员、心理教师、管理员；敏感内容按角色脱敏 |

## 问卷

| 方法 | 路径 | 角色 |
|---|---|---|
| GET | `/api/questionnaires` | 全部；学生只看到开放且属于自己的问卷 |
| POST/PATCH | `/api/questionnaires` | 心理教师、管理员 |
| POST | `/api/questionnaires/{id}/status` | 心理教师、管理员 |
| POST | `/api/questionnaires/{id}/submit` | 学生 |
| GET | `/api/questionnaires/{id}/submissions` | 辅导员、心理教师、管理员 |
| GET | `/api/submissions/mine` | 学生 |
| POST | `/api/assessments/manual` | 辅导员、心理教师 |

## 预警与随访

| 方法 | 路径 | 角色 |
|---|---|---|
| GET | `/api/alerts` | 辅导员、心理教师、管理员 |
| GET/PATCH | `/api/alerts/{id}` | 按数据范围控制 |
| GET | `/api/followups` | 辅导员、心理教师、管理员 |
| POST | `/api/followups` | 辅导员、心理教师 |

## 主动求助

| 方法 | 路径 | 角色 |
|---|---|---|
| GET | `/api/help-requests` | 全部，按角色范围和脱敏规则返回 |
| POST | `/api/help-requests` | 学生 |
| PATCH | `/api/help-requests/{id}` | 学生可撤回；工作人员可处理 |

## 报表和系统管理

| 方法 | 路径 | 角色 |
|---|---|---|
| GET | `/api/reports/overview` | 辅导员、心理教师、管理员 |
| GET | `/api/reports/export` | 辅导员、心理教师、管理员 |
| GET/POST/PATCH | `/api/users` | 查看：心理教师/管理员；写入：管理员 |
| GET/PATCH | `/api/risk-rules` | 心理教师、管理员 |
| POST/PATCH | `/api/resources` | 心理教师、管理员 |
| GET | `/api/audit-logs` | 心理教师、管理员 |
| GET | `/api/system/overview` | 管理员 |

## 返回约定

成功列表：

```json
{
  "items": [],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 0,
    "pages": 0
  }
}
```

错误：

```json
{
  "message": "错误说明",
  "code": "machine_readable_code"
}
```
