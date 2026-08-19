import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider } from './hooks/useAuth'
import ProtectedRoute from './components/ProtectedRoute'
import LoginPage from './pages/LoginPage'
import InboxPage from './pages/InboxPage'
import ConversationPage from './pages/ConversationPage'
import SettingsPage from './pages/SettingsPage'

export default function App() {
  return (
    <AuthProvider>
      <Router>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          
          <Route element={<ProtectedRoute />}>
            <Route path="/inbox" element={<InboxPage />} />
            <Route path="/conversations/:conversationId" element={<ConversationPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          
          <Route path="/" element={<Navigate to="/inbox" replace />} />
        </Routes>
      </Router>
    </AuthProvider>
  )
}
