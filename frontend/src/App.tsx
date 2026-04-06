import React, { useState, useEffect } from 'react';
import { Sidebar } from './components/Sidebar';
import { MainPanel } from './components/MainPanel';
import { AuthModal } from './components/AuthModal';
import { useAuth } from './context/AuthContext';

function App() {
  const [algorithmsData, setAlgorithmsData] = useState<Record<string, any>>({});
  const [activeAlgo, setActiveAlgo] = useState<string | null>(null);
  const [isLightMode, setIsLightMode] = useState(false);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [progress, setProgress] = useState<Record<string, boolean>>({});

  const { token, username, logout } = useAuth();

  useEffect(() => {
    document.body.classList.toggle('light-mode', isLightMode);
  }, [isLightMode]);

  useEffect(() => {
    fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/algorithms`)
      .then(res => res.json())
      .then(data => setAlgorithmsData(data))
      .catch(console.error);
  }, []);

  const fetchProgress = async () => {
    if (!token) {
      setProgress({});
      return;
    }
    try {
      const res = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/progress`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setProgress(data);
      }
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    fetchProgress();
  }, [token]);

  const markCompleted = async (algo: string) => {
    if (!token) return;
    try {
      await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/progress`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({ algorithm: algo, is_completed: true })
      });
      fetchProgress();
    } catch (error) {
      console.error(error);
    }
  };

  const algorithms = Object.keys(algorithmsData);
  const baseExplanation = activeAlgo ? algorithmsData[activeAlgo] : null;

  return (
    <div className="app-container">
      {showAuthModal && <AuthModal onClose={() => setShowAuthModal(false)} />}
      
      <Sidebar 
        algorithms={algorithms} 
        activeAlgo={activeAlgo} 
        onSelect={setActiveAlgo}
        isLightMode={isLightMode}
        toggleTheme={() => setIsLightMode(!isLightMode)}
        progress={progress}
        username={username}
        onLoginClick={() => setShowAuthModal(true)}
        onLogout={logout}
      />
      <MainPanel 
        algorithm={activeAlgo} 
        baseExplanation={baseExplanation} 
        markCompleted={markCompleted}
      />
    </div>
  );
}

export default App;
