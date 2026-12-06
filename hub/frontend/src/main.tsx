import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { LoginPage } from './LoginPage.tsx'
import { AUTH_EXPIRED_EVENT, getMe, getToken, logout } from './api/client'
import type { User } from './api/types'

function Root() {
  // undefined = still checking a saved session, null = signed out
  const [user, setUser] = useState<User | null | undefined>(getToken() ? undefined : null)

  useEffect(() => {
    if (getToken()) getMe().then(setUser, () => setUser(null))
    const onExpired = () => setUser(null)
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired)
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired)
  }, [])

  if (user === undefined) return null
  if (user === null) return <LoginPage onLogin={setUser} />

  const signOut = () => {
    logout().finally(() => setUser(null))
  }

  return <App user={user} onSignOut={signOut} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
