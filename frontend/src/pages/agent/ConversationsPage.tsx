import { useEffect, useState } from 'react'
import { Button, Card, Empty, Input, List, Select, Space, Tag, Typography, message } from 'antd'
import { useOutletContext, useSearchParams } from 'react-router-dom'
import { getConversation, listConversations, listUserTickets, sendHumanMessage, takeoverConversation } from '../../api/agent'
import type { ConversationItem, MessageItem, TicketItem } from '../../api/agent'
import { errorMessage } from '../../api/client'
import { decodeToken } from '../../auth'

const { Text, Title } = Typography

const statusLabel: Record<string, { text: string; color: string }> = {
  AI_ACTIVE: { text: 'AI 中', color: 'blue' },
  WAITING_HUMAN: { text: '待接入', color: 'orange' },
  HUMAN_ACTIVE: { text: '人工中', color: 'green' },
  ENDED: { text: '已结束', color: 'default' },
}

function ConversationsPage() {
  const { token } = useOutletContext<{ token: string }>()
  const [searchParams] = useSearchParams()
  const [filter, setFilter] = useState<string>('')
  const [conversations, setConversations] = useState<ConversationItem[]>([])
  const [selectedId, setSelectedId] = useState<string>(searchParams.get('conversation') || '')
  const [detail, setDetail] = useState<{ conversation: ConversationItem; messages: MessageItem[] } | null>(null)
  const [tickets, setTickets] = useState<TicketItem[]>([])
  const [reply, setReply] = useState('')
  const [sending, setSending] = useState(false)
  const agentId = decodeToken(token).sub

  const loadList = async (status = filter) => {
    try {
      const data = await listConversations(token, status || undefined)
      setConversations(data)
      if (!selectedId && data.length) setSelectedId(data[0].conversation_id)
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const loadDetail = async (id = selectedId) => {
    if (!id) return
    try {
      const data = await getConversation(token, id)
      setDetail(data)
      setTickets(await listUserTickets(token, data.conversation.user_id))
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  useEffect(() => {
    loadList()
  }, [token, filter])

  useEffect(() => {
    if (searchParams.get('conversation')) setSelectedId(searchParams.get('conversation') || '')
  }, [searchParams])

  useEffect(() => {
    if (selectedId) loadDetail(selectedId)
  }, [token, selectedId])

  useEffect(() => {
    const handler = (event: Event) => {
      const data = (event as CustomEvent).detail
      if (data.type === 'new_message' && data.conversation_id === selectedId && data.message) {
        setDetail((prev) => {
          if (!prev) return prev
          if (prev.messages.some((m) => m.message_id === data.message.message_id)) return prev
          return { ...prev, messages: [...prev.messages, data.message] }
        })
      }
      if (data.type === 'takeover_success' || data.type === 'pending_changed') {
        loadList()
      }
    }
    window.addEventListener('agent-ws', handler)
    return () => window.removeEventListener('agent-ws', handler)
  }, [selectedId, filter, token])

  const canReply =
    detail?.conversation.status === 'HUMAN_ACTIVE' && detail?.conversation.assigned_agent_id === agentId

  const handleTakeover = async () => {
    if (!selectedId) return
    try {
      await takeoverConversation(token, selectedId)
      message.success('接管成功')
      await loadDetail(selectedId)
      await loadList()
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const handleSend = async () => {
    if (!selectedId || !reply.trim()) return
    setSending(true)
    try {
      await sendHumanMessage(token, selectedId, reply.trim())
      setReply('')
      await loadDetail(selectedId)
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="conversation-layout">
      <Card className="conversation-list" styles={{ body: { padding: 12 } }}>
        <Space style={{ marginBottom: 12 }}>
          <Select
            value={filter}
            style={{ width: 120 }}
            onChange={setFilter}
            options={[
              { value: '', label: '全部状态' },
              { value: 'AI_ACTIVE', label: 'AI 中' },
              { value: 'WAITING_HUMAN', label: '待接入' },
              { value: 'HUMAN_ACTIVE', label: '人工中' },
              { value: 'ENDED', label: '已结束' },
            ]}
          />
          <Button onClick={() => loadList()}>刷新</Button>
        </Space>
        <List
          dataSource={conversations}
          locale={{ emptyText: <Empty description="暂无会话" /> }}
          renderItem={(item) => {
            const badge = statusLabel[item.status] || statusLabel.ENDED
            return (
              <List.Item
                onClick={() => setSelectedId(item.conversation_id)}
                style={{
                  cursor: 'pointer',
                  padding: 10,
                  borderRadius: 8,
                  background: selectedId === item.conversation_id ? '#eff6ff' : '#f8fafc',
                  marginBottom: 8,
                }}
              >
                <div style={{ width: '100%' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <Text strong>{item.nickname || item.user_id}</Text>
                    <Tag color={badge.color}>{badge.text}</Tag>
                  </div>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {item.conversation_id}
                  </Text>
                </div>
              </List.Item>
            )
          }}
        />
      </Card>

      <Card
        className="conversation-chat"
        title={detail ? `${detail.conversation.nickname}（${detail.conversation.user_id}）` : '聊天记录'}
        extra={
          detail && (
            <Button
              type="primary"
              disabled={detail.conversation.status === 'HUMAN_ACTIVE'}
              onClick={handleTakeover}
            >
              人工接管
            </Button>
          )
        }
      >
        <div className="agent-message-list">
          {!detail && <Empty description="请选择一个会话" />}
          {detail?.messages.map((item) => {
            if (item.sender_type === 'system') {
              return (
                <div key={item.message_id} className="system-line">
                  {item.content}
                </div>
              )
            }
            const isUser = item.sender_type === 'user'
            const isHuman = item.sender_type === 'human'
            return (
              <div key={item.message_id} className={`message-row ${isUser ? 'right' : 'left'}`}>
                <div className={`bubble ${isUser ? 'user-bubble' : 'assistant-bubble'}`}>
                  {isHuman && <div className="identity">人工客服 {item.sender_id}</div>}
                  <div>{item.content}</div>
                </div>
              </div>
            )
          })}
        </div>
        <div className="chat-input-row">
          <Input.TextArea
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            disabled={!canReply}
            placeholder={canReply ? '输入人工回复…' : '接管并处于人工中后才可回复'}
            autoSize={{ minRows: 1, maxRows: 3 }}
          />
          <Button type="primary" loading={sending} disabled={!canReply} onClick={handleSend}>
            发送
          </Button>
        </div>
      </Card>

      <Card className="conversation-tickets" title="该用户未完成工单">
        {tickets.length === 0 && <Empty description="暂无待办工单" />}
        {tickets.map((ticket) => (
          <div key={ticket.ticket_id} className="ticket-mini">
            <Title level={5} style={{ margin: 0 }}>
              {ticket.ticket_id} · {ticket.type}
            </Title>
            <Text type="secondary">
              {ticket.order_id || '无订单'} · {ticket.status}
            </Text>
          </div>
        ))}
      </Card>
    </div>
  )
}

export default ConversationsPage