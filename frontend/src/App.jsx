import { Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout, ProtectedRoute, RoleRoute } from './components'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import StudentsPage from './pages/StudentsPage'
import QuestionnairesPage from './pages/QuestionnairesPage'
import AlertsPage from './pages/AlertsPage'
import FollowupsPage from './pages/FollowupsPage'
import HelpRequestsPage from './pages/HelpRequestsPage'
import ReportsPage from './pages/ReportsPage'
import SystemPage from './pages/SystemPage'
import ResourcesPage from './pages/ResourcesPage'
import ProfilePage from './pages/ProfilePage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="questionnaires" element={<QuestionnairesPage />} />
          <Route path="help-requests" element={<HelpRequestsPage />} />
          <Route path="resources" element={<ResourcesPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route element={<RoleRoute roles={['counselor', 'psychologist', 'admin']} />}>
            <Route path="students" element={<StudentsPage />} />
            <Route path="alerts" element={<AlertsPage />} />
            <Route path="followups" element={<FollowupsPage />} />
            <Route path="reports" element={<ReportsPage />} />
          </Route>
          <Route element={<RoleRoute roles={['psychologist', 'admin']} />}>
            <Route path="system" element={<SystemPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Route>
    </Routes>
  )
}
