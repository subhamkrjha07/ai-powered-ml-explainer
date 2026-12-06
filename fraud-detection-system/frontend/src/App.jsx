import React, { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Database,
  DollarSign,
  Pause,
  Play,
  Plus,
  RefreshCw,
  ShieldAlert,
  Zap,
} from 'lucide-react'
import { api } from './api'
import { FraudTrendsChart, ModelSignalsPanel } from './components/FraudTrendsChart'
import { TransactionDrawer } from './components/TransactionDrawer'
import { SimulateModal } from './components/SimulateModal'

function formatCurrency(val) {
  return '$' + Number(val || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function formatTime(isoOrSql) {
  if (!isoOrSql) return '—'
  const str = String(isoOrSql)
  return str.length >= 19 ? str.slice(11, 19) : str
}

export default function App() {
  const [summary, setSummary] = useState(null)
  const [transactions, setTransactions] = useState([])
  const [trends, setTrends] = useState([])
  const [accounts, setAccounts] = useState([])
  const [modelInfo, setModelInfo] = useState(null)
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [search, setSearch] = useState('')
  const [autoStream, setAutoStream] = useState(false)
  const [selectedTx, setSelectedTx] = useState(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [lastBanner, setLastBanner] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const refreshAll = useCallback(async () => {
    try {
      const [sumRes, txRes, trendRes, accRes, modelRes] = await Promise.all([
        api.getSummary(),
        api.getTransactions(statusFilter, search, 60),
        api.getTrends(24),
        api.getAccounts(),
        api.getModelInfo(),
      ])
      setSummary(sumRes)
      setTransactions(txRes.transactions || [])
      setTrends(trendRes.trends || [])
      setAccounts(accRes.accounts || [])
      setModelInfo(modelRes)
      setError('')
    } catch (err) {
      setError(err.message || 'Unable to reach Flask fraud API')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, search])

  useEffect(() => {
    refreshAll()
  }, [refreshAll])

  const triggerSimulate = useCallback(
    async (scenario = 'random') => {
      try {
        const res = await api.simulateTransaction(scenario)
        setLastBanner({
          ref: res.transaction.transaction_ref,
          status: res.evaluation.status,
          prob: (res.evaluation.fraud_probability * 100).toFixed(1),
          ms: res.evaluation.inference_ms,
          merchant: res.transaction.merchant_name,
          amount: res.transaction.amount,
        })
        await refreshAll()
      } catch (err) {
        setError(err.message)
      }
    },
    [refreshAll],
  )

  useEffect(() => {
    if (!autoStream) return undefined
    const id = setInterval(() => {
      triggerSimulate('random')
    }, 3200)
    return () => clearInterval(id)
  }, [autoStream, triggerSimulate])

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <ShieldAlert size={22} />
          </div>
          <div>
            <h1>SentinelPay · Real-Time Fraud Command Center</h1>
            <div className="brand-sub">
              <span className={`live-dot ${autoStream ? '' : 'paused'}`} />
              <span>{autoStream ? 'Live Stream Active (3.2s)' : 'Stream Standby'}</span>
              <span>·</span>
              <Database size={12} />
              <span>Engine: {summary?.db_engine || 'MYSQL / RELATIONAL'}</span>
              <span>·</span>
              <span className="mono">{modelInfo?.model_version || 'xgb-fraud-v1.0'}</span>
            </div>
          </div>
        </div>

        <div className="toolbar">
          <button
            className={`btn ${autoStream ? 'btn-danger' : 'btn-success'}`}
            onClick={() => setAutoStream((v) => !v)}
          >
            {autoStream ? <Pause size={14} /> : <Play size={14} />}
            {autoStream ? 'Pause Live Stream' : 'Start Live Stream'}
          </button>

          <button className="btn" onClick={() => triggerSimulate('normal')}>
            <CheckCircle2 size={14} color="#10b981" /> Sim Normal
          </button>

          <button className="btn btn-danger" onClick={() => triggerSimulate('geo_anomaly')}>
            <AlertTriangle size={14} /> Sim Geo Attack
          </button>

          <button className="btn btn-danger" onClick={() => triggerSimulate('wire_drain')}>
            <Ban size={14} /> Sim Wire Drain
          </button>

          <button className="btn btn-primary" onClick={() => setModalOpen(true)}>
            <Plus size={14} /> Custom Tx
          </button>

          <button className="btn" onClick={refreshAll} title="Refresh dashboard">
            <RefreshCw size={14} />
          </button>
        </div>
      </header>

      {error && (
        <div
          className="panel"
          style={{
            marginBottom: 16,
            borderColor: 'rgba(239,68,68,0.5)',
            background: 'rgba(239,68,68,0.12)',
            color: '#fecaca',
          }}
        >
          API Connection Notice: {error}
        </div>
      )}

      {lastBanner && (
        <div
          className="panel"
          style={{
            marginBottom: 16,
            padding: '10px 16px',
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
            borderColor:
              lastBanner.status === 'APPROVED'
                ? 'rgba(16, 185, 129, 0.4)'
                : 'rgba(239, 68, 68, 0.65)',
            background:
              lastBanner.status === 'APPROVED'
                ? 'rgba(16, 185, 129, 0.08)'
                : 'rgba(239, 68, 68, 0.14)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: '0.84rem' }}>
            <Zap size={15} color={lastBanner.status === 'APPROVED' ? '#10b981' : '#ef4444'} />
            <span>
              Evaluated <strong className="mono">{lastBanner.ref}</strong> ({lastBanner.merchant} ·{' '}
              <strong className="mono">{formatCurrency(lastBanner.amount)}</strong>)
            </span>
            <span className={`badge badge-${lastBanner.status}`}>{lastBanner.status}</span>
          </div>
          <div className="mono" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
            Risk: <strong>{lastBanner.prob}%</strong> · Scored in <strong>{lastBanner.ms} ms</strong>
          </div>
        </div>
      )}

      {/* KPI Strip */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Total Volume Monitored</span>
            <DollarSign size={16} color="#3b82f6" />
          </div>
          <div className="kpi-value tabular">{formatCurrency(summary?.total_volume)}</div>
          <div className="kpi-foot">{summary?.total_transactions ?? 0} total evaluated transfers</div>
        </div>

        <div className="kpi-card alert-card">
          <div className="kpi-header">
            <span>Flagged / Blocked Transfers</span>
            <ShieldAlert size={16} color="#ef4444" />
          </div>
          <div className="kpi-value tabular" style={{ color: '#fca5a5' }}>
            {(summary?.flagged_count ?? 0) + (summary?.blocked_count ?? 0)}
          </div>
          <div className="kpi-foot">
            {summary?.blocked_count ?? 0} blocked · {summary?.flagged_count ?? 0} flagged (
            {summary?.alert_rate_pct ?? 0}%)
          </div>
        </div>

        <div className="kpi-card alert-card">
          <div className="kpi-header">
            <span>Exposure Prevented</span>
            <Ban size={16} color="#f87171" />
          </div>
          <div className="kpi-value tabular" style={{ color: '#fecaca' }}>
            {formatCurrency(summary?.prevented_exposure)}
          </div>
          <div className="kpi-foot">{summary?.open_flags ?? 0} open Fraud_Flags awaiting review</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Avg ML Scoring Latency</span>
            <Activity size={16} color="#10b981" />
          </div>
          <div className="kpi-value mono" style={{ color: '#6ee7b7' }}>
            {summary?.avg_inference_ms ?? '—'} ms
          </div>
          <div className="kpi-foot">
            Avg risk score: {((summary?.avg_fraud_probability ?? 0) * 100).toFixed(2)}%
          </div>
        </div>
      </section>

      {/* Charts & ML Telemetry */}
      <section className="charts-grid">
        <FraudTrendsChart trends={trends} />
        <ModelSignalsPanel modelInfo={modelInfo} />
      </section>

      {/* Live Transaction Feed */}
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Live Transaction Monitoring Feed</h2>
            <div className="panel-sub">
              Flagged and blocked transfers are highlighted in red — click any row to inspect SQL behavioral history &amp; ML triggers
            </div>
          </div>

          <div className="feed-controls">
            <div className="filter-tabs">
              {[
                { key: 'ALL', label: 'All' },
                { key: 'ALERTS', label: 'Flagged & Blocked', red: true },
                { key: 'BLOCKED', label: 'Blocked', red: true },
                { key: 'FLAGGED', label: 'Flagged', red: true },
                { key: 'APPROVED', label: 'Approved' },
              ].map((tab) => {
                const isActive = statusFilter === tab.key
                return (
                  <button
                    key={tab.key}
                    className={`filter-tab ${isActive ? (tab.red ? 'active-red' : 'active') : ''}`}
                    onClick={() => setStatusFilter(tab.key)}
                  >
                    {tab.label}
                  </button>
                )
              })}
            </div>

            <input
              className="search-input"
              type="search"
              placeholder="Search user, merchant, city, ref..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="table-wrap">
          <table className="tx-table">
            <thead>
              <tr>
                <th>Time (UTC)</th>
                <th>Reference</th>
                <th>Account Holder</th>
                <th>Merchant &amp; Channel</th>
                <th>Location</th>
                <th>Amount</th>
                <th>Fraud Score</th>
                <th>Latency</th>
                <th>Decision</th>
              </tr>
            </thead>
            <tbody>
              {loading && transactions.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: 'center', padding: 28, color: 'var(--text-muted)' }}>
                    Loading live transaction stream...
                  </td>
                </tr>
              ) : transactions.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: 'center', padding: 28, color: 'var(--text-muted)' }}>
                    No transactions match the current filter.
                  </td>
                </tr>
              ) : (
                transactions.map((tx) => {
                  const pct = (tx.fraud_probability * 100).toFixed(1)
                  const barColor =
                    tx.status === 'BLOCKED'
                      ? '#ef4444'
                      : tx.status === 'FLAGGED'
                        ? '#f87171'
                        : '#10b981'

                  return (
                    <tr
                      key={tx.transaction_id}
                      className={`tx-row status-${tx.status}`}
                      onClick={() => setSelectedTx(tx)}
                    >
                      <td className="mono" style={{ color: 'var(--text-secondary)', fontSize: '0.78rem' }}>
                        {formatTime(tx.created_at)}
                      </td>
                      <td className="mono" style={{ fontSize: '0.78rem' }}>
                        {tx.transaction_ref}
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{tx.full_name}</div>
                        <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                          {tx.account_number}
                        </div>
                      </td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{tx.merchant_name}</div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                          {tx.channel} · {tx.merchant_category}
                        </div>
                      </td>
                      <td>
                        <div>
                          {tx.location_city}, {tx.location_country}
                        </div>
                        {tx.location_country !== tx.home_country && (
                          <div style={{ fontSize: '0.71rem', color: '#fca5a5' }}>
                            Cross-border (Home: {tx.home_country})
                          </div>
                        )}
                      </td>
                      <td className="mono" style={{ fontWeight: 700 }}>
                        {formatCurrency(tx.amount)}
                      </td>
                      <td>
                        <div className="risk-bar-wrap">
                          <div className="risk-bar">
                            <div
                              className="risk-bar-fill"
                              style={{ width: `${Math.min(100, Number(pct))}%`, background: barColor }}
                            />
                          </div>
                          <span className="mono" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
                            {pct}%
                          </span>
                        </div>
                      </td>
                      <td className="mono" style={{ fontSize: '0.77rem', color: 'var(--text-secondary)' }}>
                        {tx.inference_ms} ms
                      </td>
                      <td>
                        <span className={`badge badge-${tx.status}`}>{tx.status}</span>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      <TransactionDrawer
        transaction={selectedTx}
        onClose={() => setSelectedTx(null)}
        onFlagUpdated={async () => {
          await refreshAll()
          setSelectedTx(null)
        }}
      />

      <SimulateModal
        open={modalOpen}
        accounts={accounts}
        onClose={() => setModalOpen(false)}
        onIngested={async (res) => {
          setLastBanner({
            ref: res.transaction.transaction_ref,
            status: res.evaluation.status,
            prob: (res.evaluation.fraud_probability * 100).toFixed(1),
            ms: res.evaluation.inference_ms,
            merchant: res.transaction.merchant_name,
            amount: res.transaction.amount,
          })
          await refreshAll()
        }}
      />
    </div>
  )
}
