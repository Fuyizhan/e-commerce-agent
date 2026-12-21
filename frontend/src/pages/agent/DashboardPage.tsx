import { useEffect, useState } from 'react'
import { Alert, Button, Card, Input, Space, Typography, message } from 'antd'
import { useOutletContext } from 'react-router-dom'
import { getDashboard } from '../../api/agent'
import { errorMessage } from '../../api/client'

const { Title, Text } = Typography

function DashboardPage() {
  const { token } = useOutletContext<{ token: string }>()
  const [overview, setOverview] = useState<Record<string, any> | null>(null)
  const [conversationId, setConversationId] = useState('')
  const [traceInfo, setTraceInfo] = useState<Record<string, any> | null>(null)

  const load = async () => {
    try {
      setOverview(await getDashboard(token, 'overview'))
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  useEffect(() => {
    load()
  }, [token])

  const showInfo = async (suffix: string) => {
    try {
      const data = await getDashboard(token, suffix)
      message.info(data.message || '请前往 Langfuse 查看')
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const queryTrace = async () => {
    if (!conversationId.trim()) return
    try {
      setTraceInfo(await getDashboard(token, `trace/${conversationId.trim()}`))
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      <Card title="Agent 运行看板">
        <Alert
          type="info"
          showIcon
          message="V1 完整 trace、工具调用、Token 与耗时通过 Langfuse Cloud UI 查看"
          description={overview?.message || '加载中…'}
        />
        <Space wrap style={{ marginTop: 16 }}>
          {overview?.langfuse_url && (
            <Button type="primary" href={overview.langfuse_url} target="_blank">
              打开 Langfuse 看板
            </Button>
          )}
          <Button onClick={() => showInfo('tools')}>工具明细说明</Button>
          <Button onClick={() => showInfo('retrieval')}>检索明细说明</Button>
          <Button onClick={() => showInfo('traces')}>链路说明</Button>
        </Space>
      </Card>

      <Card title="按会话查看链路">
        <Space.Compact style={{ width: '100%', maxWidth: 600 }}>
          <Input
            value={conversationId}
            onChange={(e) => setConversationId(e.target.value)}
            placeholder="输入 conversation_id，例如 C001"
          />
          <Button type="primary" onClick={queryTrace}>查询</Button>
        </Space.Compact>
        {traceInfo && (
          <div style={{ marginTop: 16 }}>
            <Title level={5}>会话 {traceInfo.session_id}</Title>
            <Text>{traceInfo.message}</Text>
            <div style={{ marginTop: 8 }}>
              <Button href={traceInfo.langfuse_url} target="_blank">前往 Langfuse 查看</Button>
            </div>
          </div>
        )}
      </Card>
    </Space>
  )
}

export default DashboardPage