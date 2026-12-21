import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import ChatPage from './pages/ChatPage'
import AgentLayout from './pages/agent/AgentLayout'
import ConversationsPage from './pages/agent/ConversationsPage'
import DashboardPage from './pages/agent/DashboardPage'
import KnowledgePage from './pages/agent/KnowledgePage'
import MockPage from './pages/agent/MockPage'
import PendingPage from './pages/agent/PendingPage'
import TicketsPage from './pages/agent/TicketsPage'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/agent" element={<AgentLayout />}>
          <Route index element={<Navigate to="/agent/conversations" replace />} />
          <Route path="conversations" element={<ConversationsPage />} />
          <Route path="pending" element={<PendingPage />} />
          <Route path="tickets" element={<TicketsPage />} />
          <Route path="knowledge" element={<KnowledgePage />} />
          <Route path="mock" element={<MockPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/chat" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App