import { Navigate, Route, Routes, BrowserRouter } from 'react-router-dom'
import ChatPage from './pages/ChatPage'
import AgentPlaceholder from './pages/agent/AgentPlaceholder'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/agent" element={<Navigate to="/agent/conversations" replace />} />
        <Route path="/agent/conversations" element={<AgentPlaceholder title="会话管理" />} />
        <Route path="/agent/pending" element={<AgentPlaceholder title="待接管" />} />
        <Route path="/agent/tickets" element={<AgentPlaceholder title="工单列表" />} />
        <Route path="/agent/knowledge" element={<AgentPlaceholder title="知识库" />} />
        <Route path="/agent/mock" element={<AgentPlaceholder title="Mock 数据" />} />
        <Route path="/agent/dashboard" element={<AgentPlaceholder title="Agent 看板" />} />
        <Route path="*" element={<Navigate to="/chat" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App