import { useEffect, useRef, useState } from 'react'
import { Button, Card, Form, Input, Tag, Typography, message } from 'antd'
import { clearToken, getToken, setToken } from '../auth'
import { chatLogin, getChatHistory, getChatStatus, sendMessageStream, transferHuman } from '../api/chat'
import type { ChatMessage, ChatStatus } from '../api/chat'
import { errorMessage } from '../api/client'
import { connectWebSocket } from '../ws'

const { Title, Text } = Typography

const statusLabel: Record<string, { text: string; color: string }> = {
  AI_ACTIVE: { text: 'AI 接待中', color: 'blue' },
  WAITING_HUMAN: { text: '等待人工', color: 'orange' },
  HUMAN_ACTIVE: { text: '人工接待中', color: 'green' },
  ENDED: { text: '已结束', color: 'default' },
}

function ChatPage() {
  const [token, setChatToken] = useState<string | null>(getToken('chat'))
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [status, setStatus] = useState<ChatStatus | null>(null)
  const [input, setInput] = useState('')
  const [streamingText, setStreamingText] = useState('')
  const [sending, setSending] = useState(false)
  const [loading, setLoading] = useState(false)
  const bottomRef = useRef<HTMLDivElement | null>(null)

  const load = async (currentToken: string) => {
    const [history, currentStatus] = await Promise.all([
      getChatHistory(currentToken),
      getChatStatus(currentToken).catch(() => null),
    ])
    setMessages(history)
    setStatus(currentStatus)
  }

  useEffect(() => {
    if (!token) return
    setLoading(true)
    load(token)
      .catch((e) => message.error(errorMessage(e)))
      .finally(() => setLoading(false))

    const ws = connectWebSocket('/ws/chat', token, (event) => {
      if (event.type === 'new_message' && event.message) {
        const incoming = event.message as ChatMessage
        setMessages((prev) =>
          prev.some((item) => item.message_id === incoming.message_id) ? prev : [...prev, incoming],
        )
      }
    })
    return () => ws.close()
  }, [token])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingText])

  const handleLogin = async (values: { account: string; password: string }) => {
    try {
      const newToken = await chatLogin(values.account, values.password)
      setToken('chat', newToken)
      setChatToken(newToken)
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const handleSend = async () => {
    const content = input.trim()
    if (!content || !token || sending) return
    const clientMsgId =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random()}`
    const tempUserMessage: ChatMessage = {
      message_id: `tmp-${clientMsgId}`,
      sender_type: 'user',
      content,
      msg_type: 'text',
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, tempUserMessage])
    setInput('')
    setSending(true)
    setStreamingText('')
    let streamed = ''
    try {
      await sendMessageStream(token, content, clientMsgId, (event, data) => {
        if (event === 'delta' && typeof data.content === 'string') {
          streamed += data.content
          setStreamingText(streamed)
        }
        if (event === 'done' && typeof data.conversation_status === 'string') {
          setStatus((prev) =>
            prev ? { ...prev, conversation_status: data.conversation_status as string } : prev,
          )
        }
      })
      await load(token)
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setStreamingText('')
      setSending(false)
    }
  }

  const handleTransfer = async () => {
    if (!token) return
    try {
      await transferHuman(token)
      await load(token)
      message.success('已为您转接人工，请稍候')
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  if (!token) {
    return (
      <div className="login-shell">
        <Card className="login-card">
          <Title level={3}>篮球鞋电商客服</Title>
          <Text type="secondary">消费者登录</Text>
          <Form layout="vertical" onFinish={handleLogin} style={{ marginTop: 20 }}>
            <Form.Item name="account" label="账号" rules={[{ required: true, message: '请输入账号' }]}>
              <Input placeholder="例如 zhangsan" />
            </Form.Item>
            <Form.Item name="password" label="密码" rules={[{ required: true, message: '请输入密码' }]}>
              <Input.Password placeholder="预置密码 123456" />
            </Form.Item>
            <Button type="primary" htmlType="submit" block>
              登录
            </Button>
          </Form>
        </Card>
      </div>
    )
  }

  const badge = statusLabel[status?.conversation_status || 'AI_ACTIVE'] || statusLabel.AI_ACTIVE

  return (
    <div className="chat-shell">
      <Card className="chat-card" loading={loading}>
        <div className="chat-header">
          <div>
            <Title level={4} style={{ margin: 0 }}>
              AI 客服
            </Title>
            <Tag color={badge.color} style={{ marginTop: 6 }}>
              {badge.text}
            </Tag>
          </div>
          <Button danger onClick={handleTransfer} disabled={status?.conversation_status === 'HUMAN_ACTIVE'}>
            转人工
          </Button>
        </div>

        <div className="chat-messages">
          {messages.length === 0 && <Text type="secondary">暂无消息，发送第一条消息开始咨询。</Text>}
          {messages.map((item) => {
            if (item.sender_type === 'system') {
              return (
                <div className="system-line" key={item.message_id}>
                  {item.content}
                </div>
              )
            }
            const isUser = item.sender_type === 'user'
            const isHuman = item.sender_type === 'human'
            return (
              <div className={`message-row ${isUser ? 'right' : 'left'}`} key={item.message_id}>
                <div className={`bubble ${isUser ? 'user-bubble' : 'assistant-bubble'}`}>
                  {isHuman && <div className="identity">人工客服 {item.sender_id || ''}</div>}
                  <div>{item.content}</div>
                </div>
              </div>
            )
          })}
          {streamingText && (
            <div className="message-row left">
              <div className="bubble assistant-bubble">
                <div>{streamingText}</div>
                <span className="stream-cursor">▍</span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="chat-input-row">
          <Input.TextArea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="请输入您的问题…"
            autoSize={{ minRows: 1, maxRows: 4 }}
            onPressEnter={(e) => {
              if (!e.shiftKey) {
                e.preventDefault()
                handleSend()
              }
            }}
          />
          <Button type="primary" loading={sending} onClick={handleSend}>
            发送
          </Button>
          <Button
            type="link"
            onClick={() => {
              clearToken('chat')
              setChatToken(null)
            }}
          >
            退出
          </Button>
        </div>
      </Card>
    </div>
  )
}

export default ChatPage