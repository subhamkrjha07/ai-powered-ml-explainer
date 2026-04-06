import React, { useState, useEffect } from 'react';

interface Question {
  question: string;
  options: string[];
  answer: number;
}

interface QuizPanelProps {
  algorithm: string;
  markCompleted: () => void;
}

export const QuizPanel: React.FC<QuizPanelProps> = ({ algorithm, markCompleted }) => {
  const [difficulty, setDifficulty] = useState<string>('Medium');
  const [questions, setQuestions] = useState<Question[]>([]);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [score, setScore] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [hasFinished, setHasFinished] = useState(false);
  const [selectedOption, setSelectedOption] = useState<number | null>(null);

  useEffect(() => {
    if (hasFinished && score >= 3) {
      // Automatic completion badge if scored more than half correctly!
      markCompleted();
    }
  }, [hasFinished, score]);

  const fetchQuiz = async () => {
    setIsLoading(true);
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/quiz`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ algorithm, difficulty }),
      });
      if (!response.ok) throw new Error('API issue');
      const data = await response.json();
      setQuestions(data.questions || []);
      setCurrentIdx(0);
      setScore(0);
      setHasFinished(false);
      setSelectedOption(null);
    } catch (err) {
      console.error(err);
      alert('Error fetching quiz. Make sure OpenAI API key is configured!');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSelect = (idx: number) => {
    if (selectedOption !== null) return;
    setSelectedOption(idx);
    const isCorrect = idx === questions[currentIdx].answer;
    if (isCorrect) setScore(s => s + 1);
    
    setTimeout(() => {
      if (currentIdx + 1 < questions.length) {
        setCurrentIdx(c => c + 1);
        setSelectedOption(null);
      } else {
        setHasFinished(true);
      }
    }, 1500);
  };

  if (isLoading) {
    return (
      <div style={{ padding: '60px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
        <div className="loader" style={{ width: '40px', height: '40px', borderWidth: '4px' }}></div>
        <p style={{ marginTop: '24px', color: 'var(--text-muted)' }}>Generating uniquely tailored {difficulty} questions directly from GPT...</p>
      </div>
    );
  }

  if (hasFinished) {
    return (
      <div className="glass-panel" style={{ padding: '40px', textAlign: 'center' }}>
        <h2 style={{ fontSize: '2.5rem', marginBottom: '16px', color: 'var(--text-main)' }}>Quiz Complete! 🎉</h2>
        <p style={{ fontSize: '1.5rem', color: 'var(--text-muted)', marginBottom: '32px' }}>
          You scored <strong style={{ color: 'var(--accent)' }}>{score}</strong> out of {questions.length}
        </p>
        {score >= 3 ? (
          <p style={{ color: '#10b981', fontWeight: 600, marginBottom: '24px' }}>Expertise established! Algorithm correctly marked as successfully completed.</p>
        ) : (
          <p style={{ color: '#f59e0b', fontWeight: 600, marginBottom: '24px' }}>Keep practicing, you'll earn the badge next time!</p>
        )}
        <button className="send-btn" onClick={() => setQuestions([])}>Take Another Quiz</button>
      </div>
    );
  }

  if (questions.length === 0) {
    return (
      <div className="glass-panel" style={{ padding: '32px' }}>
        <h3 style={{ marginBottom: '24px', color: 'var(--text-main)' }}>Select Difficulty</h3>
        <div style={{ display: 'flex', gap: '16px', marginBottom: '32px' }}>
          {['Easy', 'Medium', 'Hard'].map(level => (
            <button
              key={level}
              onClick={() => setDifficulty(level)}
              className="send-btn"
              style={{
                background: difficulty === level ? 'var(--accent)' : 'var(--bg-panel)',
                color: difficulty === level ? '#fff' : 'var(--text-main)',
                border: difficulty === level ? 'none' : '1px solid var(--border)'
              }}
            >
              {level}
            </button>
          ))}
        </div>
        <button className="send-btn" style={{ padding: '16px 32px' }} onClick={fetchQuiz}>
          Generate Quiz 🚀
        </button>
      </div>
    );
  }

  const q = questions[currentIdx];
  return (
    <div className="glass-panel" style={{ padding: '32px' }}>
      <p style={{ color: 'var(--text-muted)', marginBottom: '16px' }}>Question {currentIdx + 1} of {questions.length}</p>
      <h3 style={{ fontSize: '1.3rem', marginBottom: '32px', color: 'var(--text-main)', lineHeight: '1.5' }}>{q.question}</h3>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        {q.options.map((opt, idx) => {
          let btnBg = 'var(--bg-panel)';
          let btnColor = 'var(--text-main)';
          let btnBorder = '1px solid var(--border)';
          
          if (selectedOption !== null) {
            if (idx === q.answer) {
              btnBg = '#10b981'; // Green for correct
              btnColor = '#fff';
              btnBorder = 'none';
            } else if (idx === selectedOption) {
              btnBg = '#ef4444'; // Red for wrong
              btnColor = '#fff';
              btnBorder = 'none';
            } else {
              btnBg = 'rgba(128,128,128,0.1)';
              btnColor = 'var(--text-muted)';
            }
          }

          return (
            <button
              key={idx}
              onClick={() => handleSelect(idx)}
              style={{
                textAlign: 'left',
                padding: '16px 24px',
                borderRadius: '12px',
                background: btnBg,
                color: btnColor,
                border: btnBorder,
                cursor: selectedOption === null ? 'pointer' : 'default',
                transition: 'all 0.2s',
                fontSize: '1.05rem',
                lineHeight: '1.4'
              }}
              onMouseEnter={(e) => {
                if (selectedOption === null) {
                  e.currentTarget.style.background = 'rgba(128,128,128,0.15)';
                  e.currentTarget.style.border = '1px solid var(--accent)';
                }
              }}
              onMouseLeave={(e) => {
                if (selectedOption === null) {
                  e.currentTarget.style.background = btnBg;
                  e.currentTarget.style.border = btnBorder;
                }
              }}
            >
              {opt}
            </button>
          );
        })}
      </div>
    </div>
  );
};
