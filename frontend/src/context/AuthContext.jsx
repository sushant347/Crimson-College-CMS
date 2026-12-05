/**
 * Authentication state for the whole app.
 *
 * JWTs live in HttpOnly cookies; the user object is re-fetched from `/auth/me`
 * on every mount so revoked or deactivated accounts are detected immediately.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { authApi } from '../api/endpoints'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadUser = useCallback(async () => {
    // The CSRF cookie is intentionally readable and acts as the browser-side
    // session hint; the JWT itself remains HttpOnly.
    if (!document.cookie.includes('csh_csrf=')) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const { data } = await authApi.me()
      setUser(data)
    } catch {
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadUser() }, [loadUser])

  const login = useCallback(async (email, password) => {
    await authApi.login(email, password)
    const me = await authApi.me()
    setUser(me.data)
    return me.data
  }, [])

  const logout = useCallback(async () => {
    try { await authApi.logout() } finally { setUser(null) }
  }, [])

  const value = useMemo(() => ({
    user,
    loading,
    login,
    logout,
    refresh: loadUser,
    isAuthenticated: Boolean(user),
    role: user?.role || null,
    isStudent: user?.role === 'Student',
    isTeacher: user?.role === 'Teacher',
    isFaculty: user?.role === 'Faculty',
    isAdmin: user?.role === 'Admin',
    isStaff: ['Teacher', 'Faculty', 'Admin'].includes(user?.role),
    profile: user?.student_profile || null,
  }), [user, loading, login, logout, loadUser])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>')
  return context
}
