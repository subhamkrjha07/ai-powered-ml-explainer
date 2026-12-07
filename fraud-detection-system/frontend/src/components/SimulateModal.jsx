import React, { useState } from 'react'
import { X, Send } from 'lucide-react'
import { api } from '../api'

const CITY_PRESETS = {
  'New York, US': { city: 'New York', country: 'US', lat: 40.7128, lon: -74.006 },
  'London, GB': { city: 'London', country: 'GB', lat: 51.5074, lon: -0.1278 },
  'Lagos, NG': { city: 'Lagos', country: 'NG', lat: 6.5244, lon: 3.3792 },
  'Moscow, RU': { city: 'Moscow', country: 'RU', lat: 55.7558, lon: 37.6173 },
  'Singapore, SG': { city: 'Singapore', country: 'SG', lat: 1.3521, lon: 103.8198 },
  'Tokyo, JP': { city: 'Tokyo', country: 'JP', lat: 35.6762, lon: 139.6503 },
}

export function SimulateModal({ open, accounts, onClose, onIngested }) {
  const [accountId, setAccountId] = useState(accounts[0]?.account_id || 101)
  const [merchantName, setMerchantName] = useState('BitVault Global OTC')
  const [merchantCategory, setMerchantCategory] = useState('CRYPTO_EXCHANGE')
  const [channel, setChannel] = useState('WIRE')
  const [amount, setAmount] = useState('8400')
  const [cityKey, setCityKey] = useState('Lagos, NG')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  if (!open) return null

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      const geo = CITY_PRESETS[cityKey]
      const res = await api.evaluateTransaction({
        account_id: Number(accountId),
        merchant_name: merchantName,
        merchant_category: merchantCategory,
        channel,
        amount: Number(amount),
        location: geo.city,
        location_city: geo.city,
        location_country: geo.country,
        location_lat: geo.lat,
        location_lon: geo.lon,
        device_fingerprint: geo.country === 'US' ? `dev-web-primary` : `dev-untrusted-99`,
      })
      onIngested(res)
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="overlay overlay-center" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '1.08rem' }}>Inject Custom Transaction</h2>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: 2 }}>
              Runs SQL behavioral join + XGBoost scoring via Flask REST API
            </div>
          </div>
          <button className="btn" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="form-grid">
            <label className="field" style={{ gridColumn: '1 / -1' }}>
              Account Holder
              <select value={accountId} onChange={(e) => setAccountId(e.target.value)}>
                {accounts.map((a) => (
                  <option key={a.account_id} value={a.account_id}>
                    {a.full_name} — {a.account_number} (Home: {a.home_city}, Limit: ${a.daily_limit.toLocaleString()})
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              Merchant Name
              <input
                value={merchantName}
                onChange={(e) => setMerchantName(e.target.value)}
                required
              />
            </label>

            <label className="field">
              Amount (USD)
              <input
                type="number"
                step="0.01"
                min="1"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                required
              />
            </label>

            <label className="field">
              Merchant Category
              <select
                value={merchantCategory}
                onChange={(e) => setMerchantCategory(e.target.value)}
              >
                <option value="GROCERIES">GROCERIES</option>
                <option value="DINING">DINING</option>
                <option value="RETAIL">RETAIL</option>
                <option value="TRAVEL">TRAVEL</option>
                <option value="ELECTRONICS">ELECTRONICS</option>
                <option value="JEWELRY">JEWELRY</option>
                <option value="GAMBLING">GAMBLING</option>
                <option value="WIRE_TRANSFER">WIRE_TRANSFER</option>
                <option value="CRYPTO_EXCHANGE">CRYPTO_EXCHANGE</option>
              </select>
            </label>

            <label className="field">
              Payment Channel
              <select value={channel} onChange={(e) => setChannel(e.target.value)}>
                <option value="CARD_PRESENT">CARD_PRESENT</option>
                <option value="MOBILE_APP">MOBILE_APP</option>
                <option value="ACH">ACH</option>
                <option value="ATM">ATM</option>
                <option value="ONLINE">ONLINE</option>
                <option value="WIRE">WIRE</option>
              </select>
            </label>

            <label className="field" style={{ gridColumn: '1 / -1' }}>
              Transaction Location
              <select value={cityKey} onChange={(e) => setCityKey(e.target.value)}>
                {Object.keys(CITY_PRESETS).map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {error && (
            <div style={{ color: 'var(--fraud-sub-text)', fontSize: '0.82rem', marginTop: 10 }}>{error}</div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 18 }}>
            <button type="button" className="btn" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Send size={14} /> {submitting ? 'Scoring...' : 'Evaluate & Ingest'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
