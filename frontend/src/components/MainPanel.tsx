import React, { useState, useRef, useEffect } from 'react';
import { AlgorithmVisualizer } from './AlgorithmVisualizer';
import { QuizPanel } from './QuizPanel';

interface MainPanelProps {
  algorithm: string | null;
  baseExplanation: any | null;
  markCompleted: (algo: string) => void;
}

interface Message {
  role: 'user' | 'ai';
  content: string;
}

export const MainPanel: React.FC<MainPanelProps> = ({ algorithm, baseExplanation, markCompleted }) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [mode, setMode] = useState<'learn' | 'quiz'>('learn');
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMessages([]);
    setInput('');
    setMode('learn');
  }, [algorithm]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || !algorithm) return;

    const userMessage = input.trim();
    setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
    setInput('');
    setIsLoading(true);

    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/explain`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          algorithm,
          question: userMessage,
        }),
      });

      if (!response.ok) {
        throw new Error('Failed to fetch response');
      }

      const data = await response.json();
      setMessages(prev => [...prev, { role: 'ai', content: data.answer }]);
    } catch (error) {
      console.error(error);
      setMessages(prev => [...prev, { role: 'ai', content: '❌ Sorry, there was an error connecting to the server.' }]);
    } finally {
      setIsLoading(false);
    }
  };

  if (!algorithm) {
    return (
      <main className="main-panel glass-panel" style={{ justifyContent: 'center', alignItems: 'center' }}>
        <h2 style={{ color: 'var(--text-muted)' }}>👈 Select an algorithm from the sidebar to begin</h2>
      </main>
    );
  }

  return (
    <main className="main-panel glass-panel">
      <div className="panel-header">
        <h2>{algorithm}</h2>
        {typeof baseExplanation === 'string' ? (
          <p className="panel-description">{baseExplanation}</p>
        ) : baseExplanation ? (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginTop: '16px', textAlign: 'left' }}>
            <div style={{ background: 'rgba(255,255,255,0.05)', padding: '16px', borderRadius: '8px' }}>
              <h3 style={{ fontSize: '1.2rem', marginBottom: '8px', color: 'var(--accent)' }}>💡 Simple Explanation</h3>
              <p style={{ opacity: 0.9 }}>{baseExplanation.simple_explanation}</p>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.05)', padding: '16px', borderRadius: '8px' }}>
              <h3 style={{ fontSize: '1.2rem', marginBottom: '8px', color: 'var(--accent)' }}>🌍 Real-World Example</h3>
              <p style={{ opacity: 0.9 }}>{baseExplanation.real_world_example}</p>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.05)', padding: '16px', borderRadius: '8px' }}>
              <h3 style={{ fontSize: '1.2rem', marginBottom: '8px', color: 'var(--accent)' }}>🛠️ Step-by-Step</h3>
              <p style={{ whiteSpace: 'pre-wrap', opacity: 0.9 }}>{baseExplanation.step_by_step}</p>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.05)', padding: '16px', borderRadius: '8px' }}>
              <h3 style={{ fontSize: '1.2rem', marginBottom: '8px', color: 'var(--accent)' }}>⚖️ Pros & Cons</h3>
              <p style={{ opacity: 0.9 }}>{baseExplanation.pros_and_cons}</p>
            </div>
          </div>
        ) : null}
      </div>

      <div style={{ display: 'flex', gap: '12px', marginBottom: '24px' }}>
        <button 
          onClick={() => setMode('learn')} 
          className="send-btn" 
          style={{ opacity: mode === 'learn' ? 1 : 0.6, background: mode === 'learn' ? 'var(--accent)' : 'var(--bg-panel)', color: mode === 'learn' ? '#fff' : 'var(--text-main)', border: mode === 'learn' ? 'none' : '1px solid var(--border)' }}
        >
          📚 Learn Mode
        </button>
        <button 
          onClick={() => setMode('quiz')} 
          className="send-btn"
          style={{ opacity: mode === 'quiz' ? 1 : 0.6, background: mode === 'quiz' ? 'var(--accent)' : 'var(--bg-panel)', color: mode === 'quiz' ? '#fff' : 'var(--text-main)', border: mode === 'quiz' ? 'none' : '1px solid var(--border)' }}
        >
          🧠 Take Quiz
        </button>
      </div>

      {mode === 'quiz' ? (
        <QuizPanel algorithm={algorithm} markCompleted={() => markCompleted(algorithm)} />
      ) : (
        <>
          <AlgorithmVisualizer algorithm={algorithm} />

          <div className="chat-container">
            <div className="chat-history">
              {messages.length === 0 && (
                <div style={{ textAlign: 'center', color: 'var(--text-muted)', marginTop: '20px' }}>
                  Ask a question about {algorithm}!
                </div>
              )}
              {messages.map((msg, idx) => (
                <div key={idx} className={`message ${msg.role}`}>
                  {msg.content}
                </div>
              ))}
              {isLoading && (
                <div className="message ai">
                  <div className="loader"></div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <div className="chat-input-area">
              <input
                type="text"
                className="chat-input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyPress={(e) => e.key === 'Enter' && handleSend()}
                placeholder={`Ask something about ${algorithm}...`}
                disabled={isLoading}
              />
              <button 
                className="send-btn" 
                onClick={handleSend}
                disabled={isLoading || !input.trim()}
              >
                Send
              </button>
            </div>
          </div>
        </>
      )}
    </main>
  );
};
