import React from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { TrendingUp, Cpu } from 'lucide-react'

export function FraudTrendsChart({ trends }) {
  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2 className="panel-title">
            <TrendingUp size={17} color="#ef4444" />
            Fraud &amp; Transaction Trends (24h Window)
          </h2>
          <div className="panel-sub">
            Time-bucketed SQL aggregation of Approved vs. Flagged &amp; Blocked transfers
          </div>
        </div>
      </div>

      <div style={{ width: '100%', height: 270 }}>
        <ResponsiveContainer>
          <AreaChart data={trends} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
            <defs>
              <linearGradient id="gradApproved" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
              </linearGradient>
              <linearGradient id="gradBlocked" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#ef4444" stopOpacity={0.55} />
                <stop offset="95%" stopColor="#ef4444" stopOpacity={0.04} />
              </linearGradient>
              <linearGradient id="gradFlagged" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.45} />
                <stop offset="95%" stopColor="#f59e0b" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.12)" />
            <XAxis dataKey="label" stroke="#64748b" fontSize={11} />
            <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
            <Tooltip
              contentStyle={{
                backgroundColor: '#0b1220',
                border: '1px solid rgba(148,163,184,0.28)',
                borderRadius: 8,
                fontSize: 12,
                color: '#f1f5f9',
              }}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Area
              type="monotone"
              dataKey="approved_count"
              name="Approved"
              stroke="#10b981"
              strokeWidth={2}
              fill="url(#gradApproved)"
            />
            <Area
              type="monotone"
              dataKey="flagged_count"
              name="Flagged"
              stroke="#f59e0b"
              strokeWidth={2}
              fill="url(#gradFlagged)"
            />
            <Area
              type="monotone"
              dataKey="blocked_count"
              name="Blocked"
              stroke="#ef4444"
              strokeWidth={2.5}
              fill="url(#gradBlocked)"
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

export function ModelSignalsPanel({ modelInfo }) {
  const topFeatures = (modelInfo?.top_features || []).slice(0, 6).map((f) => ({
    name: f.feature.replace(/_/g, ' '),
    importance: Number((f.importance * 100).toFixed(1)),
  }))

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2 className="panel-title">
            <Cpu size={17} color="#3b82f6" />
            ML Model Telemetry &amp; Signal Weights
          </h2>
          <div className="panel-sub">
            {modelInfo?.model_name || 'XGBoost Classifier'} ·{' '}
            {modelInfo?.model_version || 'xgb-fraud-v1.0'}
          </div>
        </div>
      </div>

      <div className="stat-pair-grid" style={{ marginBottom: 12 }}>
        <div className="mini-box">
          <div className="mini-box-label">ROC-AUC / F1 Score</div>
          <div className="mini-box-val mono" style={{ color: '#6ee7b7' }}>
            {modelInfo?.metrics?.roc_auc ?? '—'} / {modelInfo?.metrics?.f1_score ?? '—'}
          </div>
        </div>
        <div className="mini-box">
          <div className="mini-box-label">Single-Tx Inference (p95)</div>
          <div className="mini-box-val mono" style={{ color: '#60a5fa' }}>
            {modelInfo?.latency_benchmark_ms?.p95_ms ?? '—'} ms
          </div>
        </div>
      </div>

      <div style={{ width: '100%', height: 185 }}>
        <ResponsiveContainer>
          <BarChart
            data={topFeatures}
            layout="vertical"
            margin={{ top: 4, right: 16, left: 10, bottom: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.08)" />
            <XAxis type="number" stroke="#64748b" fontSize={11} unit="%" />
            <YAxis
              type="category"
              dataKey="name"
              width={132}
              stroke="#94a3b8"
              fontSize={10.5}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: '#0b1220',
                border: '1px solid rgba(148,163,184,0.28)',
                borderRadius: 8,
                fontSize: 12,
              }}
            />
            <Bar dataKey="importance" name="Feature Weight (%)" fill="#3b82f6" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
