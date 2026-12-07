import React, { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Send, ShieldAlert } from 'lucide-react'
import { api } from '../api'

export function SimulateSidebar({ accounts, onEvaluated }) {
  const [accountId, setAccountId] = useState(105)
  const [amount, setAmount] = useState('5000')
  const [location, setLocation] = useState('New York')
  const [channel, setChannel] = useState('ONLINE')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (accounts.length > 0 && !accounts.some((a) => a.account_id === Number(accountId))) {
      setAccountId(accounts[0].account_id)
    }
  }, [accounts, accountId])

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      const res = await api.evaluateTransaction({
        account_id: Number(accountId),
        amount: Number(amount),
        location: location.trim(),
        channel,
      })
      setResult(res)
      await onEvaluated(res)
    } catch (err) {
      setError(err.message || 'Evaluation failed')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <aside className="panel simulate-sidebar">
      <div className="panel-head" style={{ marginBottom: 12 }}>
        <div>
          <h2 className="panel-title">
            <ShieldAlert size={17} color="#3b82f6" />
            Simulate Transaction
          </h2>
          <div className="panel-sub">
            Send live payload to <span className="mono">POST /api/evaluate-transaction</span>
          </div>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="sim-form">
        <label className="field">
          Account
          <select value={accountId} onChange={(e) => setAccountId(Number(e.target.value))}>
            {accounts.map((a) => (
              <option key={a.account_id} value={a.account_id}>
                #{a.account_id} · {a.full_name} ({a.home_city})
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          Amount (USD)
          <input
            type="number"
            step="0.01"
            min="1"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="e.g. 5000"
            required
          />
        </label>

        <label className="field">
          Location
          <input
            type="text"
            list="city-suggestions"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="e.g. New York"
            required
          />
          <datalist id="city-suggestions">
            <option value="New York" />
            <option value="Singapore" />
            <option value="London" />
            <option value="San Francisco" />
            <option value="Chicago" />
            <option value="Austin" />
            <option value="Berlin" />
            <option value="Tokyo" />
            <option value="Lagos" />
            <option value="Moscow" />
            <option value="Bucharest" />
          </datalist>
        </label>

        <label className="field">
          Channel
          <select value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="ONLINE">ONLINE</option>
            <option value="WIRE">WIRE</option>
            <option value="CARD_PRESENT">CARD_PRESENT</option>
            <option value="MOBILE_APP">MOBILE_APP</option>
            <option value="ATM">ATM</option>
            <option value="ACH">ACH</option>
          </select>
        </label>

      {error && (
        <div style={{ color: 'var(--fraud-sub-text)', fontSize: '0.8rem' }}>{error}</div>
      )}

      <button type="submit" className="btn btn-primary" style={{ justifyContent: 'center', marginTop: 4 }} disabled={submitting}>
        <Send size={14} /> {submitting ? 'Evaluating...' : 'Submit Transaction'}
      </button>
    </form>

    {result && (
      <div
        className="mini-box"
        style={{
          marginTop: 14,
          borderColor: result.is_fraud ? 'var(--banner-fraud-border)' : 'var(--banner-safe-border)',
          background: result.is_fraud ? 'var(--banner-fraud-bg)' : 'var(--banner-safe-bg)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: '0.84rem', color: result.is_fraud ? 'var(--fraud-row-text)' : 'var(--kpi-success-text)' }}>
            {result.is_fraud ? <AlertTriangle size={15} color="var(--accent-red)" /> : <CheckCircle2 size={15} color="var(--accent-green)" />}
            Verdict: {result.verdict} (pred={result.prediction})
          </span>
            <span className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
              {result.inference_ms} ms
            </span>
          </div>

          <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)', display: 'grid', gap: 3 }}>
            <div>
              Probability: <strong className="mono">{(result.fraud_probability * 100).toFixed(1)}%</strong>
            </div>
            <div>
              SQL 30d Avg: <strong className="mono">${Number(result.user_history_snapshot?.avg_amount_30d || 0).toLocaleString()}</strong>
            </div>
            <div>
              Last Tx Location: <strong>{result.user_history_snapshot?.last_tx_location}</strong>
            </div>
          </div>
        </div>
      )}
    </aside>
  )
}
