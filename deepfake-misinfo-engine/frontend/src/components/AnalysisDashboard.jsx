"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
const PIPELINE_STEPS = ["Queued", "Processing", "Analysis Complete"];

export default function AnalysisDashboard() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [mediaUrl, setMediaUrl] = useState("");
  const [claimText, setClaimText] = useState("");

  const [activeJob, setActiveJob] = useState(null);
  const [status, setStatus] = useState("Idle");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState([]);

  const wsRef = useRef(null);
  const pollTimerRef = useRef(null);

  // Close active WebSocket and clear any fallback polling timers
  const cleanupListeners = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  // Load recent persisted records from PostgreSQL
  const fetchHistory = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/history?limit=8`);
      if (res.ok) {
        const rows = await res.json();
        setHistory(rows);
      }
    } catch {
      // Non-blocking history fetch
    }
  }, []);

  useEffect(() => {
    fetchHistory();
    return () => cleanupListeners();
  }, [fetchHistory, cleanupListeners]);

  // Apply incoming WebSocket or REST-polled job state updates
  const applyJobUpdate = useCallback(
    (data) => {
      setActiveJob(data);
      setStatus(data.status);

      if (typeof data.progress === "number") {
        setProgress(data.progress);
      } else if (data.status === "Analysis Complete") {
        setProgress(100);
      }

      if (data.error) {
        setError(data.error);
      }

      if (data.status === "Analysis Complete" || data.status === "Failed") {
        cleanupListeners();
        fetchHistory();
      }
    },
    [cleanupListeners, fetchHistory]
  );

  // Fallback to PostgreSQL REST polling if the WebSocket drops unexpectedly
  const startDbPollingFallback = useCallback(
    (jobId) => {
      if (pollTimerRef.current) return;
      pollTimerRef.current = setInterval(async () => {
        try {
          const res = await fetch(`${API_BASE_URL}/api/v1/jobs/${jobId}`);
          if (res.ok) {
            const record = await res.json();
            applyJobUpdate(record);
          }
        } catch {
          // Retry on next interval
        }
      }, 2500);
    },
    [applyJobUpdate]
  );

  // Open WebSocket connection to FastAPI /ws/jobs/{jobId}
  const connectWebSocket = useCallback(
    (jobId) => {
      cleanupListeners();
      const socket = new WebSocket(`${WS_BASE_URL}/ws/jobs/${jobId}`);
      wsRef.current = socket;

      socket.onmessage = (event) => {
        const payload = JSON.parse(event.data);
        applyJobUpdate(payload);
      };

      socket.onerror = () => {
        // Gracefully degrade to PostgreSQL polling
        startDbPollingFallback(jobId);
      };
    },
    [applyJobUpdate, cleanupListeners, startDbPollingFallback]
  );

  // Submit multipart FormData to FastAPI and subscribe to live updates
  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedFile && !mediaUrl.trim() && !claimText.trim()) {
      setError("Upload a video file, enter a media URL, or provide claim text.");
      return;
    }

    cleanupListeners();
    setError(null);
    setActiveJob(null);
    setStatus("Uploading");
    setProgress(5);

    const formData = new FormData();
    if (selectedFile) formData.append("file", selectedFile);
    if (mediaUrl.trim()) formData.append("media_url", mediaUrl.trim());
    if (claimText.trim()) formData.append("claim_text", claimText.trim());

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/analyze`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `Submission failed (${response.status})`);
      }

      const created = await response.json();
      setStatus(created.status);
      setActiveJob({
        job_id: created.job_id,
        status: created.status,
        file_hash: created.file_hash,
        stage: "Persisted in PostgreSQL; queued in Redis",
      });
      connectWebSocket(created.job_id);
    } catch (err) {
      setStatus("Failed");
      setError(err instanceof Error ? err.message : "Unexpected upload error");
    }
  };

  const isRunning =
    status === "Uploading" || status === "Queued" || status === "Processing";

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight">
          Deepfake Video &amp; Misinformation Detection Engine
        </h1>
        <p className="text-sm text-slate-400">
          PostgreSQL-backed forensic pipeline with Redis/Celery async workers &amp; live WebSockets.
        </p>
      </header>

      {/* Upload & Claim Submission Form */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5"
      >
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-300">
            Video Media Upload (.mp4, .mov, .avi, .mkv, .webm)
          </label>
          <input
            type="file"
            accept="video/*"
            disabled={isRunning}
            onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            className="block w-full cursor-pointer rounded-lg border border-slate-700 bg-slate-950 p-2 text-sm text-slate-300 file:mr-4 file:rounded-md file:border-0 file:bg-indigo-600 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-indigo-500"
          />
        </div>

        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-300">
            Remote Media URL (Optional)
          </label>
          <input
            type="url"
            value={mediaUrl}
            disabled={isRunning}
            onChange={(e) => setMediaUrl(e.target.value)}
            placeholder="https://example.com/clip.mp4"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-300">
            Claim / Transcript Text (Optional)
          </label>
          <textarea
            rows={3}
            value={claimText}
            disabled={isRunning}
            onChange={(e) => setClaimText(e.target.value)}
            placeholder="Paste accompanying headline, claim, or transcript..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <button
          type="submit"
          disabled={isRunning}
          className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isRunning ? `Analyzing (${status})...` : "Run Forensic Analysis"}
        </button>
      </form>

      {/* Active Job Progress */}
      {status !== "Idle" && activeJob && (
        <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-start justify-between">
            <div className="space-y-0.5">
              <p className="text-xs uppercase tracking-wider text-slate-400">Active Job</p>
              <h2 className="text-lg font-semibold text-white">{status}</h2>
              <p className="font-mono text-xs text-slate-500">ID: {activeJob.job_id}</p>
              {activeJob.file_hash && (
                <p className="font-mono text-xs text-slate-500">
                  SHA-256: {activeJob.file_hash.slice(0, 16)}...
                </p>
              )}
            </div>
            <span className="font-mono text-sm font-semibold text-indigo-400">{progress}%</span>
          </div>

          <div className="grid grid-cols-3 gap-2">
            {PIPELINE_STEPS.map((step) => {
              const activeIdx = PIPELINE_STEPS.indexOf(status);
              const stepIdx = PIPELINE_STEPS.indexOf(step);
              const done = status === "Analysis Complete" || activeIdx > stepIdx;
              const current = status === step;

              return (
                <div
                  key={step}
                  className={`rounded-md border px-3 py-2 text-center text-xs font-medium ${
                    done
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                      : current
                        ? "border-indigo-500/60 bg-indigo-500/15 text-indigo-300"
                        : "border-slate-800 bg-slate-950 text-slate-500"
                  }`}
                >
                  {step}
                </div>
              );
            })}
          </div>

          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className={`h-full transition-all duration-300 ${
                status === "Failed" ? "bg-rose-500" : "bg-indigo-500"
              }`}
              style={{ width: `${progress}%` }}
            />
          </div>

          {activeJob.stage && <p className="text-sm text-slate-300">{activeJob.stage}</p>}
          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
              {error}
            </div>
          )}

          {/* Final Confidence Score & Per-Model Breakdown */}
          {activeJob.results && (
            <div className="grid gap-4 pt-2 md:grid-cols-2">
              <div className="md:col-span-2 flex items-center justify-between rounded-lg border border-slate-700 bg-slate-950 p-4">
                <div>
                  <p className="text-xs uppercase text-slate-400">Final Verdict</p>
                  <p className="text-xl font-bold text-white">
                    {activeJob.results.overall_verdict}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-xs uppercase text-slate-400">Confidence Score</p>
                  <p className="font-mono text-2xl font-bold text-amber-400">
                    {(
                      (activeJob.confidence_score ?? activeJob.results.confidence_score) *
                      100
                    ).toFixed(1)}
                    %
                  </p>
                </div>
              </div>

              {activeJob.results.video_analysis && (
                <div className="rounded-lg border border-slate-800 bg-slate-950 p-4 space-y-1">
                  <h3 className="text-sm font-semibold text-indigo-300">
                    Spatial Video (XceptionNet)
                  </h3>
                  <p className="text-xs text-slate-400">
                    {activeJob.results.video_analysis.model}
                  </p>
                  <p className="text-sm">
                    Verdict: {activeJob.results.video_analysis.verdict}
                  </p>
                  <p className="text-sm font-mono">
                    Fake Prob:{" "}
                    {(activeJob.results.video_analysis.fake_probability * 100).toFixed(1)}%
                  </p>
                </div>
              )}

              {activeJob.results.text_analysis && (
                <div className="rounded-lg border border-slate-800 bg-slate-950 p-4 space-y-1">
                  <h3 className="text-sm font-semibold text-indigo-300">
                    Claim Truth (RoBERTa / LIAR)
                  </h3>
                  <p className="text-xs text-slate-400">
                    {activeJob.results.text_analysis.model}
                  </p>
                  <p className="text-sm uppercase">
                    Label: {activeJob.results.text_analysis.predicted_label}
                  </p>
                  <p className="text-sm font-mono">
                    Risk:{" "}
                    {(activeJob.results.text_analysis.misinformation_risk * 100).toFixed(1)}%
                  </p>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* Persistent PostgreSQL History */}
      {history.length > 0 && (
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Recent Records (PostgreSQL)
          </h3>
          <div className="divide-y divide-slate-800 text-sm">
            {history.map((item) => (
              <div key={item.job_id} className="flex items-center justify-between py-2.5">
                <div className="truncate pr-4">
                  <p className="font-medium text-slate-200 truncate">
                    {item.filename || item.media_url || "Text-only claim"}
                  </p>
                  <p className="font-mono text-xs text-slate-500">{item.job_id}</p>
                </div>
                <div className="text-right shrink-0">
                  <span className="text-xs text-slate-300">{item.status}</span>
                  {typeof item.confidence_score === "number" && (
                    <p className="font-mono text-xs font-semibold text-amber-400">
                      {(item.confidence_score * 100).toFixed(1)}%
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
