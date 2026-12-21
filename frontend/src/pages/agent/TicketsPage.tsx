import { useEffect, useState } from 'react'
import { Button, Card, Space, Table, Tag, message } from 'antd'
import { useOutletContext } from 'react-router-dom'
import { listTickets, updateTicketStatus } from '../../api/agent'
import type { TicketItem } from '../../api/agent'
import { errorMessage } from '../../api/client'

const statusMap: Record<string, { text: string; color: string }> = {
  pending: { text: '待处理', color: 'orange' },
  processing: { text: '处理中', color: 'blue' },
  completed: { text: '已完成', color: 'green' },
}

function TicketsPage() {
  const { token } = useOutletContext<{ token: string }>()
  const [rows, setRows] = useState<TicketItem[]>([])
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      setRows(await listTickets(token))
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [token])

  const changeStatus = async (id: string, status: 'processing' | 'completed') => {
    try {
      await updateTicketStatus(token, id, status)
      message.success('状态已更新')
      await load()
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  return (
    <Card title="未完成工单" extra={<Button onClick={load}>刷新</Button>}>
      <Table
        rowKey="ticket_id"
        loading={loading}
        dataSource={rows}
        pagination={false}
        columns={[
          { title: '工单号', dataIndex: 'ticket_id' },
          { title: '类型', dataIndex: 'type' },
          { title: '用户', render: (_, r) => `${r.nickname || ''}（${r.user_id}）` },
          { title: '订单', dataIndex: 'order_id', render: (v) => v || '-' },
          {
            title: '状态',
            dataIndex: 'status',
            render: (v) => {
              const s = statusMap[v] || { text: v, color: 'default' }
              return <Tag color={s.color}>{s.text}</Tag>
            },
          },
          { title: '创建时间', dataIndex: 'created_at' },
          {
            title: '操作',
            render: (_, r) => (
              <Space>
                {r.status === 'pending' && (
                  <Button onClick={() => changeStatus(r.ticket_id, 'processing')}>标记处理中</Button>
                )}
                {r.status === 'processing' && (
                  <Button type="primary" onClick={() => changeStatus(r.ticket_id, 'completed')}>
                    标记已完成
                  </Button>
                )}
              </Space>
            ),
          },
        ]}
      />
    </Card>
  )
}

export default TicketsPage