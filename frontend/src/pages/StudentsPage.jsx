import { useEffect, useState } from 'react'
import api, { downloadFile, errorMessage } from '../api'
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

const blankStudent = {
  student_no: '', name: '', gender: '', department: '', major: '', grade: '', class_name: '',
  phone: '', email: '', emergency_contact: '', emergency_phone: '', counselor_id: '', create_account: false,
}

export default function StudentsPage() {
  const { user } = useAuth()
  const canCreate = ['psychologist', 'admin'].includes(user.role)
  const canAssess = ['counselor', 'psychologist'].includes(user.role)
  const [rows, setRows] = useState([])
  const [pagination, setPagination] = useState(null)
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ q: '', risk_level: '' })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [detail, setDetail] = useState(null)
  const [timeline, setTimeline] = useState(null)
  const [editForm, setEditForm] = useState(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [createForm, setCreateForm] = useState(blankStudent)
  const [importOpen, setImportOpen] = useState(false)
  const [importFile, setImportFile] = useState(null)
  const [importResult, setImportResult] = useState(null)
  const [counselors, setCounselors] = useState([])
  const [assessment, setAssessment] = useState({ score: 50, reasons: '', note: '' })

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const response = await api.get('/students', { params: { ...filters, page, page_size: 20 } })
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
    if (canCreate) api.get('/users', { params: { role: 'counselor', page_size: 100 } }).then((r) => setCounselors(r.data.items)).catch(() => {})
  }, [canCreate])

  const search = (event) => {
    event.preventDefault()
    setPage(1)
    load()
  }

  const openDetail = async (row) => {
    setError('')
    try {
      const [studentResponse, timelineResponse] = await Promise.all([
        api.get(`/students/${row.id}`),
        api.get(`/students/${row.id}/timeline`),
      ])
      setDetail(studentResponse.data)
      setEditForm(studentResponse.data)
      setTimeline(timelineResponse.data)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const saveStudent = async (event) => {
    event.preventDefault()
    try {
      const response = await api.patch(`/students/${detail.id}`, editForm)
      setDetail(response.data)
      setEditForm(response.data)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const createStudent = async (event) => {
    event.preventDefault()
    setError('')
    try {
      const response = await api.post('/students', {
        ...createForm,
        counselor_id: createForm.counselor_id || null,
      })
      setCreateOpen(false)
      setCreateForm(blankStudent)
      await load()
      if (response.data.temporary_password) {
        window.alert(`学生已创建。登录用户名：${response.data.account_username}；临时密码：${response.data.temporary_password}`)
      }
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const importStudents = async (event) => {
    event.preventDefault()
    if (!importFile) return
    const form = new FormData()
    form.append('file', importFile)
    form.append('update_existing', 'false')
    form.append('create_accounts', 'false')
    try {
      const response = await api.post('/students/import', form, { headers: { 'Content-Type': 'multipart/form-data' } })
      setImportResult(response.data)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const createAssessment = async (event) => {
    event.preventDefault()
    try {
      await api.post('/assessments/manual', {
        student_id: detail.id,
        score: Number(assessment.score),
        reasons: assessment.reasons.split('\n').map((x) => x.trim()).filter(Boolean),
        note: assessment.note,
      })
      setAssessment({ score: 50, reasons: '', note: '' })
      await openDetail(detail)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const columns = [
    { key: 'student_no', title: '学号' },
    { key: 'name', title: '姓名' },
    { key: 'department', title: '学院' },
    { key: 'class_name', title: '班级' },
    { key: 'counselor_name', title: '辅导员' },
    { key: 'risk_level', title: '风险等级', render: (value) => <StatusBadge value={value || 'low'} /> },
    { key: 'last_assessed_at', title: '最近评估', render: (value) => formatDate(value) },
  ]

  return (
    <>
      <PageHeader
        title="学生管理"
        description="辅导员只能查看自己负责的学生；心理教师和管理员可查看全局基础信息。"
        actions={(
          <div className="button-row">
            <button className="button secondary" onClick={() => downloadFile('/students/export', 'students.csv')}>导出 CSV</button>
            {canCreate && <button className="button secondary" onClick={() => setImportOpen(true)}>批量导入</button>}
            {canCreate && <button className="button primary" onClick={() => setCreateOpen(true)}>新增学生</button>}
          </div>
        )}
      />
      {error && <Notice type="danger">{error}</Notice>}
      <Card>
        <form className="filter-row" onSubmit={search}>
          <input placeholder="学号、姓名或班级" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
          <select value={filters.risk_level} onChange={(e) => setFilters({ ...filters, risk_level: e.target.value })}>
            <option value="">全部风险等级</option>
            <option value="low">低风险</option><option value="concern">一般关注</option><option value="high">重点关注</option><option value="urgent">紧急复核</option>
          </select>
          <button className="button primary" type="submit">查询</button>
        </form>
        {loading ? <Loading /> : <DataTable columns={columns} rows={rows} onRowClick={openDetail} />}
        <Pagination pagination={pagination} onChange={setPage} />
      </Card>

      <Modal title={detail ? `${detail.name}（${detail.student_no}）` : '学生详情'} open={Boolean(detail)} onClose={() => { setDetail(null); setTimeline(null) }} wide>
        {detail && editForm && (
          <div className="detail-sections">
            <Card title="学生档案">
              <form className="form-grid" onSubmit={saveStudent}>
                {user.role !== 'counselor' && <Field label="姓名"><input value={editForm.name || ''} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} /></Field>}
                <Field label="手机号"><input value={editForm.phone || ''} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} /></Field>
                <Field label="邮箱"><input value={editForm.email || ''} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} /></Field>
                {user.role !== 'counselor' && <Field label="学院"><input value={editForm.department || ''} onChange={(e) => setEditForm({ ...editForm, department: e.target.value })} /></Field>}
                {user.role !== 'counselor' && <Field label="专业"><input value={editForm.major || ''} onChange={(e) => setEditForm({ ...editForm, major: e.target.value })} /></Field>}
                {user.role !== 'counselor' && <Field label="班级"><input value={editForm.class_name || ''} onChange={(e) => setEditForm({ ...editForm, class_name: e.target.value })} /></Field>}
                <Field label="紧急联系人"><input value={editForm.emergency_contact || ''} onChange={(e) => setEditForm({ ...editForm, emergency_contact: e.target.value })} /></Field>
                <Field label="紧急联系电话"><input value={editForm.emergency_phone || ''} onChange={(e) => setEditForm({ ...editForm, emergency_phone: e.target.value })} /></Field>
                {canCreate && <Field label="负责辅导员"><select value={editForm.counselor_id || ''} onChange={(e) => setEditForm({ ...editForm, counselor_id: e.target.value || null })}><option value="">未分配</option>{counselors.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}</select></Field>}
                <Field label="学籍状态"><select value={editForm.status || 'active'} onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}><option value="active">在校</option><option value="leave">休学</option><option value="graduated">毕业</option></select></Field>
                <div className="form-actions"><button className="button primary" type="submit">保存档案</button></div>
              </form>
            </Card>

            {canAssess && <Card title="新增人工观察评估">
              <form className="form-grid one-column" onSubmit={createAssessment}>
                <Field label="风险分数（0-100）" required><input type="number" min="0" max="100" value={assessment.score} onChange={(e) => setAssessment({ ...assessment, score: e.target.value })} /></Field>
                <Field label="观察原因" required hint="每行一条，必须基于实际观察，不填写医学诊断"><textarea rows="4" value={assessment.reasons} onChange={(e) => setAssessment({ ...assessment, reasons: e.target.value })} required /></Field>
                <Field label="补充说明"><textarea rows="2" value={assessment.note} onChange={(e) => setAssessment({ ...assessment, note: e.target.value })} /></Field>
                <button className="button primary" type="submit">提交评估</button>
              </form>
            </Card>}

            <Card title="风险评估记录">
              <DataTable rows={timeline?.assessments || []} columns={[
                { key: 'created_at', title: '时间', render: (v) => formatDate(v) },
                { key: 'source_type', title: '来源' },
                { key: 'score', title: '分数' },
                { key: 'level', title: '等级', render: (v) => <StatusBadge value={v} /> },
                { key: 'reasons', title: '原因', render: (v) => (v || []).join('；') },
              ]} />
            </Card>
            <Card title="预警记录">
              <DataTable rows={timeline?.alerts || []} columns={[
                { key: 'created_at', title: '时间', render: (v) => formatDate(v) },
                { key: 'level', title: '等级', render: (v) => <StatusBadge value={v} /> },
                { key: 'status', title: '状态', render: (v) => <StatusBadge value={v} /> },
                { key: 'reason_summary', title: '触发原因' },
              ]} />
            </Card>
            <Card title="随访记录">
              <DataTable rows={timeline?.followups || []} columns={[
                { key: 'created_at', title: '时间', render: (v) => formatDate(v) },
                { key: 'counselor_name', title: '记录人' },
                { key: 'action', title: '处置动作' },
                { key: 'summary', title: '摘要' },
                { key: 'next_followup_at', title: '下次跟进', render: (v) => formatDate(v) },
              ]} />
            </Card>
          </div>
        )}
      </Modal>

      <Modal title="新增学生" open={createOpen} onClose={() => setCreateOpen(false)} wide>
        <form className="form-grid" onSubmit={createStudent}>
          <Field label="学号" required><input value={createForm.student_no} onChange={(e) => setCreateForm({ ...createForm, student_no: e.target.value })} required /></Field>
          <Field label="姓名" required><input value={createForm.name} onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })} required /></Field>
          <Field label="学院" required><input value={createForm.department} onChange={(e) => setCreateForm({ ...createForm, department: e.target.value })} required /></Field>
          <Field label="专业"><input value={createForm.major} onChange={(e) => setCreateForm({ ...createForm, major: e.target.value })} /></Field>
          <Field label="年级"><input value={createForm.grade} onChange={(e) => setCreateForm({ ...createForm, grade: e.target.value })} /></Field>
          <Field label="班级"><input value={createForm.class_name} onChange={(e) => setCreateForm({ ...createForm, class_name: e.target.value })} /></Field>
          <Field label="手机号"><input value={createForm.phone} onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })} /></Field>
          <Field label="邮箱"><input value={createForm.email} onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })} /></Field>
          <Field label="负责辅导员"><select value={createForm.counselor_id} onChange={(e) => setCreateForm({ ...createForm, counselor_id: e.target.value })}><option value="">未分配</option>{counselors.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}</select></Field>
          <label className="checkbox"><input type="checkbox" checked={createForm.create_account} onChange={(e) => setCreateForm({ ...createForm, create_account: e.target.checked })} /> 同时创建学生登录账号（用户名为学号）</label>
          <div className="form-actions"><button type="button" className="button secondary" onClick={() => setCreateOpen(false)}>取消</button><button className="button primary" type="submit">创建</button></div>
        </form>
      </Modal>

      <Modal title="批量导入学生" open={importOpen} onClose={() => { setImportOpen(false); setImportResult(null) }}>
        <Notice>支持 CSV 或 XLSX。列名可使用：学号、姓名、学院、专业、年级、班级、性别、手机、邮箱、辅导员用户名。</Notice>
        <form className="form-grid one-column" onSubmit={importStudents}>
          <Field label="导入文件" required><input type="file" accept=".csv,.xlsx" onChange={(e) => setImportFile(e.target.files?.[0] || null)} /></Field>
          <button className="button primary" type="submit" disabled={!importFile}>开始导入</button>
        </form>
        {importResult && <Notice type="success">新增 {importResult.imported} 条，更新 {importResult.updated} 条，跳过 {importResult.skipped} 条，错误 {importResult.errors.length} 条。</Notice>}
        {importResult?.errors?.length > 0 && <pre className="error-list">{JSON.stringify(importResult.errors, null, 2)}</pre>}
      </Modal>
    </>
  )
}
