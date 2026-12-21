import { useEffect, useState } from 'react'
import { Button, Card, Form, Input, Modal, Popconfirm, Select, Space, Table, message } from 'antd'
import { useOutletContext } from 'react-router-dom'
import { createKnowledge, deleteKnowledge, listKnowledge, updateKnowledge } from '../../api/agent'
import { errorMessage } from '../../api/client'

function KnowledgePage() {
  const { token } = useOutletContext<{ token: string }>()
  const [rows, setRows] = useState<Record<string, any>[]>([])
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Record<string, any> | null>(null)
  const [form] = Form.useForm()

  const load = async () => {
    setLoading(true)
    try {
      setRows(await listKnowledge(token))
    } catch (e) {
      message.error(errorMessage(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [token])

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({ category: '商品知识', source: '' })
    setOpen(true)
  }

  const openEdit = (record: Record<string, any>) => {
    setEditing(record)
    form.setFieldsValue({
      chunk_id: record.chunk_id,
      category: record.category,
      related_sku: record.related_sku || '',
      source: record.source,
      content: record.content,
    })
    setOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    try {
      if (editing) {
        await updateKnowledge(token, editing.chunk_id, values)
        message.success('知识更新成功')
      } else {
        await createKnowledge(token, values)
        message.success('知识创建成功')
      }
      setOpen(false)
      await load()
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const remove = async (chunkId: string) => {
    try {
      await deleteKnowledge(token, chunkId)
      message.success('已删除')
      await load()
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  return (
    <Card title="知识库管理" extra={<Space><Button onClick={load}>刷新</Button><Button type="primary" onClick={openCreate}>新增 chunk</Button></Space>}>
      <Table
        rowKey="chunk_id"
        loading={loading}
        dataSource={rows}
        pagination={{ pageSize: 10 }}
        columns={[
          { title: 'chunk_id', dataIndex: 'chunk_id', width: 150 },
          { title: '分类', dataIndex: 'category', width: 110 },
          { title: '关联SKU', dataIndex: 'related_sku', width: 120, render: (v) => v || '-' },
          { title: '来源', dataIndex: 'source', width: 130 },
          { title: '内容摘要', dataIndex: 'content', ellipsis: true },
          {
            title: '操作',
            width: 150,
            render: (_, r) => (
              <Space>
                <Button size="small" onClick={() => openEdit(r)}>编辑</Button>
                <Popconfirm title="确认删除该 chunk？" onConfirm={() => remove(r.chunk_id)}>
                  <Button size="small" danger>删除</Button>
                </Popconfirm>
              </Space>
            ),
          },
        ]}
      />
      <Modal title={editing ? '编辑 chunk' : '新增 chunk'} open={open} onOk={submit} onCancel={() => setOpen(false)} destroyOnHidden>
        <Form form={form} layout="vertical">
          <Form.Item name="chunk_id" label="chunk_id" rules={[{ required: true, message: '请输入 chunk_id' }]}>
            <Input disabled={!!editing} />
          </Form.Item>
          <Form.Item name="category" label="分类" rules={[{ required: true }]}>
            <Select options={[{ value: 'FAQ' }, { value: '商品知识' }, { value: '政策' }]} />
          </Form.Item>
          <Form.Item name="related_sku" label="关联 SKU">
            <Input placeholder="商品知识必填，政策/FAQ 可空" />
          </Form.Item>
          <Form.Item name="source" label="来源">
            <Input />
          </Form.Item>
          <Form.Item name="content" label="内容" rules={[{ required: true }]}>
            <Input.TextArea rows={5} />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  )
}

export default KnowledgePage