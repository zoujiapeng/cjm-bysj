import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Card, DataTable, Empty, Loading, Notice, PageHeader, StatCard, StatusBadge, formatDate } from '../components'

export default function DashboardPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('/dashboard').then((response) => setData(response.data)).catch((err) => setError(errorMessage(err)))
  }, [])

  if (!data && !error) return <Loading />

  if (user.role === 'student') {
    return (
      <>
        <PageHeader title="首页" description="查看待填写问卷、求助进度和系统通知。" />
        {error && <Notice type="danger">{error}</Notice>}
        <Notice type="warning">{data?.notice}</Notice>
        <div className="stats-grid">
          <StatCard label="开放问卷" value={data?.available_questionnaires} />
          <StatCard label="已完成问卷" value={data?.completed_questionnaires} />
          <StatCard label="处理中求助" value={data?.open_help_requests} />
          <StatCard label="未读通知" value={data?.unread_notifications} />
        </div>
        <div className="two-column">
          <Card title="常用操作">
            <div className="button-row">
              <button className="button primary" onClick={() => navigate('/questionnaires')}>填写心理问卷</button>
              <button className="button" onClick={() => navigate('/help-requests')}>提交求助申请</button>
              <button className="button secondary" onClick={() => navigate('/resources')}>查看心理资源</button>
            </div>
          </Card>
          <Card title="最近填写">
            <p>{data?.latest_submission_at ? formatDate(data.latest_submission_at) : '暂无填写记录'}</p>
          </Card>
        </div>
      </>
    )
  }

  const columns = [
    { key: 'student_name', title: '学生' },
    { key: 'level', title: '等级', render: (value) => <StatusBadge value={value} /> },
    { key: 'status', title: '状态', render: (value) => <StatusBadge value={value} /> },
    { key: 'due_at', title: '处理期限', render: (value) => formatDate(value) },
    { key: 'created_at', title: '创建时间', render: (value) => formatDate(value) },
  ]

  return (
    <>
      <PageHeader title="工作台" description="优先处理紧急、超期和长期未跟进事项。" />
      {error && <Notice type="danger">{error}</Notice>}
      <div className="stats-grid">
        <StatCard label="负责学生" value={data?.student_count} />
        <StatCard label="开放预警" value={data?.open_alert_count} />
        <StatCard label="紧急复核" value={data?.risk_levels?.urgent || 0} tone="danger" />
        <StatCard label="重点关注" value={data?.risk_levels?.high || 0} tone="warning" />
        <StatCard label="待确认" value={data?.pending_alerts} />
        <StatCard label="已超期" value={data?.overdue_alerts} tone="danger" />
        <StatCard label="24小时内随访" value={data?.due_followups} />
        <StatCard label="待处理求助" value={data?.pending_help_requests} />
      </div>
      <Card title="最近预警" actions={<button className="button secondary" onClick={() => navigate('/alerts')}>查看全部</button>}>
        {data?.recent_alerts?.length ? (
          <DataTable columns={columns} rows={data.recent_alerts} onRowClick={() => navigate('/alerts')} />
        ) : <Empty text="当前没有预警" />}
      </Card>
      <Card title="近30天新增预警趋势">
        <DataTable
          keyField="date"
          rows={data?.trend || []}
          columns={[
            { key: 'date', title: '日期' },
            { key: 'concern', title: '一般关注' },
            { key: 'high', title: '重点关注' },
            { key: 'urgent', title: '紧急复核' },
          ]}
          emptyText="近30天没有新增预警"
        />
      </Card>
    </>
  )
}
