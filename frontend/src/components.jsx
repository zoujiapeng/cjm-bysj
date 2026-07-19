import { useEffect } from 'react'
import { NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from './auth'

export const riskLabels = {
  low: '低风险',
  concern: '一般关注',
  high: '重点关注',
  urgent: '紧急复核',
}

export const alertStatusLabels = {
  pending: '待确认',
  confirmed: '已确认',
  following: '跟进中',
  referred: '转介中',
  observing: '持续观察',
  closed: '已关闭',
  false_positive: '误报',
}

export const helpStatusLabels = {
  pending: '待处理',
  contacting: '联系中',
  handled: '已处理',
  closed: '已关闭',
  cancelled: '已撤回',
}

export function formatDate(value, withTime = true) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  }).format(date)
}

export function Loading({ text = '加载中…' }) {
  return <div className="state-box">{text}</div>
}

export function Empty({ text = '暂无数据' }) {
  return <div className="state-box muted">{text}</div>
}

export function Notice({ type = 'info', children }) {
  return <div className={`notice notice-${type}`}>{children}</div>
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  )
}

export function Card({ title, actions, children, className = '' }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card-header">
          <h2>{title}</h2>
          <div>{actions}</div>
        </div>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

export function StatCard({ label, value, hint, tone = '' }) {
  return (
    <div className={`stat-card ${tone ? `stat-${tone}` : ''}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value ?? '-'}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  )
}

export function StatusBadge({ value, label }) {
  const tone = ['urgent', 'high', 'danger', 'pending', 'important'].includes(value)
    ? 'danger'
    : ['concern', 'following', 'contacting', 'observing', 'warning'].includes(value)
      ? 'warning'
      : ['closed', 'handled', 'low', 'published', 'active'].includes(value)
        ? 'success'
        : 'neutral'
  return <span className={`badge badge-${tone}`}>{label || riskLabels[value] || alertStatusLabels[value] || helpStatusLabels[value] || value || '-'}</span>
}

export function DataTable({ columns, rows, keyField = 'id', emptyText = '暂无数据', onRowClick }) {
  if (!rows?.length) return <Empty text={emptyText} />
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((column) => <th key={column.key}>{column.title}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={row[keyField] ?? index} onClick={onRowClick ? () => onRowClick(row) : undefined} className={onRowClick ? 'clickable-row' : ''}>
              {columns.map((column) => (
                <td key={column.key}>{column.render ? column.render(row[column.key], row) : (row[column.key] ?? '-')}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pagination({ pagination, onChange }) {
  if (!pagination || pagination.pages <= 1) return null
  return (
    <div className="pagination">
      <button className="button secondary" disabled={pagination.page <= 1} onClick={() => onChange(pagination.page - 1)}>上一页</button>
      <span>第 {pagination.page} / {pagination.pages} 页，共 {pagination.total} 条</span>
      <button className="button secondary" disabled={pagination.page >= pagination.pages} onClick={() => onChange(pagination.page + 1)}>下一页</button>
    </div>
  )
}

export function Field({ label, required, hint, children }) {
  return (
    <label className="field">
      <span>{label}{required && <b> *</b>}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  )
}

export function Modal({ title, open, onClose, children, wide = false }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (event) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`}>
        <div className="modal-header">
          <h2>{title}</h2>
          <button className="icon-button" onClick={onClose} aria-label="关闭">×</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  )
}

export function ProtectedRoute() {
  const { token, loading } = useAuth()
  const location = useLocation()
  if (loading) return <Loading />
  if (!token) return <Navigate to="/login" replace state={{ from: location }} />
  return <Outlet />
}

export function RoleRoute({ roles }) {
  const { user } = useAuth()
  if (!user || !roles.includes(user.role)) return <Navigate to="/" replace />
  return <Outlet />
}

const staffNav = [
  ['/', '工作台'],
  ['/students', '学生管理'],
  ['/alerts', '风险预警'],
  ['/followups', '随访任务'],
  ['/help-requests', '求助申请'],
  ['/questionnaires', '问卷管理'],
  ['/reports', '统计报表'],
  ['/resources', '心理资源'],
]

const studentNav = [
  ['/', '首页'],
  ['/questionnaires', '心理问卷'],
  ['/help-requests', '求助申请'],
  ['/resources', '心理资源'],
]

export function AppLayout() {
  const { user, logout } = useAuth()
  const nav = user?.role === 'student' ? studentNav : [...staffNav]
  if (['psychologist', 'admin'].includes(user?.role)) nav.push(['/system', '系统管理'])
  nav.push(['/profile', '个人设置'])

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <strong>学生心理风险预警</strong>
          <small>辅助筛查与跟进系统</small>
        </div>
        <nav>
          {nav.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => (isActive ? 'active' : '')}>{label}</NavLink>
          ))}
        </nav>
        <div className="sidebar-user">
          <div><strong>{user?.full_name}</strong></div>
          <small>{user?.role_label}</small>
          <button className="button secondary full" onClick={logout}>退出登录</button>
        </div>
      </aside>
      <main className="main-content">
        {user?.must_change_password && (
          <Notice type="warning">当前账号仍使用初始密码，请尽快在“个人设置”中修改。</Notice>
        )}
        <Outlet />
      </main>
    </div>
  )
}
