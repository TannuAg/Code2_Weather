import { useEffect, useState } from 'react'
import './App.css'
import AuthForm from './components/AuthForm'
import ChatWindow from './components/ChatWindow'
import HistoryPanel from './components/HistoryPanel'
import { clearToken, getMe, getToken } from './api/client'

function App() {
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [user, setUser] = useState(null)
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0)

  useEffect(() => {
    async function checkAuth() {
      if (!getToken()) {
        setCheckingAuth(false)
        return
      }
      try {
        setUser(await getMe())
      } catch {
        clearToken()
      } finally {
        setCheckingAuth(false)
      }
    }
    checkAuth()
  }, [])

  async function handleAuthenticated() {
    try {
      setUser(await getMe())
    } catch {
      clearToken()
    }
  }

  function handleLogout() {
    clearToken()
    setUser(null)
  }

  if (checkingAuth) {
    return <div className="app-loading">Loading...</div>
  }

  if (!user) {
    return <AuthForm onAuthenticated={handleAuthenticated} />
  }

  return (
    <div className="app-layout">
      <header className="app-header">
        <h1>Weather Copilot</h1>
        <div className="app-header-right">
          <span>{user.email}</span>
          <button type="button" onClick={handleLogout}>
            Log out
          </button>
        </div>
      </header>
      <main className="app-main">
        <ChatWindow onNewInteraction={() => setHistoryRefreshKey((k) => k + 1)} />
        <HistoryPanel refreshKey={historyRefreshKey} />
      </main>
    </div>
  )
}

export default App
