import React, { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Database,
  Moon,
  Pause,
  Play,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sun,
  Zap,
} from 'lucide-react'
import { api } from './api'
import { FraudTrendsChart, ModelSignalsPanel } from './components/FraudTrendsChart'
import { TransactionDrawer } from './components/TransactionDrawer'
import { SimulateModal } from './components/SimulateModal'
import { SimulateSidebar } from './components/SimulateSidebar'

function formatCurrency(val) {
  return '$' + Number(val || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function formatTime(isoOrSql) {
  if (!isoOrSql) return '—'
  const str = String(isoOrSql)
  return str.length >= 19 ? str.slice(11, 19) : str
}

export default function App() {
  const [theme, setTheme] = useState(() => {
    return localStorage.getItem('sentinelpay_theme') || 'light'
  })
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

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('sentinelpay_theme', theme)
  }, [theme])

  const refreshAll = useCallback(async () => {
    try {
      const [sumRes, txRes, trendRes, accRes, modelRes] = await Promise.all([
        api.getSummary(),
        api.getTransactions(statusFilter, search, 50),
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
            <ShieldAlert size={20} />
          </div>
          <div>
            <h1>SentinelPay · Security Operations Dashboard</h1>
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
            {autoStream ? 'Pause Stream' : 'Start Live Stream'}
          </button>

          <button className="btn" onClick={() => triggerSimulate('normal')}>
            <CheckCircle2 size={14} color="var(--accent-green)" /> Sim Normal
          </button>

          <button className="btn btn-danger" onClick={() => triggerSimulate('geo_anomaly')}>
            <AlertTriangle size={14} /> Sim Geo Attack
          </button>

          <button className="btn btn-primary" onClick={() => setModalOpen(true)}>
            <Plus size={14} /> Advanced Tx
          </button>

          <button
            className="btn"
            onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
            aria-label="Toggle day and dark mode"
            title={theme === 'light' ? 'Switch to Dark Mode' : 'Switch to Day Mode'}
          >
            {theme === 'light' ? <Moon size={14} /> : <Sun size={14} color="#f59e0b" />}
            {theme === 'light' ? 'Dark Mode' : 'Day Mode'}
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
            borderColor: 'var(--banner-fraud-border)',
            background: 'var(--banner-fraud-bg)',
            color: 'var(--fraud-row-text)',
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
                ? 'var(--banner-safe-border)'
                : 'var(--banner-fraud-border)',
            background:
              lastBanner.status === 'APPROVED'
                ? 'var(--banner-safe-bg)'
                : 'var(--banner-fraud-bg)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: '0.84rem' }}>
            <Zap
              size={15}
              color={lastBanner.status === 'APPROVED' ? 'var(--accent-green)' : 'var(--accent-red)'}
            />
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

      {/* Top Statistics Row */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Total Transactions Today</span>
            <Activity size={16} color="var(--accent-blue)" />
          </div>
          <div className="kpi-value tabular">
            {summary?.transactions_today ?? summary?.total_transactions ?? 0}
          </div>
          <div className="kpi-foot">
            {formatCurrency(summary?.total_volume)} monitored ({summary?.total_transactions ?? 0} total)
          </div>
        </div>

        <div className="kpi-card alert-card">
          <div className="kpi-header">
            <span>Fraudulent Attempts Blocked</span>
            <ShieldAlert size={16} color="var(--accent-red)" />
          </div>
          <div className="kpi-value tabular" style={{ color: 'var(--kpi-danger-text)' }}>
            {summary?.fraud_attempts_blocked ??
              (summary?.flagged_count ?? 0) + (summary?.blocked_count ?? 0)}
          </div>
          <div className="kpi-foot">
            {summary?.blocked_count ?? 0} blocked · {summary?.flagged_count ?? 0} flagged (
            {summary?.alert_rate_pct ?? 0}%)
          </div>
        </div>

        <div className="kpi-card alert-card">
          <div className="kpi-header">
            <span>Exposure Prevented</span>
            <Ban size={16} color="var(--accent-red)" />
          </div>
          <div className="kpi-value tabular" style={{ color: 'var(--kpi-danger-text)' }}>
            {formatCurrency(summary?.prevented_exposure)}
          </div>
          <div className="kpi-foot">{summary?.open_flags ?? 0} open Fraud_Flags awaiting review</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Avg ML Scoring Latency</span>
            <Zap size={16} color="var(--accent-green)" />
          </div>
          <div className="kpi-value mono" style={{ color: 'var(--kpi-success-text)' }}>
            {summary?.avg_inference_ms ?? '—'} ms
          </div>
          <div className="kpi-foot">
            Avg risk score: {((summary?.avg_fraud_probability ?? 0) * 100).toFixed(2)}%
          </div>
        </div>
      </section>

      {/* Central Live Feed (50 latest) + Side Transaction Simulator */}
      <section className="workspace-split" style={{ marginBottom: 18 }}>
        <div className="panel">
          <div className="panel-head">
            <div>
              <h2 className="panel-title">Live Transaction Feed (Latest 50)</h2>
              <div className="panel-sub">
                Safe transfers (<span className="mono">is_fraud = false</span>) highlight green · Fraudulent transfers (<span className="mono">is_fraud = true</span>) highlight bold red with an alert icon
              </div>
            </div>

            <div className="feed-controls">
              <div className="filter-tabs">
                {[
                  { key: 'ALL', label: 'All' },
                  { key: 'ALERTS', label: 'Fraudulent', red: true },
                  { key: 'BLOCKED', label: 'Blocked', red: true },
                  { key: 'FLAGGED', label: 'Flagged', red: true },
                  { key: 'APPROVED', label: 'Safe' },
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
                  <th>Time</th>
                  <th>Reference</th>
                  <th>Account Holder</th>
                  <th>Merchant &amp; Channel</th>
                  <th>Location</th>
                  <th>Amount</th>
                  <th>Fraud Score</th>
                  <th>Verdict</th>
                </tr>
              </thead>
              <tbody>
                {loading && transactions.length === 0 ? (
                  <tr>
                    <td colSpan={8} style={{ textAlign: 'center', padding: 28, color: 'var(--text-muted)' }}>
                      Loading latest 50 transactions...
                    </td>
                  </tr>
                ) : transactions.length === 0 ? (
                  <tr>
                    <td colSpan={8} style={{ textAlign: 'center', padding: 28, color: 'var(--text-muted)' }}>
                      No transactions match the current filter.
                    </td>
                  </tr>
                ) : (
                  transactions.map((tx) => {
                    const isFraud = Boolean(tx.is_fraud) || tx.status === 'FLAGGED' || tx.status === 'BLOCKED'
                    const pct = (tx.fraud_probability * 100).toFixed(1)
                    const barColor = isFraud ? 'var(--accent-red)' : 'var(--accent-green)'

                    return (
                      <tr
                        key={tx.transaction_id}
                        className={`tx-row ${isFraud ? 'row-fraud' : 'row-safe'}`}
                        onClick={() => setSelectedTx(tx)}
                      >
                        <td className="mono" style={{ fontSize: '0.78rem' }}>
                          {formatTime(tx.created_at)}
                        </td>
                        <td className="mono" style={{ fontSize: '0.78rem' }}>
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                            {isFraud ? (
                              <AlertTriangle size={14} color="var(--accent-red)" aria-label="Fraud alert" />
                            ) : (
                              <CheckCircle2 size={14} color="var(--accent-green)" aria-label="Safe" />
                            )}
                            {tx.transaction_ref}
                          </span>
                        </td>
                        <td>
                          <div>{tx.full_name}</div>
                          <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                            #{tx.account_id} · {tx.account_number}
                          </div>
                        </td>
                        <td>
                          <div>{tx.merchant_name}</div>
                          <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                            {tx.channel} · {tx.merchant_category}
                          </div>
                        </td>
                        <td>
                          <div>
                            {tx.location_city}, {tx.location_country}
                          </div>
                          {tx.location_country !== tx.home_country && (
                            <div style={{ fontSize: '0.71rem', color: 'var(--fraud-sub-text)' }}>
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
                            <span className="mono" style={{ fontSize: '0.78rem' }}>
                              {pct}%
                            </span>
                          </div>
                        </td>
                        <td>
                          <span className={`badge badge-${tx.status}`}>
                            {isFraud && <AlertTriangle size={11} />}
                            {tx.status}
                          </span>
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>

        <SimulateSidebar
          accounts={accounts}
          onEvaluated={async (res) => {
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
      </section>

      {/* Charts & ML Telemetry */}
      <section className="charts-grid">
        <FraudTrendsChart trends={trends} />
        <ModelSignalsPanel modelInfo={modelInfo} />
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
