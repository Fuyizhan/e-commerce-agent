import { Card, Typography } from 'antd'

const { Title, Paragraph } = Typography

interface AgentPlaceholderProps {
  title: string
}

function AgentPlaceholder({ title }: AgentPlaceholderProps) {
  return (
    <Card style={{ maxWidth: 720, margin: '80px auto' }}>
      <Title level={3}>客服 · {title}</Title>
      <Paragraph type="secondary">客服端页面占位，后续接入对应接口与 WS。</Paragraph>
    </Card>
  )
}

export default AgentPlaceholder