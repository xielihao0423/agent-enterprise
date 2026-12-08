import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, isLoggedIn } from './context/AuthContext'
import { ToastProvider } from './components/Toast'
import Layout from './components/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Agents from './pages/Agents'
import AgentDetail from './pages/AgentDetail'
import Chat from './pages/Chat'
import Sessions from './pages/Sessions'
import SessionDetail from './pages/SessionDetail'
import Models from './pages/Models'
import Skills from './pages/Skills'
import Knowledge from './pages/Knowledge'
import Memory from './pages/Memory'
import Feishu from './pages/Feishu'
import Audit from './pages/Audit'

function RequireAuth({ children }: { children: JSX.Element }) {
  return isLoggedIn() ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route element={<RequireAuth><Layout /></RequireAuth>}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/chat" element={<Chat />} />
              <Route path="/sessions" element={<Sessions />} />
              <Route path="/sessions/:sessionId" element={<SessionDetail />} />
              <Route path="/agents" element={<Agents />} />
              <Route path="/agents/:agentId" element={<AgentDetail />} />
              <Route path="/models" element={<Models />} />
              <Route path="/skills" element={<Skills />} />
              <Route path="/knowledge" element={<Knowledge />} />
              <Route path="/memory" element={<Memory />} />
              <Route path="/feishu" element={<Feishu />} />
              <Route path="/audit" element={<Audit />} />
            </Route>
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  )
}
