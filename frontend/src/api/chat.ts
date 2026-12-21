import { api, authHeaders } from './client'

export interface ChatMessage {
  message_id: string
  sender_type: 'user' | 'agent' | 'human' | 'system'
  sender_id?: string | null
  content: string
  msg_type: 'text' | 'system'
  created_at?: string
}

export interface ChatStatus {
  conversation_id: string
  conversation_status: string
  assigned_agent_id?: string | null
}

export async function chatLogin(account: string, password: string) {
  const { data } = await api.post('/api/chat/login', { account, password })
  return data.access_token as string
}

export async function getChatHistory(token: string): Promise<ChatMessage[]> {
  const { data } = await api.get('/api/chat/history', { headers: authHeaders(token) })
  return data
}

export async function getChatStatus(token: string): Promise<ChatStatus> {
  const { data } = await api.get('/api/chat/status', { headers: authHeaders(token) })
  return data
}

export async function transferHuman(token: string) {
  const { data } = await api.post('/api/chat/transfer', {}, { headers: authHeaders(token) })
  return data
}

export async function sendMessageStream(
  token: string,
  content: string,
  clientMsgId: string,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal,
) {
  const response = await fetch('/api/chat/message', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(token),
    },
    body: JSON.stringify({ content, client_msg_id: clientMsgId }),
    signal,
  })
  if (!response.ok) {
    throw new Error(`发送失败（${response.status}）`)
  }
  const reader = response.body?.getReader()
  if (!reader) throw new Error('浏览器不支持流式响应')
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r/g, '')
    let index = buffer.indexOf('\n\n')
    while (index >= 0) {
      const block = buffer.slice(0, index)
      buffer = buffer.slice(index + 2)
      let event = 'message'
      let dataText = ''
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        if (line.startsWith('data:')) dataText += line.slice(5).trim()
      }
      if (dataText) {
        try {
          onEvent(event, JSON.parse(dataText))
        } catch {
          // 忽略无法解析的片段
        }
      }
      index = buffer.indexOf('\n\n')
    }
  }
}