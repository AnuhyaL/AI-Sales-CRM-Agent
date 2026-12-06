import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { PageLoader } from './components/ui'
import { useAuth } from './context/AuthContext'
import Analytics from './pages/Analytics'
import Assistant from './pages/Assistant'
import Dashboard from './pages/Dashboard'
import Emails from './pages/Emails'
import FollowUps from './pages/FollowUps'
import Knowledge from './pages/Knowledge'
import LeadDetail from './pages/LeadDetail'
import Leads from './pages/Leads'
import Login from './pages/Login'
import PublicInquiry from './pages/PublicInquiry'
import Qualification from './pages/Qualification'
import Settings from './pages/Settings'

function Protected({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <PageLoader label="Restoring session…" />
  return user ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/inquiry" element={<PublicInquiry />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<Dashboard />} />
        <Route path="leads" element={<Leads />} />
        <Route path="leads/:id" element={<LeadDetail />} />
        <Route path="qualification" element={<Qualification />} />
        <Route path="assistant" element={<Assistant />} />
        <Route path="follow-ups" element={<FollowUps />} />
        <Route path="emails" element={<Emails />} />
        <Route path="knowledge" element={<Knowledge />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
