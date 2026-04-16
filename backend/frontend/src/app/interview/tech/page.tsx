"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { Mic, Square, FastForward, Loader2, Code, CheckCircle, ChevronRight } from "lucide-react";

const API = "http://localhost:8000/api/v1/tech/interview";

export default function TechInterview() {
  const router = useRouter();
  const [session, setSession] = useState<any>(null);
  const [question, setQuestion] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");
  const [selectedMcq, setSelectedMcq] = useState<number | null>(null);
  const [codeText, setCodeText] = useState("");

  const mediaRecorder = useRef<MediaRecorder | null>(null);
  const audioChunks = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const startTime = useRef<number>(0);

  useEffect(() => {
    const sessionData = localStorage.getItem("interview_session");
    if (!sessionData) {
      router.push("/");
      return;
    }
    const parsed = JSON.parse(sessionData);
    setSession(parsed);
    fetchQuestion(parsed.session_token || parsed.auth_token);
  }, [router]);

  const getToken = () => session?.session_token || session?.auth_token || "";

  const fetchQuestion = async (token: string) => {
    try {
      setLoading(true);
      setSelectedMcq(null);
      setCodeText("");
      setError("");
      const res = await fetch(`${API}/question`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 400) {
        // No more questions — complete
        await completeInterview(token);
        return;
      }
      if (!res.ok) throw new Error("Failed to load question");
      const data = await res.json();
      setQuestion(data);
      startTime.current = Date.now();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const completeInterview = async (token: string) => {
    try {
      await fetch(`${API}/complete`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
    } catch { /* ignore */ }
    router.push("/interview/tech/complete");
  };

  // ─── Audio Recording (for scenario questions) ───
  const startRecording = async () => {
    try {
      setError("");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      mediaRecorder.current = new MediaRecorder(stream);
      audioChunks.current = [];

      mediaRecorder.current.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.current.push(e.data);
      };
      mediaRecorder.current.onstop = handleStopRecording;
      mediaRecorder.current.start(1000);
      setRecording(true);
    } catch {
      setError("Microphone access denied. Please allow microphone permissions.");
    }
  };

  const stopRecording = () => {
    if (mediaRecorder.current?.state === "recording") {
      mediaRecorder.current.stop();
      streamRef.current?.getTracks().forEach((t) => t.stop());
      setRecording(false);
    }
  };

  const handleStopRecording = async () => {
    const blob = new Blob(audioChunks.current, { type: "audio/webm" });
    setProcessing(true);
    try {
      const token = getToken();
      
      // 1. Get Presigned URL
      const urlRes = await fetch(`${API}/upload-url?file_extension=webm`, {
        headers: { "Authorization": `Bearer ${token}` }
      });
      if (!urlRes.ok) throw new Error("Failed to get upload URL");
      const urlData = await urlRes.json();
      
      // 2. Upload directly to S3
      const formData = new FormData();
      Object.entries(urlData.fields).forEach(([k, v]) => {
        formData.append(k, v as string);
      });
      formData.append("file", blob);
      
      const uploadRes = await fetch(urlData.url, {
        method: "POST",
        body: formData,
      });
      if (!uploadRes.ok) throw new Error("Failed to upload audio to storage");
      
      // 3. Confirm upload with Backend
      const elapsed = Math.round((Date.now() - startTime.current) / 1000);
      const confirmRes = await fetch(`${API}/audio-ready`, {
        method: "POST",
        headers: { 
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ s3_key: urlData.key, duration_seconds: elapsed })
      });
      
      if (!confirmRes.ok) throw new Error("Failed to submit answer");
      const data = await confirmRes.json();
      
      if (!data.has_next_question) {
        await completeInterview(token);
      } else {
        await fetchQuestion(token);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  // ─── MCQ Submit ───
  const submitMcq = async () => {
    if (selectedMcq === null) return;
    setProcessing(true);
    try {
      const elapsed = Math.round((Date.now() - startTime.current) / 1000);
      const res = await fetch(`${API}/answer/mcq`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}`, "Content-Type": "application/json" },
        body: JSON.stringify({ selected_option_index: selectedMcq, duration_seconds: elapsed }),
      });
      if (!res.ok) throw new Error("Failed to submit MCQ answer");
      const data = await res.json();
      if (!data.has_next_question) {
        await completeInterview(getToken());
      } else {
        await fetchQuestion(getToken());
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  // ─── Code Submit ───
  const submitCode = async () => {
    if (!codeText.trim()) return;
    setProcessing(true);
    try {
      const elapsed = Math.round((Date.now() - startTime.current) / 1000);
      const res = await fetch(`${API}/answer/code`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}`, "Content-Type": "application/json" },
        body: JSON.stringify({ code_text: codeText, duration_seconds: elapsed }),
      });
      if (!res.ok) throw new Error("Failed to submit code answer");
      const data = await res.json();
      if (!data.has_next_question) {
        await completeInterview(getToken());
      } else {
        await fetchQuestion(getToken());
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  // ─── Skip ───
  const skipQuestion = async () => {
    setProcessing(true);
    try {
      const res = await fetch(`${API}/skip`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (!res.ok) throw new Error("Failed to skip question");
      const data = await res.json();
      if (!data.has_next_question) {
        await completeInterview(getToken());
      } else {
        await fetchQuestion(getToken());
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  const isScenario = question?.category === "scenario";
  const isMcq = question?.category === "technical_mcq";
  const isCode = question?.category === "coding";

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Loader2 className="w-12 h-12 text-primary animate-spin" />
      </div>
    );
  }

  return (
    <div className="min-h-screen p-6 md:p-8 max-w-4xl mx-auto flex flex-col pt-10 md:pt-16">
      {/* Header */}
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl md:text-3xl font-bold text-white tracking-tight">Technical Interview</h1>
          <p className="text-slate-400 text-sm mt-1">
            {localStorage.getItem("candidate_name") || "Candidate"}
          </p>
        </div>
        {question && (
          <div className="glass-panel px-5 py-2.5 rounded-full flex items-center gap-2 text-sm">
            <span className="text-slate-400">Question</span>
            <span className="text-white font-bold">{question.question_number}</span>
            <span className="text-slate-500">/</span>
            <span className="text-slate-400">{question.total_questions}</span>
          </div>
        )}
      </div>

      {/* Progress bar */}
      {question && (
        <div className="w-full h-1.5 bg-surface rounded-full mb-8 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-primary to-primary-hover rounded-full transition-all duration-500"
            style={{ width: `${((question.question_number) / question.total_questions) * 100}%` }}
          />
        </div>
      )}

      {error && (
        <div className="mb-6 p-4 rounded-xl bg-danger/10 border border-danger/20 text-danger text-sm font-medium">
          {error}
        </div>
      )}

      {question && (
        <>
          {/* Question Card */}
          <div className="glass-panel p-8 rounded-2xl relative overflow-hidden mb-8 shadow-xl">
            <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-warning to-primary" />
            <div className="flex items-center gap-3 mb-5">
              <span className={`px-3 py-1 rounded-lg text-xs font-bold uppercase tracking-wider border ${
                isMcq ? "bg-blue-500/10 text-blue-400 border-blue-500/30" :
                isCode ? "bg-success/10 text-success border-success/30" :
                "bg-warning/10 text-warning border-warning/30"
              }`}>
                {isMcq ? "Multiple Choice" : isCode ? "Coding" : "Scenario"}
              </span>
              <span className="text-xs text-slate-500">
                ~{question.suggested_duration_seconds}s suggested
              </span>
            </div>
            <h2 className="text-lg md:text-xl font-medium text-white leading-relaxed">
              {question.question_text}
            </h2>
          </div>

          {/* Answer Area */}
          <div className="flex-1 mb-8">
            {processing ? (
              <div className="flex flex-col items-center justify-center py-16">
                <Loader2 className="w-14 h-14 animate-spin mb-4 text-primary" />
                <p className="text-lg font-medium text-white animate-pulse">Processing answer...</p>
                <p className="text-slate-400 text-sm mt-2">Evaluating your response with AI</p>
              </div>
            ) : isMcq ? (
              /* MCQ Options */
              <div className="space-y-3">
                {question.options?.map((opt: any, i: number) => (
                  <button
                    key={i}
                    onClick={() => setSelectedMcq(i)}
                    className={`w-full p-4 rounded-xl border text-left transition-all flex items-center gap-4 group ${
                      selectedMcq === i
                        ? "bg-primary/10 border-primary text-white shadow-[0_0_15px_rgba(99,102,241,0.15)]"
                        : "bg-surface/50 border-border text-slate-300 hover:border-primary/50 hover:bg-surface"
                    }`}
                  >
                    <span className={`w-8 h-8 rounded-lg flex items-center justify-center text-xs font-bold shrink-0 border ${
                      selectedMcq === i
                        ? "bg-primary text-white border-primary"
                        : "bg-surface border-border text-slate-400 group-hover:border-primary/50"
                    }`}>
                      {String.fromCharCode(65 + i)}
                    </span>
                    <span className="text-sm">{opt.text || opt}</span>
                    {selectedMcq === i && <CheckCircle className="w-5 h-5 text-primary ml-auto shrink-0" />}
                  </button>
                ))}
                <button
                  onClick={submitMcq}
                  disabled={selectedMcq === null}
                  className="w-full mt-4 py-3.5 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all shadow-[0_0_20px_rgba(99,102,241,0.2)] disabled:opacity-40 disabled:shadow-none flex items-center justify-center gap-2"
                >
                  Submit Answer <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            ) : isCode ? (
              /* Code Editor */
              <div className="space-y-4">
                <div className="bg-surface border border-border rounded-xl overflow-hidden">
                  <div className="flex items-center gap-2 px-4 py-2.5 border-b border-border">
                    <Code className="w-4 h-4 text-success" />
                    <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Code Editor</span>
                  </div>
                  <textarea
                    value={codeText}
                    onChange={(e) => setCodeText(e.target.value)}
                    placeholder="Write your code here..."
                    className="w-full bg-transparent p-4 text-sm font-mono text-white placeholder-slate-600 focus:outline-none min-h-[300px] resize-y"
                    spellCheck={false}
                  />
                </div>
                <button
                  onClick={submitCode}
                  disabled={!codeText.trim()}
                  className="w-full py-3.5 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all shadow-[0_0_20px_rgba(99,102,241,0.2)] disabled:opacity-40 disabled:shadow-none flex items-center justify-center gap-2"
                >
                  Submit Code <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            ) : (
              /* Scenario — Voice Recording */
              <div className="flex flex-col items-center justify-center py-8 space-y-6">
                <button
                  onClick={recording ? stopRecording : startRecording}
                  className={`w-28 h-28 rounded-full flex items-center justify-center transition-all duration-300 shadow-xl ${
                    recording
                      ? "bg-danger hover:bg-red-600 shadow-[0_0_40px_rgba(239,68,68,0.5)] scale-105"
                      : "bg-primary hover:bg-primary-hover shadow-[0_0_30px_rgba(99,102,241,0.3)]"
                  }`}
                >
                  {recording ? (
                    <Square className="w-10 h-10 text-white" fill="white" />
                  ) : (
                    <Mic className="w-10 h-10 text-white" />
                  )}
                </button>
                <p className="text-slate-400 font-medium text-sm">
                  {recording ? "Recording... Click to stop and submit." : "Click microphone to record your answer"}
                </p>
              </div>
            )}
          </div>

          {/* Footer */}
          <div className="flex justify-between items-center pt-6 border-t border-border">
            <button
              onClick={skipQuestion}
              disabled={recording || processing}
              className={`px-5 py-2.5 rounded-xl border border-border text-slate-300 hover:bg-surface transition-colors disabled:opacity-50 flex items-center gap-2 text-sm ${
                question.is_skippable ? "" : "invisible"
              }`}
            >
              Skip <FastForward className="w-4 h-4" />
            </button>
            <button
              onClick={() => completeInterview(getToken())}
              disabled={processing}
              className="px-5 py-2.5 rounded-xl bg-success/10 border border-success/20 text-success hover:bg-success/20 transition-colors text-sm font-medium"
            >
              Finish Interview
            </button>
          </div>
        </>
      )}
    </div>
  );
}
