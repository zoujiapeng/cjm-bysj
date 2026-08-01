import { useEffect, useState } from 'react'
import api, { downloadFile, errorMessage } from '../api'
import { Card, DataTable, Loading, Notice, PageHeader, StatCard } from '../components'

export default function ReportsPage() {
  const [days, setDays] = useState(30)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const response = await api.get('/reports/overview', { params: { days } })
      setData(response.data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [days])

  return (
    <>
      <PageHeader
        title="统计报表"
        description="展示筛查、预警、随访和处置效率，不用于对个人作医学结论。"
        actions={<div className="button-row"><select value={days} onChange={(e) => setDays(Number(e.target.value))}><option value="7">近7天</option><option value="30">近30天</option><option value="90">近90天</option><option value="365">近一年</option></select></div>}
      />
      {error && <Notice type="danger">{error}</Notice>}
      {loading || !data ? <Loading /> : <>
        <div className="stats-grid">
          <StatCard label="学生总数" value={data.student_count} />
          <StatCard label="一般关注" value={data.risk_distribution.concern} />
          <StatCard label="重点关注" value={data.risk_distribution.high} tone="warning" />
          <StatCard label="紧急复核" value={data.risk_distribution.urgent} tone="danger" />
          <StatCard label="期间随访" value={data.followup_count} />
          <StatCard label="主动求助" value={data.help_request_count} />
          <StatCard label="超期预警" value={data.overdue_alerts} tone="danger" />
          <StatCard label="平均首次响应" value={data.average_first_response_hours == null ? '-' : `${data.average_first_response_hours} 小时`} />
        </div>
        <Card title="导出数据">
          <div className="button-row">
            <button className="button secondary" onClick={() => downloadFile('/reports/export?type=students', 'students.csv')}>学生风险概览</button>
            <button className="button secondary" onClick={() => downloadFile('/reports/export?type=alerts', 'alerts.csv')}>预警记录</button>
            <button className="button secondary" onClick={() => downloadFile('/reports/export?type=followups', 'followups.csv')}>随访记录</button>
            <button className="button secondary" onClick={() => downloadFile('/reports/export?type=help_requests', 'help_requests.csv')}>求助记录</button>
          </div>
        </Card>
        <div className="two-column">
          <Card title="当前风险分布">
            <Distribution rows={[
              ['低风险', data.risk_distribution.low],
              ['一般关注', data.risk_distribution.concern],
              ['重点关注', data.risk_distribution.high],
              ['紧急复核', data.risk_distribution.urgent],
            ]} total={data.student_count} />
          </Card>
          <Card title={`近${data.days}天预警等级`}>
            <Distribution rows={[
              ['一般关注', data.alert_levels.concern],
              ['重点关注', data.alert_levels.high],
              ['紧急复核', data.alert_levels.urgent],
            ]} />
          </Card>
        </div>
        <Card title="学院风险分布">
          <DataTable rows={data.department_distribution} keyField="department" columns={[
            { key: 'department', title: '学院' },
            { key: 'low', title: '低风险' },
            { key: 'concern', title: '一般关注' },
            { key: 'high', title: '重点关注' },
            { key: 'urgent', title: '紧急复核' },
          ]} />
        </Card>
        <Card title="新增预警趋势">
          <DataTable rows={data.daily_alerts} keyField="date" columns={[
            { key: 'date', title: '日期' },
            { key: 'concern', title: '一般关注' },
            { key: 'high', title: '重点关注' },
            { key: 'urgent', title: '紧急复核' },
          ]} emptyText="所选周期内没有新增预警" />
        </Card>
        <Card title="问卷完成情况">
          <DataTable rows={data.questionnaires} columns={[
            { key: 'title', title: '问卷' },
            { key: 'status', title: '状态' },
            { key: 'eligible', title: '应填人数' },
            { key: 'completed', title: '已填人数' },
            { key: 'completion_rate', title: '完成率', render: (v) => `${v}%` },
          ]} />
        </Card>
      </>}
    </>
  )
}

function Distribution({ rows, total }) {
  const maximum = total || Math.max(...rows.map(([, value]) => value), 1)
  return <div className="distribution">{rows.map(([label, value]) => <div className="distribution-row" key={label}><span>{label}</span><div className="distribution-track"><i style={{ width: `${Math.min(100, value / maximum * 100)}%` }} /></div><strong>{value}</strong></div>)}</div>
}
