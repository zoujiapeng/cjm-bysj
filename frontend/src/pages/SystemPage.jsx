import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import {
  Card,
  DataTable,
  Field,
  Loading,
  Modal,
  Notice,
  PageHeader,
  Pagination,
  StatCard,
  StatusBadge,
  formatDate,
} from '../components'

const blankUser = { username: '', full_name: '', role: 'counselor', password: '', phone: '', email: '' }

export default function SystemPage() {
  const { user } = useAuth()
  const tabs = user.role === 'admin' ? ['overview', 'users', 'rules', 'audit'] : ['rules', 'audit']
  const [tab, setTab] = useState(tabs[0])
  const [data, setData] = useState(null)
  const [pagination, setPagination] = useState(null)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [userOpen, setUserOpen] = useState(false)
  const [userForm, setUserForm] = useState(blankUser)
  const [rule, setRule] = useState(null)
  const [ruleForm, setRuleForm] = useState({ enabled: true, weight: 0, configText: '{}' })

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      let response
      if (tab === 'overview') response = await api.get('/system/overview')
      if (tab === 'users') response = await api.get('/users', { params: { page, page_size: 20 } })
      if (tab === 'rules') response = await api.get('/risk-rules')
      if (tab === 'audit') response = await api.get('/audit-logs', { params: { page, page_size: 20 } })
      setData(response.data)
      setPagination(response.data.pagination || null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [tab, page])

  const changeTab = (next) => {
    setPage(1)
    setTab(next)
  }

  const createUser = async (event) => {
    event.preventDefault()
    try {
      await api.post('/users', userForm)
      setUserOpen(false)
      setUserForm(blankUser)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const toggleUser = async (item) => {
    if (!window.confirm(`确认${item.active ? '停用' : '启用'}账号 ${item.username}？`)) return
    try {
      await api.patch(`/users/${item.id}`, { active: !item.active })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const resetPassword = async (item) => {
    const password = window.prompt('请输入新的临时密码（至少8位）', 'Reset123!')
    if (!password) return
    try {
      const response = await api.patch(`/users/${item.id}`, { reset_password: true, new_password: password })
      window.alert(`密码已重置为：${response.data.temporary_password}`)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const openRule = (item) => {
    setRule(item)
    setRuleForm({ enabled: item.enabled, weight: item.weight, configText: JSON.stringify(item.config || {}, null, 2) })
  }

  const saveRule = async (event) => {
    event.preventDefault()
    try {
      const config = JSON.parse(ruleForm.configText || '{}')
      await api.patch(`/risk-rules/${rule.id}`, { enabled: ruleForm.enabled, weight: Number(ruleForm.weight), config })
      setRule(null)
      await load()
    } catch (err) {
      setError(errorMessage(err, '规则保存失败，请检查 JSON 格式和阈值顺序'))
    }
  }

  return (
    <>
      <PageHeader title="系统管理" description="风险规则的修改会影响后续评估，应由心理教师审核并保留操作日志。" />
      {error && <Notice type="danger">{error}</Notice>}
      <div className="tabs">{tabs.map((item) => <button key={item} className={tab === item ? 'active' : ''} onClick={() => changeTab(item)}>{({ overview: '系统概览', users: '用户管理', rules: '风险规则', audit: '审计日志' })[item]}</button>)}</div>
      {loading ? <Loading /> : <>
        {tab === 'overview' && <Overview data={data} />}
        {tab === 'users' && <Users data={data} onCreate={() => setUserOpen(true)} onToggle={toggleUser} onReset={resetPassword} />}
        {tab === 'rules' && <Rules items={data?.items || []} onEdit={openRule} />}
        {tab === 'audit' && <Audit data={data} />}
        <Pagination pagination={pagination} onChange={setPage} />
      </>}

      <Modal title="新增工作人员账号" open={userOpen} onClose={() => setUserOpen(false)}>
        <form className="form-grid one-column" onSubmit={createUser}>
          <Field label="用户名" required><input value={userForm.username} onChange={(e) => setUserForm({ ...userForm, username: e.target.value })} required /></Field>
          <Field label="姓名" required><input value={userForm.full_name} onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })} required /></Field>
          <Field label="角色" required><select value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}><option value="counselor">辅导员</option><option value="psychologist">心理教师</option><option value="admin">系统管理员</option></select></Field>
          <Field label="初始密码" required hint="至少8位"><input type="password" value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} required /></Field>
          <Field label="手机号"><input value={userForm.phone} onChange={(e) => setUserForm({ ...userForm, phone: e.target.value })} /></Field>
          <Field label="邮箱"><input value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} /></Field>
          <div className="modal-actions"><button type="button" className="button secondary" onClick={() => setUserOpen(false)}>取消</button><button className="button primary" type="submit">创建</button></div>
        </form>
      </Modal>

      <Modal title={rule?.name || '编辑规则'} open={Boolean(rule)} onClose={() => setRule(null)}>
        {rule && <form className="form-grid one-column" onSubmit={saveRule}>
          <Notice>{rule.description}</Notice>
          <label className="checkbox"><input type="checkbox" checked={ruleForm.enabled} onChange={(e) => setRuleForm({ ...ruleForm, enabled: e.target.checked })} /> 启用规则</label>
          <Field label="权重"><input type="number" min="0" max="100" value={ruleForm.weight} onChange={(e) => setRuleForm({ ...ruleForm, weight: e.target.value })} /></Field>
          <Field label="配置 JSON"><textarea rows="10" value={ruleForm.configText} onChange={(e) => setRuleForm({ ...ruleForm, configText: e.target.value })} /></Field>
          <div className="modal-actions"><button type="button" className="button secondary" onClick={() => setRule(null)}>取消</button><button className="button primary" type="submit">保存规则</button></div>
        </form>}
      </Modal>
    </>
  )
}

function Overview({ data }) {
  return <div className="stats-grid">
    <StatCard label="用户数" value={data.users} />
    <StatCard label="启用用户" value={data.active_users} />
    <StatCard label="学生数" value={data.students} />
    <StatCard label="问卷数" value={data.questionnaires} />
    <StatCard label="答卷数" value={data.submissions} />
    <StatCard label="评估数" value={data.assessments} />
    <StatCard label="预警数" value={data.alerts} />
    <StatCard label="开放预警" value={data.open_alerts} tone="warning" />
    <StatCard label="审计日志" value={data.audit_logs} />
  </div>
}

function Users({ data, onCreate, onToggle, onReset }) {
  return <Card actions={<button className="button primary" onClick={onCreate}>新增账号</button>}>
    <DataTable rows={data?.items || []} columns={[
      { key: 'username', title: '用户名' },
      { key: 'full_name', title: '姓名' },
      { key: 'role_label', title: '角色' },
      { key: 'active', title: '状态', render: (v) => <StatusBadge value={v ? 'active' : 'inactive'} label={v ? '启用' : '停用'} /> },
      { key: 'last_login_at', title: '最近登录', render: (v) => formatDate(v) },
      { key: 'actions', title: '操作', render: (_, row) => <div className="button-row"><button className="button small secondary" onClick={() => onToggle(row)}>{row.active ? '停用' : '启用'}</button><button className="button small" onClick={() => onReset(row)}>重置密码</button></div> },
    ]} />
  </Card>
}

function Rules({ items, onEdit }) {
  return <Card><DataTable rows={items} columns={[
    { key: 'name', title: '规则' },
    { key: 'code', title: '代码' },
    { key: 'enabled', title: '状态', render: (v) => <StatusBadge value={v ? 'active' : 'inactive'} label={v ? '启用' : '停用'} /> },
    { key: 'weight', title: '权重' },
    { key: 'config', title: '配置', render: (v) => <code>{JSON.stringify(v)}</code> },
    { key: 'actions', title: '操作', render: (_, row) => <button className="button small" onClick={() => onEdit(row)}>编辑</button> },
  ]} /></Card>
}

function Audit({ data }) {
  return <Card><DataTable rows={data?.items || []} columns={[
    { key: 'created_at', title: '时间', render: (v) => formatDate(v) },
    { key: 'user_name', title: '操作人' },
    { key: 'action', title: '动作' },
    { key: 'resource_type', title: '资源类型' },
    { key: 'resource_id', title: '资源编号' },
    { key: 'ip_address', title: 'IP' },
    { key: 'detail', title: '详情', render: (v) => <code>{JSON.stringify(v)}</code> },
  ]} /></Card>
}
