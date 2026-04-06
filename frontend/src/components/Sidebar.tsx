import React from 'react';

interface SidebarProps {
  algorithms: string[];
  activeAlgo: string | null;
  onSelect: (algo: string) => void;
  isLightMode: boolean;
  toggleTheme: () => void;
  progress: Record<string, boolean>;
  username: string | null;
  onLoginClick: () => void;
  onLogout: () => void;
  onSearchCustom: (query: string) => void;
  isSearching: boolean;
}

export const Sidebar: React.FC<SidebarProps> = ({ 
  algorithms, activeAlgo, onSelect, isLightMode, toggleTheme,
  progress, username, onLoginClick, onLogout, onSearchCustom, isSearching
}) => {
  return (
    <aside className="sidebar glass-panel" style={{ justifyContent: 'space-between' }}>
      <div>
        <div className="sidebar-header">
          <h1>🧠 Explainer</h1>
          <button className="theme-toggle" onClick={toggleTheme} title="Toggle Theme">
            {isLightMode ? '🌙' : '☀️'}
          </button>
        </div>
        <div style={{ marginBottom: '16px', display: 'flex', gap: '8px' }}>
          <input 
            type="text" 
            placeholder="Search custom algorithm..." 
            className="chat-input"
            style={{ fontSize: '0.9rem', padding: '8px', flex: 1 }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                onSearchCustom(e.currentTarget.value);
                e.currentTarget.value = '';
              }
            }}
            disabled={isSearching}
          />
        </div>
        {isSearching && <div style={{ fontSize: '0.8rem', color: 'var(--accent)', marginBottom: '10px' }}>Loading custom logic...</div>}
        <ul className="algo-list">
          {algorithms.map((algo) => (
            <li
              key={algo}
              className={`algo-item ${activeAlgo === algo ? 'active' : ''}`}
              onClick={() => onSelect(algo)}
              style={{ display: 'flex', justifyContent: 'space-between' }}
            >
              <span>{algo}</span>
              {progress[algo] && <span title="Quiz Passed!">✅</span>}
            </li>
          ))}
        </ul>
      </div>

      <div style={{ marginTop: 'auto', paddingTop: '20px', borderTop: '1px solid var(--border)' }}>
        {username ? (
          <div>
            <p style={{ color: 'var(--text-main)', marginBottom: '12px', fontWeight: 600 }}>👤 {username}</p>
            <button className="send-btn" style={{ width: '100%', background: '#ef4444' }} onClick={onLogout}>Logout</button>
          </div>
        ) : (
          <button className="send-btn" style={{ width: '100%' }} onClick={onLoginClick}>Sign In to Save Progress</button>
        )}
      </div>
    </aside>
  );
};
