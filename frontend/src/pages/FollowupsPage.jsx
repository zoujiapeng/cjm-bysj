import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api'
import { Card, DataTable, Loading, Notice, PageHeader, Pagination, StatusBadge, formatDate } from '../components'

export default function FollowupsPage() {
  const [rows, setRows] = useState([])
  const [pagination, setPagination] = useState(null)
  const [page, setPage] = useState(1)
  const [dueOnly, setDueOnly] = useState(true)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      const response = await api.get('/followups', { params: { due: dueOnly ? 'true' : undefined, page, page_size: 20 } })
      setRows(response.data.items)
      setPagination(response.data.pagination)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [page, dueOnly])

  return (
    <>
      <PageHeader title="随访任务" description="新增随访请从对应预警详情进入，确保记录与预警闭环关联。" />
      {error && <Notice type="danger">{error}</Notice>}
      <Card actions={<label className="checkbox"><input type="checkbox" checked={dueOnly} onChange={(e) => { setPage(1); setDueOnly(e.target.checked) }} /> 仅显示24小时内到期任务</label>}>
        {loading ? <Loading /> : <DataTable rows={rows} columns={[
          { key: 'student_name', title: '学生' },
          { key: 'counselor_name', title: '记录人' },
          { key: 'observed_status', title: '观察状态', render: (v) => <StatusBadge value={v} label={v} /> },
          { key: 'action', title: '处置动作' },
          { key: 'summary', title: '沟通摘要' },
          { key: 'next_followup_at', title: '下次跟进', render: (v) => formatDate(v) },
          { key: 'created_at', title: '记录时间', render: (v) => formatDate(v) },
        ]} />}
        <Pagination pagination={pagination} onChange={setPage} />
      </Card>
    </>
  )
}
