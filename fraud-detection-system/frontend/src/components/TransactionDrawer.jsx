import React, { useEffect, useState } from 'react'
import { X, ShieldAlert, CheckCircle2, Ban, Activity, Database } from 'lucide-react'
import { api } from '../api'

export function TransactionDrawer({ transaction, onClose, onFlagUpdated }) {
  const [profile, setProfile] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [notes, setNotes] = useState('')

  useEffect(() => {
    if (!transaction) return
    setNotes(transaction.reviewer_notes || '')
    let active = true
    api
      .getUserProfile(transaction.user_id)
      .then((res) => {
        if (active) setProfile(res)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [transaction])

  if (!transaction) return null

  const probPct = (Number(transaction.fraud_probability) * 100).toFixed(1)
  const isAlert = transaction.status === 'FLAGGED' || transaction.status === 'BLOCKED'
  const beh = profile?.behavioral_summary

  async function handleReview(status) {
    if (!transaction.flag_id) return
    setSubmitting(true)
    try {
      await api.reviewFlag(transaction.flag_id, status, notes)
      onFlagUpdated()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              {transaction.transaction_ref}
            </div>
            <h2 style={{ margin: '2px 0 0', fontSize: '1.15rem' }}>
              {transaction.merchant_name}
            </h2>
          </div>
          <button className="btn" onClick={onClose} aria-label="Close drawer">
            <X size={16} />
          </button>
        </div>

        <div
          className="mini-box"
          style={{
            borderColor: isAlert ? 'var(--banner-fraud-border)' : 'var(--banner-safe-border)',
            background: isAlert ? 'var(--banner-fraud-bg)' : 'var(--banner-safe-bg)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className={`badge badge-${transaction.status}`}>{transaction.status}</span>
            <span className="mono" style={{ fontSize: '1.25rem', fontWeight: 700 }}>
              ${Number(transaction.amount).toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </span>
          </div>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              marginTop: 10,
              fontSize: '0.8rem',
              color: 'var(--text-secondary)',
            }}
          >
            <span>
              Fraud Probability: <strong className="mono">{probPct}%</strong>
            </span>
            <span>
              ML Latency: <strong className="mono">{transaction.inference_ms} ms</strong>
            </span>
          </div>
        </div>

        {transaction.trigger_reasons && transaction.trigger_reasons.length > 0 && (
          <div className="panel" style={{ padding: 14, borderColor: 'rgba(239,68,68,0.3)' }}>
            <div className="panel-title" style={{ fontSize: '0.86rem', marginBottom: 8 }}>
              <ShieldAlert size={16} color="#ef4444" />
              Explainable ML Risk Triggers
            </div>
            <ul className="reason-list">
              {transaction.trigger_reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
        )}

        <div>
          <div className="panel-title" style={{ fontSize: '0.86rem', marginBottom: 8 }}>
            <Database size={15} color="#3b82f6" />
            SQL Behavioral Aggregation ({transaction.full_name})
          </div>
          <div className="stat-pair-grid">
            <div className="mini-box">
              <div className="mini-box-label">30d Avg Spend</div>
              <div className="mini-box-val mono">
                ${beh ? Number(beh.avg_amount_30d).toLocaleString() : '—'}
              </div>
            </div>
            <div className="mini-box">
              <div className="mini-box-label">30d Tx Volume</div>
              <div className="mini-box-val mono">
                {beh ? `${beh.total_tx_30d} txns` : '—'}
              </div>
            </div>
            <div className="mini-box">
              <div className="mini-box-label">1h Velocity / 24h Spend</div>
              <div className="mini-box-val mono">
                {beh ? `${beh.tx_count_1h} tx · $${Number(beh.tx_spend_24h).toLocaleString()}` : '—'}
              </div>
            </div>
            <div className="mini-box">
              <div className="mini-box-label">Prior Flags (30d)</div>
              <div className="mini-box-val mono" style={{ color: beh?.prior_flags_30d > 0 ? 'var(--kpi-danger-text)' : undefined }}>
                {beh ? beh.prior_flags_30d : '—'}
              </div>
            </div>
            <div className="mini-box" style={{ gridColumn: '1 / -1' }}>
              <div className="mini-box-label">Last Recorded Transaction Location</div>
              <div className="mini-box-val" style={{ fontSize: '0.84rem' }}>
                {beh?.last_tx_location || `${transaction.home_city}, ${transaction.home_country}`}
              </div>
            </div>
          </div>
        </div>

        <div>
          <div className="panel-title" style={{ fontSize: '0.86rem', marginBottom: 8 }}>
            <Activity size={15} color="#94a3b8" />
            Transfer Metadata
          </div>
          <div className="stat-pair-grid">
            <div className="mini-box">
              <div className="mini-box-label">Account</div>
              <div className="mini-box-val mono" style={{ fontSize: '0.82rem' }}>
                {transaction.account_number} ({transaction.account_type})
              </div>
            </div>
            <div className="mini-box">
              <div className="mini-box-label">Channel / Category</div>
              <div className="mini-box-val" style={{ fontSize: '0.82rem' }}>
                {transaction.channel} · {transaction.merchant_category}
              </div>
            </div>
            <div className="mini-box">
              <div className="mini-box-label">Origin vs. Home</div>
              <div className="mini-box-val" style={{ fontSize: '0.82rem' }}>
                {transaction.location_city}, {transaction.location_country} (Home: {transaction.home_country})
              </div>
            </div>
            <div className="mini-box">
              <div className="mini-box-label">Device / IP</div>
              <div className="mini-box-val mono" style={{ fontSize: '0.76rem' }}>
                {transaction.device_fingerprint}
              </div>
            </div>
          </div>
        </div>

        {transaction.flag_id && (
          <div className="panel" style={{ padding: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
              <span style={{ fontSize: '0.84rem', fontWeight: 600 }}>Analyst Fraud_Flags Review</span>
              <span className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                Status: {transaction.review_status}
              </span>
            </div>
            <div className="field" style={{ marginBottom: 10 }}>
              <input
                type="text"
                placeholder="Investigation notes (optional)..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                className="btn btn-danger"
                style={{ flex: 1, justifyContent: 'center' }}
                disabled={submitting}
                onClick={() => handleReview('CONFIRMED_FRAUD')}
              >
                <Ban size={15} /> Confirm Fraud
              </button>
              <button
                className="btn btn-success"
                style={{ flex: 1, justifyContent: 'center' }}
                disabled={submitting}
                onClick={() => handleReview('FALSE_POSITIVE')}
              >
                <CheckCircle2 size={15} /> False Positive
              </button>
            </div>
          </div>
        )}
      </aside>
    </div>
  )
}
