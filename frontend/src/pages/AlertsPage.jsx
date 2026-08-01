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
  StatusBadge,
  formatDate,
} from '../components'

const nextStatusOptions = {
  pending: ['confirmed', 'false_positive'],
  confirmed: ['following', 'referred', 'observing', 'closed', 'false_positive'],
  following: ['referred', 'observing', 'closed'],
  referred: ['following', 'observing', 'closed'],
  observing: ['following', 'referred', 'closed'],
  closed: [],
  false_positive: [],
}

const statusName = {
  confirmed: '确认预警', following: '跟进中', referred: '转介中', observing: '持续观察',
  closed: '关闭', false_positive: '标记误报',
}

const blankFollowup = {
  contact_method: '面谈', summary: '', observed_status: '需要关注', action: '继续跟进',
  next_followup_at: '', confidential: true, notify_student: false, resolution: '',
}

export default function AlertsPage() {
  const { user } = useAuth()
  const canFollow = ['counselor', 'psychologist'].includes(user.role)
  const canAssign = ['psychologist', 'admin'].includes(user.role)
  const [rows, setRows] = useState([])
  const [pagination, setPagination] = useState(null)
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ q: '', level: '', status: '', overdue: false })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)
  const [updateForm, setUpdateForm] = useState({ status: '', assigned_to: '', due_at: '', resolution: '' })
  const [followup, setFollowup] = useState(blankFollowup)
  const [assignees, setAssignees] = useState([])

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const response = await api.get('/alerts', { params: { ...filters, overdue: filters.overdue ? 'true' : undefined, page, page_size: 20 } })
      setRows(response.data.items)
      setPagination(response.data.pagination)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [page])
  useEffect(() => {
    if (!canAssign) return
    Promise.all([
      api.get('/users', { params: { role: 'counselor', page_size: 100 } }),
      api.get('/users', { params: { role: 'psychologist', page_size: 100 } }),
    ]).then(([a, b]) => setAssignees([...a.data.items, ...b.data.items])).catch(() => {})
  }, [canAssign])

  const search = (event) => {
    event.preventDefault()
    setPage(1)
    load()
  }

  const openDetail = async (row) => {
    setError('')
    try {
      const response = await api.get(`/alerts/${row.id}`)
      const item = response.data
      setSelected(item)
      setUpdateForm({
        status: '',
        assigned_to: item.assigned_to || '',
        due_at: item.due_at ? new Date(item.due_at).toISOString().slice(0, 16) : '',
        resolution: item.resolution || '',
      })
      setFollowup(blankFollowup)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const saveAlert = async (event) => {
    event.preventDefault()
    const body = {}
    if (updateForm.status) body.status = updateForm.status
    if (canAssign) body.assigned_to = updateForm.assigned_to ? Number(updateForm.assigned_to) : null
    body.due_at = updateForm.due_at || null
    if (updateForm.resolution) body.resolution = updateForm.resolution
    if (['closed', 'false_positive'].includes(updateForm.status) && !updateForm.resolution.trim()) {
      setError('关闭或标记误报时必须填写处理结论')
      return
    }
    try {
      await api.patch(`/alerts/${selected.id}`, body)
      await openDetail(selected)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const addFollowup = async (event) => {
    event.preventDefault()
    setError('')
    if (followup.action !== '关闭预警' && !followup.next_followup_at) {
      setError('未关闭预警时必须设置下次跟进时间')
      return
    }
    try {
      await api.post('/followups', { ...followup, alert_id: selected.id })
      setFollowup(blankFollowup)
      await openDetail(selected)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const columns = [
    { key: 'student_no', title: '学号' },
    { key: 'student_name', title: '学生' },
    { key: 'department', title: '学院' },
    { key: 'level', title: '等级', render: (v) => <StatusBadge value={v} /> },
    { key: 'status', title: '状态', render: (v) => <StatusBadge value={v} /> },
    { key: 'assignee_name', title: '处理人' },
    { key: 'due_at', title: '处理期限', render: (v, row) => <span className={row.overdue ? 'text-danger' : ''}>{formatDate(v)}{row.overdue ? '（超期）' : ''}</span> },
    { key: 'created_at', title: '创建时间', render: (v) => formatDate(v) },
  ]

  return (
    <>
      <PageHeader title="风险预警" description="按紧急程度和处理期限排序，预警必须经过人工复核后处置。" />
      {error && <Notice type="danger">{error}</Notice>}
      <Card>
        <form className="filter-row" onSubmit={search}>
          <input placeholder="学号、姓名或标题" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
          <select value={filters.level} onChange={(e) => setFilters({ ...filters, level: e.target.value })}>
            <option value="">全部等级</option><option value="concern">一般关注</option><option value="high">重点关注</option><option value="urgent">紧急复核</option>
          </select>
          <select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
            <option value="">全部状态</option><option value="pending">待确认</option><option value="confirmed">已确认</option><option value="following">跟进中</option><option value="referred">转介中</option><option value="observing">持续观察</option><option value="closed">已关闭</option><option value="false_positive">误报</option>
          </select>
          <label className="checkbox"><input type="checkbox" checked={filters.overdue} onChange={(e) => setFilters({ ...filters, overdue: e.target.checked })} /> 仅看超期</label>
          <button className="button primary" type="submit">查询</button>
        </form>
        {loading ? <Loading /> : <DataTable columns={columns} rows={rows} onRowClick={openDetail} />}
        <Pagination pagination={pagination} onChange={setPage} />
      </Card>

      <Modal title={selected ? `预警 #${selected.id} · ${selected.student_name}` : '预警详情'} open={Boolean(selected)} onClose={() => setSelected(null)} wide>
        {selected && <div className="detail-sections">
          {selected.level === 'urgent' && <Notice type="danger">该记录为紧急人工复核等级。系统不能替代现场评估，应按学校应急流程尽快联系并确认学生安全。</Notice>}
          <div className="stats-grid compact">
            <div><strong>风险等级</strong><br /><StatusBadge value={selected.level} /></div>
            <div><strong>当前状态</strong><br /><StatusBadge value={selected.status} /></div>
            <div><strong>处理人</strong><br />{selected.assignee_name || '未分配'}</div>
            <div><strong>处理期限</strong><br />{formatDate(selected.due_at)}</div>
          </div>
          <Card title="触发原因">
            <p className="pre-wrap">{selected.reason_summary}</p>
            {selected.assessment && <>
              <h3>评估因素</h3>
              <pre className="json-box">{JSON.stringify(selected.assessment.factors, null, 2)}</pre>
            </>}
          </Card>
          <Card title="预警处理">
            <form className="form-grid" onSubmit={saveAlert}>
              <Field label="变更状态"><select value={updateForm.status} onChange={(e) => setUpdateForm({ ...updateForm, status: e.target.value })}><option value="">保持不变</option>{(nextStatusOptions[selected.status] || []).map((status) => <option key={status} value={status}>{statusName[status]}</option>)}</select></Field>
              {canAssign && <Field label="处理人"><select value={updateForm.assigned_to} onChange={(e) => setUpdateForm({ ...updateForm, assigned_to: e.target.value })}><option value="">未分配</option>{assignees.map((item) => <option key={item.id} value={item.id}>{item.full_name}（{item.role_label}）</option>)}</select></Field>}
              <Field label="处理期限"><input type="datetime-local" value={updateForm.due_at} onChange={(e) => setUpdateForm({ ...updateForm, due_at: e.target.value })} /></Field>
              <Field label="处理结论" hint="关闭或误报时必填"><textarea rows="3" value={updateForm.resolution} onChange={(e) => setUpdateForm({ ...updateForm, resolution: e.target.value })} /></Field>
              <div className="form-actions"><button className="button primary" type="submit">保存处理状态</button></div>
            </form>
          </Card>

          {canFollow && !['closed', 'false_positive'].includes(selected.status) && <Card title="新增随访记录">
            <form className="form-grid" onSubmit={addFollowup}>
              <Field label="联系方式" required><select value={followup.contact_method} onChange={(e) => setFollowup({ ...followup, contact_method: e.target.value })}><option>面谈</option><option>电话</option><option>线上沟通</option><option>家校联系</option></select></Field>
              <Field label="观察状态" required><select value={followup.observed_status} onChange={(e) => setFollowup({ ...followup, observed_status: e.target.value })}><option>状态稳定</option><option>需要关注</option><option>需要重点关注</option><option>需紧急处理</option></select></Field>
              <Field label="处置动作" required><select value={followup.action} onChange={(e) => setFollowup({ ...followup, action: e.target.value })}><option>继续跟进</option><option>持续观察</option><option>转介心理中心</option><option>关闭预警</option></select></Field>
              <Field label="下次跟进时间"><input type="datetime-local" value={followup.next_followup_at} onChange={(e) => setFollowup({ ...followup, next_followup_at: e.target.value })} /></Field>
              <Field label="沟通摘要" required><textarea rows="4" value={followup.summary} onChange={(e) => setFollowup({ ...followup, summary: e.target.value })} required /></Field>
              {followup.action === '关闭预警' && <Field label="关闭结论"><textarea rows="3" value={followup.resolution} onChange={(e) => setFollowup({ ...followup, resolution: e.target.value })} /></Field>}
              <label className="checkbox"><input type="checkbox" checked={followup.confidential} onChange={(e) => setFollowup({ ...followup, confidential: e.target.checked })} /> 敏感记录（仅负责辅导员和心理教师可见）</label>
              <label className="checkbox"><input type="checkbox" checked={followup.notify_student} onChange={(e) => setFollowup({ ...followup, notify_student: e.target.checked })} /> 向学生发送不含内部评估内容的安排通知</label>
              <div className="form-actions"><button className="button primary" type="submit">保存随访</button></div>
            </form>
          </Card>}

          <Card title="随访历史">
            <DataTable rows={selected.followups || []} columns={[
              { key: 'created_at', title: '记录时间', render: (v) => formatDate(v) },
              { key: 'counselor_name', title: '记录人' },
              { key: 'contact_method', title: '方式' },
              { key: 'observed_status', title: '观察状态' },
              { key: 'action', title: '动作' },
              { key: 'summary', title: '摘要' },
              { key: 'next_followup_at', title: '下次跟进', render: (v) => formatDate(v) },
            ]} />
          </Card>
        </div>}
      </Modal>
    </>
  )
}
