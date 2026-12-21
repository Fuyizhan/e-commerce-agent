import { useEffect, useRef, useState } from 'react'
import { Button, Card, Input, Modal, Popconfirm, Space, Table, Tabs, message } from 'antd'
import { useOutletContext } from 'react-router-dom'
import { createMock, deleteMock, listMock, updateMock } from '../../api/agent'
import { errorMessage } from '../../api/client'

const tableConfig: Record<string, { label: string; pk: string; fields: string[]; template: Record<string, any> }> = {
  user: {
    label: 'user',
    pk: 'user_id',
    fields: ['user_id', 'nickname', 'account', 'password', 'created_at'],
    template: { user_id: 'U004', nickname: '新用户', account: 'user4', password: '123456' },
  },
  product: {
    label: 'product',
    pk: 'sku_id',
    fields: ['sku_id', 'product_name', 'brand', 'colorway', 'price', 'stock', 'size_list', 'fit_desc', 'tech_desc', 'status'],
    template: { sku_id: 'SKU1006', product_name: '新球鞋', brand: 'BALLER', colorway: '黑白', price: 799, stock: 10, size_list: ['41', '42', '43'], fit_desc: '标准码', tech_desc: '', status: '在售' },
  },
  order: {
    label: 'order',
    pk: 'order_id',
    fields: ['order_id', 'user_id', 'sku_id', 'product_name', 'size', 'amount', 'order_status', 'create_time', 'pay_time', 'ship_time', 'receiver_address'],
    template: { order_id: 'ORD1007', user_id: 'U001', sku_id: 'SKU1001', product_name: '锋速篮球鞋', size: '42', amount: 899, order_status: '待发货', create_time: new Date().toISOString(), receiver_address: '' },
  },
  logistics: {
    label: 'logistics',
    pk: 'tracking_no',
    fields: ['tracking_no', 'order_id', 'carrier', 'logistics_status', 'current_node', 'trace', 'estimated_delivery', 'update_time'],
    template: { tracking_no: 'LOG1005', order_id: 'ORD1001', carrier: '顺丰速运', logistics_status: '已发货', current_node: '', trace: [], update_time: new Date().toISOString() },
  },
  after_sale: {
    label: 'after_sale',
    pk: 'after_sale_id',
    fields: ['after_sale_id', 'order_id', 'user_id', 'type', 'reason', 'apply_time', 'as_status', 'refund_amount', 'refund_progress', 'update_time'],
    template: { after_sale_id: 'AS1004', order_id: 'ORD1001', user_id: 'U001', type: '退货退款', reason: '', as_status: '待审核', refund_progress: '' },
  },
}

function MockPage() {
  const { token } = useOutletContext<{ token: string }>()
  const [table, setTable] = useState('user')
  const [rows, setRows] = useState<Record<string, any>[]>([])
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [jsonText, setJsonText] = useState('')
  const requestSeq = useRef(0)

  const load = async (currentTable = table) => {
    const seq = ++requestSeq.current
    setLoading(true)
    setRows([])
    try {
      const data = await listMock(token, currentTable)
      if (seq === requestSeq.current) {
        setRows(Array.isArray(data) ? data : [])
      }
    } catch (e) {
      if (seq === requestSeq.current) message.error(errorMessage(e))
    } finally {
      if (seq === requestSeq.current) setLoading(false)
    }
  }

  useEffect(() => {
    setRows([])
    load(table)
    return () => {
      requestSeq.current += 1
    }
  }, [token, table])

  const openCreate = () => {
    setEditingId(null)
    setJsonText(JSON.stringify(tableConfig[table].template, null, 2))
    setOpen(true)
  }

  const openEdit = (record: Record<string, any>) => {
    setEditingId(String(record[tableConfig[table].pk]))
    setJsonText(JSON.stringify(record, null, 2))
    setOpen(true)
  }

  const submit = async () => {
    let payload: Record<string, any>
    try {
      payload = JSON.parse(jsonText)
    } catch {
      message.error('JSON 格式不正确')
      return
    }
    try {
      if (editingId) {
        await updateMock(token, table, editingId, payload)
        message.success('更新成功')
      } else {
        await createMock(token, table, payload)
        message.success('新增成功')
      }
      setOpen(false)
      await load()
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const remove = async (record: Record<string, any>) => {
    try {
      await deleteMock(token, table, String(record[tableConfig[table].pk]))
      message.success('已删除')
      await load()
    } catch (e) {
      message.error(errorMessage(e))
    }
  }

  const columns = tableConfig[table].fields.map((key) => ({
    title: key,
    dataIndex: key,
    ellipsis: true,
    width: 160,
    render: (value: any) => (typeof value === 'object' ? JSON.stringify(value) : String(value ?? '')),
  }))

  return (
    <Card
      title="Mock 数据管理"
      extra={
        <Space>
          <Button onClick={() => load()}>刷新</Button>
          <Button type="primary" onClick={openCreate}>
            新增记录
          </Button>
        </Space>
      }
    >
      <Tabs
        activeKey={table}
        onChange={(key) => {
          setRows([])
          setTable(key)
        }}
        items={Object.keys(tableConfig).map((key) => ({ key, label: tableConfig[key].label }))}
      />
      <Table
        key={table}
        rowKey={(record) => `${table}:${String(record[tableConfig[table].pk])}`}
        loading={loading}
        dataSource={rows}
        columns={[
          ...columns,
          {
            title: '操作',
            fixed: 'right' as const,
            width: 150,
            render: (_: any, record: Record<string, any>) => (
              <Space>
                <Button size="small" onClick={() => openEdit(record)}>编辑</Button>
                <Popconfirm title="确认删除？有关联数据时会被拒绝。" onConfirm={() => remove(record)}>
                  <Button size="small" danger>删除</Button>
                </Popconfirm>
              </Space>
            ),
          },
        ]}
        scroll={{ x: 'max-content' }}
        pagination={{ pageSize: 10 }}
      />
      <Modal title={editingId ? '编辑记录' : '新增记录'} open={open} onOk={submit} onCancel={() => setOpen(false)} width={720} destroyOnHidden>
        <Input.TextArea value={jsonText} onChange={(e) => setJsonText(e.target.value)} rows={18} style={{ fontFamily: 'monospace' }} />
      </Modal>
    </Card>
  )
}

export default MockPage