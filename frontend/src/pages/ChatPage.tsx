import { Button, Card, Input, Space, Typography } from 'antd'

const { Title, Paragraph } = Typography

function ChatPage() {
  return (
    <Card style={{ maxWidth: 720, margin: '80px auto' }}>
      <Space direction="vertical" size="middle" style={{ width: '100%' }}>
        <Title level={3}>消费者聊天 /chat</Title>
        <Paragraph type="secondary">聊天窗口占位页面，后续接入消息流与 SSE。</Paragraph>
        <Input placeholder="请输入您的问题…" />
        <Button type="primary">发送</Button>
      </Space>
    </Card>
  )
}

export default ChatPage