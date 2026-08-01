import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import api from './api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('risk_access_token'))
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('risk_user') || 'null')
    } catch {
      return null
    }
  })
  const [loading, setLoading] = useState(Boolean(token) && !user)

  const storeUser = (nextUser) => {
    setUser(nextUser)
    if (nextUser) localStorage.setItem('risk_user', JSON.stringify(nextUser))
    else localStorage.removeItem('risk_user')
  }

  const refresh = async () => {
    if (!localStorage.getItem('risk_access_token')) return null
    setLoading(true)
    try {
      const response = await api.get('/auth/me')
      storeUser(response.data)
      return response.data
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (token && !user) refresh().catch(() => logout())
    else setLoading(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const login = async (username, password) => {
    const response = await api.post('/auth/login', { username, password })
    localStorage.setItem('risk_access_token', response.data.access_token)
    setToken(response.data.access_token)
    storeUser(response.data.user)
    return response.data.user
  }

  const logout = () => {
    localStorage.removeItem('risk_access_token')
    localStorage.removeItem('risk_user')
    setToken(null)
    setUser(null)
    setLoading(false)
  }

  const changePassword = async (oldPassword, newPassword) => {
    const response = await api.post('/auth/change-password', {
      old_password: oldPassword,
      new_password: newPassword,
    })
    await refresh()
    return response.data
  }

  const value = useMemo(
    () => ({ token, user, loading, login, logout, refresh, changePassword }),
    [token, user, loading],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}
