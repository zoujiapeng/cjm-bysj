import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Card, Empty, Field, Modal, Notice, PageHeader, StatusBadge } from '../components'

const blank = { title: '', category: 'self_help', content: '', contact_info: '', published: true }

export default function ResourcesPage() {
  const { user } = useAuth()
  const canManage = ['psychologist', 'admin'].includes(user.role)
  const [items, setItems] = useState([])
  const [editing, setEditing] = useState(null)
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState(blank)
  const [error, setError] = useState('')

  const load = () => api.get('/resources').then((response) => setItems(response.data.items)).catch((err) => setError(errorMessage(err)))
  useEffect(load, [])

  const openForm = (item = null) => {
    setEditing(item)
    setForm(item ? { ...item } : { ...blank })
    setFormOpen(true)
  }

  const save = async (event) => {
    event.preventDefault()
    setError('')
    try {
      if (editing) await api.patch(`/resources/${editing.id}`, form)
      else await api.post('/resources', form)
      setEditing(null)
      setForm({ ...blank })
      setFormOpen(false)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <>
      <PageHeader
        title="心理资源"
        description="紧急情况下不要只等待系统消息，应直接寻求现场帮助。"
        actions={canManage && <button className="button primary" onClick={() => openForm()}>新增资源</button>}
      />
      {error && <Notice type="danger">{error}</Notice>}
      <Notice type="warning">如当前感到无法保证自身安全，请立即联系身边可信任的人、学校值班人员、当地急救或直接前往急诊。</Notice>
      <div className="resource-grid">
        {items.length ? items.map((item) => (
          <Card key={item.id} title={item.title} actions={canManage && <button className="button small secondary" onClick={() => openForm(item)}>编辑</button>}>
            <p className="pre-wrap">{item.content}</p>
            {item.contact_info && <p><strong>联系方式：</strong>{item.contact_info}</p>}
            <div className="button-row"><StatusBadge value={item.category} label={item.category === 'crisis' ? '紧急支持' : '自助资源'} /></div>
          </Card>
        )) : <Empty />}
      </div>
      <Modal title={editing ? '编辑心理资源' : '新增心理资源'} open={formOpen} onClose={() => { setEditing(null); setForm({ ...blank }); setFormOpen(false) }}>
        <form className="form-grid one-column" onSubmit={save}>
          <Field label="标题" required><input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></Field>
          <Field label="分类"><select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}><option value="self_help">自助资源</option><option value="crisis">紧急支持</option><option value="school_service">校内服务</option></select></Field>
          <Field label="正文" required><textarea rows="8" value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} required /></Field>
          <Field label="联系方式"><textarea rows="3" value={form.contact_info || ''} onChange={(e) => setForm({ ...form, contact_info: e.target.value })} /></Field>
          <label className="checkbox"><input type="checkbox" checked={form.published} onChange={(e) => setForm({ ...form, published: e.target.checked })} /> 立即发布</label>
          <div className="modal-actions"><button type="button" className="button secondary" onClick={() => { setEditing(null); setForm({ ...blank }); setFormOpen(false) }}>取消</button><button className="button primary" type="submit">保存</button></div>
        </form>
      </Modal>
    </>
  )
}
