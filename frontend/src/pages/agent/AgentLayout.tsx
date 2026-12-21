import { useEffect, useState } from 'react'
import { Button, Card, Form, Input, Layout, Menu, Tag, Typography, message } from 'antd'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { clearToken, getToken, setToken } from '../../auth'
import { agentLogin } from '../../api/agent'
import { errorMessage } from '../../api/client'
import { connectWebSocket } from '../../ws'

const { Sider, Header, Content } = Layout
const { Title, Text } = Typography

const items = [
  { key: '/agent/conversations', label: '会话管理' },
  { key: '/agent/pending', label: '待接管' },
  { key: '/agent/tickets', label: '工单列表' },
  { key: '/agent/knowledge', label: '知识库' },
  { key: '/agent/mock', label: 'Mock 数据' },
  { key: '/agent/dashboard', label: 'Agent 看板' },
]

function AgentLayout() {
  const [token, setAgentToken] = useState<string | null>(getToken('agent'))
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    if (!token) return
    const ws = connectWebSocket('/ws/agent', token, (data) => {
      window.dispatchEvent(new CustomEvent('agent-ws', { detail: data }))
    })
    return () => ws.close()
  }, [token])

  const handleLogin = async (values: { account: string; password: string }) => {
    try {
      const newToken = await agentLogin(values.account, values.password)
      setToken('agent', newToken)
      setAgentToken(newToken)
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  if (!token) {
    return (
      <div className="login-shell">
        <Card className="login-card">
          <Title level={3}>客服工作台</Title>
          <Text type="secondary">客服登录</Text>
          <Form layout="vertical" onFinish={handleLogin} style={{ marginTop: 20 }}>
            <Form.Item name="account" label="账号" rules={[{ required: true, message: '请输入账号' }]}>
              <Input placeholder="例如 agent1" />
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

  return (
    <Layout style={{ height: '100vh' }}>
      <Sider width={220} theme="dark">
        <div className="agent-brand">篮球鞋客服工作台</div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={items}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header className="agent-header">
          <div>
            <Text strong>客服工作台</Text>
            <Tag color="blue" style={{ marginLeft: 12 }}>
              演示环境
            </Tag>
          </div>
          <Button
            onClick={() => {
              clearToken('agent')
              setAgentToken(null)
            }}
          >
            退出
          </Button>
        </Header>
        <Content className="agent-content">
          <Outlet context={{ token }} />
        </Content>
      </Layout>
    </Layout>
  )
}

export default AgentLayout