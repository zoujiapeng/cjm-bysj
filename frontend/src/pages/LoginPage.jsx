import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { errorMessage } from '../api'
import { Field, Notice } from '../components'

export default function LoginPage() {
  const { token, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ username: '', password: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (token) return <Navigate to="/" replace />

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await login(form.username, form.password)
      navigate(location.state?.from?.pathname || '/', { replace: true })
    } catch (err) {
      setError(errorMessage(err, '登录失败'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={submit}>
        <h1>学生心理风险识别预警系统</h1>
        <p>问卷筛查、风险预警、人工复核与随访闭环</p>
        <Notice>本系统不进行医学诊断，风险结果仅供学校心理工作辅助参考。</Notice>
        {error && <Notice type="danger">{error}</Notice>}
        <Field label="用户名" required>
          <input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} autoComplete="username" />
        </Field>
        <Field label="密码" required>
          <input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete="current-password" />
        </Field>
        <button className="button primary full" type="submit" disabled={submitting}>{submitting ? '登录中…' : '登录'}</button>
        <details className="demo-accounts">
          <summary>初始化演示账号</summary>
          <div>管理员：admin / Admin123!</div>
          <div>心理教师：psych / Psych123!</div>
          <div>辅导员：counselor / Counselor123!</div>
          <div>学生：student / Student123!</div>
        </details>
      </form>
    </div>
  )
}
