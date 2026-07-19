import { useState } from 'react'
import { useAuth } from '../auth'
import { errorMessage } from '../api'
import { Card, Field, Notice, PageHeader } from '../components'

export default function ProfilePage() {
  const { user, changePassword } = useAuth()
  const [form, setForm] = useState({ oldPassword: '', newPassword: '', confirm: '' })
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const submit = async (event) => {
    event.preventDefault()
    setMessage('')
    setError('')
    if (form.newPassword !== form.confirm) {
      setError('两次输入的新密码不一致')
      return
    }
    try {
      const result = await changePassword(form.oldPassword, form.newPassword)
      setMessage(result.message)
      setForm({ oldPassword: '', newPassword: '', confirm: '' })
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <>
      <PageHeader title="个人设置" />
      <div className="two-column">
        <Card title="账号信息">
          <dl className="detail-list">
            <dt>姓名</dt><dd>{user.full_name}</dd>
            <dt>用户名</dt><dd>{user.username}</dd>
            <dt>角色</dt><dd>{user.role_label}</dd>
            <dt>手机号</dt><dd>{user.phone || '-'}</dd>
            <dt>邮箱</dt><dd>{user.email || '-'}</dd>
          </dl>
        </Card>
        <Card title="修改密码">
          {message && <Notice type="success">{message}</Notice>}
          {error && <Notice type="danger">{error}</Notice>}
          <form onSubmit={submit} className="form-grid one-column">
            <Field label="原密码" required><input type="password" value={form.oldPassword} onChange={(e) => setForm({ ...form, oldPassword: e.target.value })} /></Field>
            <Field label="新密码" required hint="至少8位，同时包含字母和数字"><input type="password" value={form.newPassword} onChange={(e) => setForm({ ...form, newPassword: e.target.value })} /></Field>
            <Field label="确认新密码" required><input type="password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} /></Field>
            <button className="button primary" type="submit">保存新密码</button>
          </form>
        </Card>
      </div>
    </>
  )
}
