import { useEffect, useState } from 'react'
import { Button, Card, Table, Tag, message } from 'antd'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { listPending, takeoverPending } from '../../api/agent'
import { errorMessage } from '../../api/client'

function PendingPage() {
  const { token } = useOutletContext<{ token: string }>()
  const navigate = useNavigate()
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      setRows(await listPending(token))
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    const handler = (event: Event) => {
      const data = (event as CustomEvent).detail
      if (data.type === 'pending_changed') load()
    }
    window.addEventListener('agent-ws', handler)
    return () => window.removeEventListener('agent-ws', handler)
  }, [token])

  const handleTakeover = async (conversationId: string) => {
    try {
      await takeoverPending(token, conversationId)
      message.success('接管成功')
      navigate(`/agent/conversations?conversation=${conversationId}`)
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  return (
    <Card title="待接管队列" extra={<Button onClick={load}>刷新</Button>}>
      <Table
        rowKey="conversation_id"
        loading={loading}
        dataSource={rows}
        pagination={false}
        columns={[
          { title: '用户', render: (_, r) => `${r.nickname}（${r.user_id}）` },
          { title: '会话ID', dataIndex: 'conversation_id' },
          { title: '开始等待', dataIndex: 'wait_started_at' },
          { title: '未完成工单', dataIndex: 'ticket_count', render: (v) => <Tag color="orange">{v}</Tag> },
          {
            title: '操作',
            render: (_, r) => (
              <Button type="primary" onClick={() => handleTakeover(r.conversation_id)}>
                接管
              </Button>
            ),
          },
        ]}
      />
    </Card>
  )
}

export default PendingPage