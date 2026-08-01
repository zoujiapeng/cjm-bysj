import { useEffect, useMemo, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import {
  Card,
  DataTable,
  Empty,
  Field,
  Loading,
  Modal,
  Notice,
  PageHeader,
  Pagination,
  StatusBadge,
  formatDate,
} from '../components'

const defaultOptions = [
  { value: 0, label: '没有' },
  { value: 1, label: '偶尔' },
  { value: 2, label: '经常' },
  { value: 3, label: '几乎每天' },
]

const blankQuestion = () => ({
  text: '', category: 'general', question_type: 'scale', required: true,
  options_text: defaultOptions.map((item) => `${item.value}|${item.label}`).join('\n'),
  scoring_text: JSON.stringify({ 0: 0, 1: 1, 2: 2, 3: 3 }), critical_text: '',
})

const blankForm = () => ({
  title: '', description: '', instructions: '', start_at: '', end_at: '',
  target_departments_text: '', target_grades_text: '', questions: [blankQuestion()],
})

function parseScalar(value) {
  const number = Number(value)
  return value !== '' && Number.isFinite(number) ? number : value
}

function buildQuestion(question, index) {
  const options = question.question_type === 'text'
    ? []
    : question.options_text.split('\n').map((line) => line.trim()).filter(Boolean).map((line) => {
      const [value, ...labelParts] = line.split('|')
      return { value: parseScalar(value.trim()), label: (labelParts.join('|') || value).trim() }
    })
  let scoring = {}
  if (question.question_type !== 'text') scoring = JSON.parse(question.scoring_text || '{}')
  return {
    order_no: index + 1,
    text: question.text,
    category: question.category,
    question_type: question.question_type,
    required: question.required,
    options,
    scoring,
    critical_values: question.critical_text.split(',').map((value) => value.trim()).filter(Boolean).map(parseScalar),
  }
}

function questionToForm(question) {
  return {
    text: question.text,
    category: question.category,
    question_type: question.question_type,
    required: question.required,
    options_text: (question.options || []).map((item) => `${item.value}|${item.label}`).join('\n'),
    scoring_text: JSON.stringify(question.scoring || {}, null, 0),
    critical_text: (question.critical_values || []).join(','),
  }
}

export default function QuestionnairesPage() {
  const { user } = useAuth()
  const isStudent = user.role === 'student'
  const canManage = ['psychologist', 'admin'].includes(user.role)
  const [items, setItems] = useState([])
  const [pagination, setPagination] = useState(null)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(blankForm())
  const [fillItem, setFillItem] = useState(null)
  const [answers, setAnswers] = useState({})
  const [submissions, setSubmissions] = useState([])
  const [submissionsOpen, setSubmissionsOpen] = useState(false)
  const [mySubmissions, setMySubmissions] = useState([])

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const response = await api.get('/questionnaires', { params: isStudent ? {} : { page, page_size: 20 } })
      setItems(response.data.items)
      setPagination(response.data.pagination || null)
      if (isStudent) {
        const mine = await api.get('/submissions/mine')
        setMySubmissions(mine.data.items)
      }
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [page])

  const openCreate = () => {
    setEditing(null)
    setForm(blankForm())
    setFormOpen(true)
  }

  const openEdit = async (item) => {
    try {
      const response = await api.get(`/questionnaires/${item.id}`)
      const detail = response.data
      setEditing(detail)
      setForm({
        title: detail.title,
        description: detail.description || '',
        instructions: detail.instructions || '',
        start_at: detail.start_at ? detail.start_at.slice(0, 16) : '',
        end_at: detail.end_at ? detail.end_at.slice(0, 16) : '',
        target_departments_text: (detail.target_departments || []).join(','),
        target_grades_text: (detail.target_grades || []).join(','),
        questions: detail.questions.map(questionToForm),
      })
      setFormOpen(true)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const save = async (event) => {
    event.preventDefault()
    setError('')
    try {
      const body = {
        title: form.title,
        description: form.description,
        instructions: form.instructions,
        start_at: form.start_at || null,
        end_at: form.end_at || null,
        target_departments: form.target_departments_text.split(',').map((x) => x.trim()).filter(Boolean),
        target_grades: form.target_grades_text.split(',').map((x) => x.trim()).filter(Boolean),
        questions: form.questions.map(buildQuestion),
      }
      if (editing) await api.patch(`/questionnaires/${editing.id}`, body)
      else await api.post('/questionnaires', body)
      setFormOpen(false)
      await load()
    } catch (err) {
      setError(errorMessage(err, '问卷保存失败，请检查题目选项和计分 JSON'))
    }
  }

  const changeStatus = async (item, status) => {
    if (!window.confirm(`确认将问卷状态改为“${status === 'published' ? '已发布' : '已关闭'}”？`)) return
    try {
      await api.post(`/questionnaires/${item.id}/status`, { status })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const openFill = async (item) => {
    try {
      const response = await api.get(`/questionnaires/${item.id}`)
      setFillItem(response.data)
      setAnswers({})
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const setMultiple = (questionId, value, checked) => {
    const current = Array.isArray(answers[questionId]) ? answers[questionId] : []
    setAnswers({ ...answers, [questionId]: checked ? [...current, value] : current.filter((item) => item !== value) })
  }

  const submitAnswers = async (event) => {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      const response = await api.post(`/questionnaires/${fillItem.id}/submit`, {
        answers: Object.entries(answers).map(([questionId, value]) => ({ question_id: Number(questionId), value })),
      })
      setMessage(response.data.support_message)
      setFillItem(null)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const viewSubmissions = async (item) => {
    try {
      const response = await api.get(`/questionnaires/${item.id}/submissions`, { params: { page_size: 100 } })
      setSubmissions(response.data.items)
      setSubmissionsOpen(true)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const updateQuestion = (index, changes) => {
    const next = [...form.questions]
    next[index] = { ...next[index], ...changes }
    setForm({ ...form, questions: next })
  }

  const addQuestion = () => setForm({ ...form, questions: [...form.questions, blankQuestion()] })
  const removeQuestion = (index) => setForm({ ...form, questions: form.questions.filter((_, i) => i !== index) })

  if (loading) return <Loading />

  if (isStudent) {
    return (
      <>
        <PageHeader title="心理问卷" description="请按最近实际状态作答。结果仅用于辅助筛查，不构成医学诊断。" />
        {error && <Notice type="danger">{error}</Notice>}
        {message && <Notice type="success">{message}</Notice>}
        <Notice type="warning">涉及紧急安全问题时，请立即联系可信任的人、学校心理中心或当地紧急服务，不要只等待系统处理。</Notice>
        <Card title="待填写问卷">
          {items.length ? items.map((item) => (
            <div className="list-item" key={item.id}>
              <div><strong>{item.title}</strong><p>{item.description}</p><small>截止：{formatDate(item.end_at)}</small></div>
              <button className="button primary" disabled={item.submitted} onClick={() => openFill(item)}>{item.submitted ? '已提交' : '开始填写'}</button>
            </div>
          )) : <Empty text="当前没有开放问卷" />}
        </Card>
        <Card title="我的填写记录">
          <DataTable rows={mySubmissions} columns={[
            { key: 'questionnaire_title', title: '问卷' },
            { key: 'submitted_at', title: '提交时间', render: (v) => formatDate(v) },
            { key: 'support_message', title: '说明' },
          ]} />
        </Card>
        <Modal title={fillItem?.title || '填写问卷'} open={Boolean(fillItem)} onClose={() => setFillItem(null)} wide>
          {fillItem && <form onSubmit={submitAnswers} className="questionnaire-form">
            <Notice>{fillItem.instructions}</Notice>
            {fillItem.questions.map((question) => (
              <div className="question-block" key={question.id}>
                <div className="question-title">{question.order_no}. {question.text}{question.required && ' *'}</div>
                {question.question_type === 'text' && <textarea required={question.required} rows="3" value={answers[question.id] || ''} onChange={(e) => setAnswers({ ...answers, [question.id]: e.target.value })} />}
                {['scale', 'single'].includes(question.question_type) && <div className="option-list">{question.options.map((option) => <label key={String(option.value)}><input type="radio" name={`q-${question.id}`} required={question.required} checked={answers[question.id] === option.value} onChange={() => setAnswers({ ...answers, [question.id]: option.value })} /> {option.label}</label>)}</div>}
                {question.question_type === 'multiple' && <div className="option-list">{question.options.map((option) => <label key={String(option.value)}><input type="checkbox" checked={(answers[question.id] || []).includes(option.value)} onChange={(e) => setMultiple(question.id, option.value, e.target.checked)} /> {option.label}</label>)}</div>}
              </div>
            ))}
            <div className="modal-actions"><button type="button" className="button secondary" onClick={() => setFillItem(null)}>取消</button><button className="button primary" type="submit">确认提交</button></div>
          </form>}
        </Modal>
      </>
    )
  }

  return (
    <>
      <PageHeader title="问卷管理" description="问卷用于辅助筛查；发布后已有答卷的题目不可修改。" actions={canManage && <button className="button primary" onClick={openCreate}>新建问卷</button>} />
      {error && <Notice type="danger">{error}</Notice>}
      <Card>
        <DataTable rows={items} columns={[
          { key: 'title', title: '问卷名称' },
          { key: 'status', title: '状态', render: (v) => <StatusBadge value={v} label={{ draft: '草稿', published: '已发布', closed: '已关闭' }[v]} /> },
          { key: 'question_count', title: '题目数' },
          { key: 'submission_count', title: '答卷数' },
          { key: 'start_at', title: '开始时间', render: (v) => formatDate(v) },
          { key: 'end_at', title: '结束时间', render: (v) => formatDate(v) },
          { key: 'actions', title: '操作', render: (_, row) => <div className="button-row">
            {canManage && row.status === 'draft' && <button className="button small secondary" onClick={(e) => { e.stopPropagation(); openEdit(row) }}>编辑</button>}
            {canManage && row.status === 'draft' && <button className="button small primary" onClick={(e) => { e.stopPropagation(); changeStatus(row, 'published') }}>发布</button>}
            {canManage && row.status === 'published' && <button className="button small secondary" onClick={(e) => { e.stopPropagation(); changeStatus(row, 'closed') }}>关闭</button>}
            {canManage && row.status === 'closed' && <button className="button small secondary" onClick={(e) => { e.stopPropagation(); changeStatus(row, 'published') }}>重新发布</button>}
            <button className="button small" onClick={(e) => { e.stopPropagation(); viewSubmissions(row) }}>答卷</button>
          </div> },
        ]} />
        <Pagination pagination={pagination} onChange={setPage} />
      </Card>

      <Modal title={editing ? '编辑问卷' : '新建问卷'} open={formOpen} onClose={() => setFormOpen(false)} wide>
        <form onSubmit={save} className="form-grid one-column">
          <Field label="问卷名称" required><input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></Field>
          <Field label="说明"><textarea rows="3" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
          <Field label="填写提示"><textarea rows="3" value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} /></Field>
          <div className="form-grid">
            <Field label="开始时间"><input type="datetime-local" value={form.start_at} onChange={(e) => setForm({ ...form, start_at: e.target.value })} /></Field>
            <Field label="结束时间"><input type="datetime-local" value={form.end_at} onChange={(e) => setForm({ ...form, end_at: e.target.value })} /></Field>
            <Field label="限定学院" hint="多个学院用英文逗号分隔，留空表示全部"><input value={form.target_departments_text} onChange={(e) => setForm({ ...form, target_departments_text: e.target.value })} /></Field>
            <Field label="限定年级" hint="多个年级用英文逗号分隔"><input value={form.target_grades_text} onChange={(e) => setForm({ ...form, target_grades_text: e.target.value })} /></Field>
          </div>
          <div className="section-title">题目设置</div>
          {form.questions.map((question, index) => (
            <Card key={index} title={`第 ${index + 1} 题`} actions={form.questions.length > 1 && <button type="button" className="button small danger" onClick={() => removeQuestion(index)}>删除</button>}>
              <div className="form-grid">
                <Field label="题目内容" required><textarea rows="2" value={question.text} onChange={(e) => updateQuestion(index, { text: e.target.value })} required /></Field>
                <Field label="维度"><input value={question.category} onChange={(e) => updateQuestion(index, { category: e.target.value })} /></Field>
                <Field label="题型"><select value={question.question_type} onChange={(e) => updateQuestion(index, { question_type: e.target.value })}><option value="scale">量表单选</option><option value="single">普通单选</option><option value="multiple">多选</option><option value="text">文本</option></select></Field>
                <label className="checkbox"><input type="checkbox" checked={question.required} onChange={(e) => updateQuestion(index, { required: e.target.checked })} /> 必答</label>
                {question.question_type !== 'text' && <Field label="选项" hint="每行一个，格式：值|显示文字"><textarea rows="5" value={question.options_text} onChange={(e) => updateQuestion(index, { options_text: e.target.value })} /></Field>}
                {question.question_type !== 'text' && <Field label="计分 JSON" hint='例如 {"0":0,"1":1,"2":2,"3":3}'><textarea rows="5" value={question.scoring_text} onChange={(e) => updateQuestion(index, { scoring_text: e.target.value })} /></Field>}
                {question.question_type !== 'text' && <Field label="关键值" hint="触发人工紧急复核的选项值，用英文逗号分隔"><input value={question.critical_text} onChange={(e) => updateQuestion(index, { critical_text: e.target.value })} /></Field>}
              </div>
            </Card>
          ))}
          <button type="button" className="button secondary" onClick={addQuestion}>增加题目</button>
          <div className="modal-actions"><button type="button" className="button secondary" onClick={() => setFormOpen(false)}>取消</button><button className="button primary" type="submit">保存草稿</button></div>
        </form>
      </Modal>

      <Modal title="答卷记录" open={submissionsOpen} onClose={() => setSubmissionsOpen(false)} wide>
        <DataTable rows={submissions} columns={[
          { key: 'student_name', title: '学生' },
          { key: 'submitted_at', title: '提交时间', render: (v) => formatDate(v) },
          { key: 'total_score', title: '原始得分', render: (v, row) => `${v ?? '-'} / ${row.max_score ?? '-'}` },
          { key: 'risk_level', title: '评估等级', render: (v) => <StatusBadge value={v} /> },
        ]} />
      </Modal>
    </>
  )
}
