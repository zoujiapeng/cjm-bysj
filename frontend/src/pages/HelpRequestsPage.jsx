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

const blankRequest = {
  subject: '', content: '', urgency: 'normal', preferred_contact: 'phone', consent_to_contact: true,
}

export default function HelpRequestsPage() {
  const { user } = useAuth()
  const isStudent = user.role === 'student'
  const canAssign = ['psychologist', 'admin'].includes(user.role)
  const canWriteNote = ['counselor', 'psychologist'].includes(user.role)
  const [rows, setRows] = useState([])
  const [pagination, setPagination] = useState(null)
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ status: '', urgency: '' })
  const [form, setForm] = useState(blankRequest)
  const [selected, setSelected] = useState(null)
  const [updateForm, setUpdateForm] = useState({ status: '', assigned_to: '', handling_note: '' })
  const [assignees, setAssignees] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      const response = await api.get('/help-requests', { params: { ...filters, page, page_size: 20 } })
      setRows(response.data.items)
      setPagination(response.data.pagination)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [page, filters.status, filters.urgency])
  useEffect(() => {
    if (!canAssign) return
    Promise.all([
      api.get('/users', { params: { role: 'counselor', page_size: 100 } }),
      api.get('/users', { params: { role: 'psychologist', page_size: 100 } }),
    ]).then(([a, b]) => setAssignees([...a.data.items, ...b.data.items])).catch(() => {})
  }, [canAssign])

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      const response = await api.post('/help-requests', form)
      setMessage(`${response.data.message} ${response.data.safety_notice}`)
      setForm(blankRequest)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const cancelRequest = async (item) => {
    if (!window.confirm('确认撤回该求助申请？')) return
    try {
      await api.patch(`/help-requests/${item.id}`, { status: 'cancelled' })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const openDetail = (item) => {
    setSelected(item)
    setUpdateForm({ status: '', assigned_to: item.assigned_to || '', handling_note: item.handling_note || '' })
  }

  const update = async (event) => {
    event.preventDefault()
    const body = {}
    if (updateForm.status) body.status = updateForm.status
    if (canAssign) body.assigned_to = updateForm.assigned_to ? Number(updateForm.assigned_to) : null
    if (canWriteNote) body.handling_note = updateForm.handling_note
    try {
      const response = await api.patch(`/help-requests/${selected.id}`, body)
      setSelected(response.data)
      setUpdateForm({ status: '', assigned_to: response.data.assigned_to || '', handling_note: response.data.handling_note || '' })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  if (isStudent) {
    return (
      <>
        <PageHeader title="求助申请" description="可主动联系学校老师。系统不是紧急救援渠道。" />
        {error && <Notice type="danger">{error}</Notice>}
        {message && <Notice type="success">{message}</Notice>}
        <Notice type="warning">如你现在感到无法保证自身安全，请立即联系身边可信任的人、学校值班人员、当地急救或直接前往急诊。</Notice>
        <div className="two-column">
          <Card title="提交新的求助">
            <form className="form-grid one-column" onSubmit={submit}>
              <Field label="主题" required><input value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required /></Field>
              <Field label="具体情况" required><textarea rows="7" value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} required /></Field>
              <Field label="紧急程度" required><select value={form.urgency} onChange={(e) => setForm({ ...form, urgency: e.target.value })}><option value="normal">一般，希望近期联系</option><option value="important">重要，希望尽快联系</option><option value="urgent">紧急，需要尽快人工确认</option></select></Field>
              <Field label="希望的联系方式"><select value={form.preferred_contact} onChange={(e) => setForm({ ...form, preferred_contact: e.target.value })}><option value="phone">电话</option><option value="message">站内消息</option><option value="in_person">面谈</option><option value="email">邮箱</option></select></Field>
              <label className="checkbox"><input type="checkbox" checked={form.consent_to_contact} onChange={(e) => setForm({ ...form, consent_to_contact: e.target.checked })} /> 同意学校老师主动联系我</label>
              <button className="button primary" type="submit">提交求助</button>
            </form>
          </Card>
          <Card title="我的申请">
            {loading ? <Loading /> : <DataTable rows={rows} columns={[
              { key: 'subject', title: '主题' },
              { key: 'urgency', title: '紧急程度', render: (v) => <StatusBadge value={v} label={{ normal: '一般', important: '重要', urgent: '紧急' }[v]} /> },
              { key: 'status', title: '状态', render: (v) => <StatusBadge value={v} /> },
              { key: 'created_at', title: '提交时间', render: (v) => formatDate(v) },
              { key: 'actions', title: '操作', render: (_, row) => row.status === 'pending' ? <button className="button small danger" onClick={() => cancelRequest(row)}>撤回</button> : '-' },
            ]} />}
            <Pagination pagination={pagination} onChange={setPage} />
          </Card>
        </div>
      </>
    )
  }

  return (
    <>
      <PageHeader title="求助申请" description="优先处理学生主动求助。管理员只能查看元数据，不能查看求助正文和敏感处理记录。" />
      {error && <Notice type="danger">{error}</Notice>}
      <Card>
        <div className="filter-row">
          <select value={filters.status} onChange={(e) => { setPage(1); setFilters({ ...filters, status: e.target.value }) }}><option value="">全部状态</option><option value="pending">待处理</option><option value="contacting">联系中</option><option value="handled">已处理</option><option value="closed">已关闭</option><option value="cancelled">已撤回</option></select>
          <select value={filters.urgency} onChange={(e) => { setPage(1); setFilters({ ...filters, urgency: e.target.value }) }}><option value="">全部紧急程度</option><option value="normal">一般</option><option value="important">重要</option><option value="urgent">紧急</option></select>
        </div>
        {loading ? <Loading /> : <DataTable rows={rows} onRowClick={openDetail} columns={[
          { key: 'student_no', title: '学号' },
          { key: 'student_name', title: '学生' },
          { key: 'subject', title: '主题' },
          { key: 'urgency', title: '紧急程度', render: (v) => <StatusBadge value={v} label={{ normal: '一般', important: '重要', urgent: '紧急' }[v]} /> },
          { key: 'status', title: '状态', render: (v) => <StatusBadge value={v} /> },
          { key: 'assignee_name', title: '处理人' },
          { key: 'created_at', title: '提交时间', render: (v) => formatDate(v) },
        ]} />}
        <Pagination pagination={pagination} onChange={setPage} />
      </Card>

      <Modal title={selected ? `求助申请 #${selected.id}` : '求助申请'} open={Boolean(selected)} onClose={() => setSelected(null)} wide>
        {selected && <div className="detail-sections">
          {selected.urgency === 'urgent' && <Notice type="danger">学生标记为紧急。请按学校应急流程尽快人工联系，不能只在系统中修改状态。</Notice>}
          <Card title="申请内容">
            <dl className="detail-list">
              <dt>学生</dt><dd>{selected.student_name || '-'}</dd>
              <dt>主题</dt><dd>{selected.subject}</dd>
              <dt>紧急程度</dt><dd><StatusBadge value={selected.urgency} label={{ normal: '一般', important: '重要', urgent: '紧急' }[selected.urgency]} /></dd>
              <dt>希望联系方式</dt><dd>{selected.preferred_contact}</dd>
              <dt>同意主动联系</dt><dd>{selected.consent_to_contact ? '是' : '否'}</dd>
              <dt>正文</dt><dd className="pre-wrap">{selected.content}</dd>
            </dl>
          </Card>
          <Card title="处理记录">
            <form className="form-grid" onSubmit={update}>
              <Field label="变更状态"><select value={updateForm.status} onChange={(e) => setUpdateForm({ ...updateForm, status: e.target.value })}><option value="">保持不变</option><option value="contacting">联系中</option><option value="handled">已处理</option><option value="closed">已关闭</option></select></Field>
              {canAssign && <Field label="处理人"><select value={updateForm.assigned_to} onChange={(e) => setUpdateForm({ ...updateForm, assigned_to: e.target.value })}><option value="">未分配</option>{assignees.map((item) => <option key={item.id} value={item.id}>{item.full_name}（{item.role_label}）</option>)}</select></Field>}
              {canWriteNote && <Field label="处理说明"><textarea rows="5" value={updateForm.handling_note} onChange={(e) => setUpdateForm({ ...updateForm, handling_note: e.target.value })} /></Field>}
              <div className="form-actions"><button className="button primary" type="submit">保存处理结果</button></div>
            </form>
          </Card>
        </div>}
      </Modal>
    </>
  )
}
