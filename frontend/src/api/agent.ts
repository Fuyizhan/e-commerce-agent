import { api, authHeaders } from './client'

export interface ConversationItem {
  conversation_id: string
  user_id: string
  nickname: string
  status: string
  assigned_agent_id?: string | null
  last_active_at?: string | null
}

export interface MessageItem {
  message_id: string
  sender_type: string
  sender_id?: string | null
  content: string
  msg_type: string
  created_at?: string | null
}

export interface TicketItem {
  ticket_id: string
  user_id?: string
  nickname?: string
  conversation_id?: string
  order_id?: string | null
  type?: string
  description?: string
  status: string
  created_at?: string | null
}

export async function agentLogin(account: string, password: string) {
  const { data } = await api.post('/api/agent/login', { account, password })
  return data.access_token as string
}

export async function listConversations(token: string, status?: string): Promise<ConversationItem[]> {
  const { data } = await api.get('/api/agent/conversations', {
    headers: authHeaders(token),
    params: status ? { status } : {},
  })
  return data
}

export async function getConversation(token: string, id: string): Promise<{ conversation: ConversationItem; messages: MessageItem[] }> {
  const { data } = await api.get(`/api/agent/conversation/${id}`, { headers: authHeaders(token) })
  return data
}

export async function takeoverConversation(token: string, id: string) {
  const { data } = await api.post(`/api/agent/conversation/${id}/takeover`, {}, { headers: authHeaders(token) })
  return data
}

export async function takeoverPending(token: string, id: string) {
  const { data } = await api.post(`/api/agent/pending/${id}/takeover`, {}, { headers: authHeaders(token) })
  return data
}

export async function sendHumanMessage(token: string, id: string, content: string): Promise<MessageItem> {
  const { data } = await api.post(
    `/api/agent/conversation/${id}/message`,
    { content },
    { headers: authHeaders(token) },
  )
  return data
}

export async function listPending(token: string) {
  const { data } = await api.get('/api/agent/pending', { headers: authHeaders(token) })
  return data
}

export async function listTickets(token: string): Promise<TicketItem[]> {
  const { data } = await api.get('/api/agent/tickets', { headers: authHeaders(token) })
  return data
}

export async function updateTicketStatus(token: string, id: string, status: 'processing' | 'completed') {
  const { data } = await api.patch(
    `/api/agent/tickets/${id}/status`,
    { status },
    { headers: authHeaders(token) },
  )
  return data
}

export async function listUserTickets(token: string, userId: string): Promise<TicketItem[]> {
  const { data } = await api.get(`/api/agent/user/${userId}/tickets`, { headers: authHeaders(token) })
  return data
}

export async function listKnowledge(token: string) {
  const { data } = await api.get('/api/agent/knowledge', { headers: authHeaders(token) })
  return data as Record<string, any>[]
}

export async function createKnowledge(token: string, body: Record<string, any>) {
  const { data } = await api.post('/api/agent/knowledge', body, { headers: authHeaders(token) })
  return data
}

export async function updateKnowledge(token: string, chunkId: string, body: Record<string, any>) {
  const { data } = await api.put(`/api/agent/knowledge/${chunkId}`, body, { headers: authHeaders(token) })
  return data
}

export async function deleteKnowledge(token: string, chunkId: string) {
  const { data } = await api.delete(`/api/agent/knowledge/${chunkId}`, { headers: authHeaders(token) })
  return data
}

export async function listMock(token: string, table: string) {
  const { data } = await api.get(`/api/agent/mock/${table}`, { headers: authHeaders(token) })
  return data as Record<string, any>[]
}

export async function createMock(token: string, table: string, body: Record<string, any>) {
  const { data } = await api.post(`/api/agent/mock/${table}`, body, { headers: authHeaders(token) })
  return data
}

export async function updateMock(token: string, table: string, id: string, body: Record<string, any>) {
  const { data } = await api.put(`/api/agent/mock/${table}/${id}`, body, { headers: authHeaders(token) })
  return data
}

export async function deleteMock(token: string, table: string, id: string) {
  const { data } = await api.delete(`/api/agent/mock/${table}/${id}`, { headers: authHeaders(token) })
  return data
}

export async function getDashboard(token: string, suffix: string) {
  const { data } = await api.get(`/api/agent/dashboard/${suffix}`, { headers: authHeaders(token) })
  return data as Record<string, any>
}