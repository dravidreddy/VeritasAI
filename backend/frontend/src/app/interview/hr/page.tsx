"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { Mic, Square, FastForward, Loader2 } from "lucide-react";

export default function HRInterview() {
  const router = useRouter();
  const [session, setSession] = useState<any>(null);
  const [question, setQuestion] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");

  const mediaRecorder = useRef<MediaRecorder | null>(null);
  const audioChunks = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const sessionData = localStorage.getItem("interview_session");
    if (!sessionData) {
      router.push("/");
      return;
    }
    const parsedSession = JSON.parse(sessionData);
    setSession(parsedSession);
    const tok = parsedSession.session_token || parsedSession.auth_token;
    fetchQuestion(tok);
    
    // Mount Real-Time WebSocket
    const tok2 = parsedSession.session_token || parsedSession.auth_token;
    const ws = new WebSocket(`ws://localhost:8000/api/v1/ws/interview/${tok2}`);
    ws.onmessage = (event) => {
      console.log("WebSocket message:", event.data);
    };
    socketRef.current = ws;
    
    return () => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [router]);

  const fetchQuestion = async (token: string) => {
    try {
      setLoading(true);
      const res = await fetch("http://localhost:8000/api/v1/hr/interview/question", {
        headers: { "Authorization": `Bearer ${token}` }
      });
      if (res.status === 400) {
        router.push("/interview/hr/complete");
        return;
      }
      if (!res.ok) throw new Error("Failed to load question");
      const data = await res.json();
      setQuestion(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const startRecording = async () => {
    try {
      setError("");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      mediaRecorder.current = new MediaRecorder(stream);
      audioChunks.current = [];

      mediaRecorder.current.ondataavailable = (e) => {
        if (e.data.size > 0) {
          audioChunks.current.push(e.data);
        }
      };
      mediaRecorder.current.onstop = handleStopRecording;

      // Start capturing in 1-second chunks for live streaming
      mediaRecorder.current.start(1000);
      setRecording(true);
    } catch (err) {
      setError("Microphone access denied. Please allow microphone permissions.");
    }
  };

  const stopRecording = () => {
    if (mediaRecorder.current && mediaRecorder.current.state === "recording") {
      mediaRecorder.current.stop();
      if (streamRef.current) {
        streamRef.current.getTracks().forEach(t => t.stop());
      }
      setRecording(false);
    }
  };

  const handleStopRecording = async () => {
    const audioBlob = new Blob(audioChunks.current, { type: "audio/webm" });
    await submitAnswer(audioBlob);
  };

  const submitAnswer = async (audioBlob: Blob) => {
    setProcessing(true);
    try {
      const token = session.session_token || session.auth_token;
      
      // 1. Get Presigned URL
      const urlRes = await fetch("http://localhost:8000/api/v1/hr/interview/upload-url?file_extension=webm", {
        headers: { "Authorization": `Bearer ${token}` }
      });
      if (!urlRes.ok) throw new Error("Failed to get upload URL");
      const urlData = await urlRes.json();
      
      // 2. Upload directly to S3
      const formData = new FormData();
      Object.entries(urlData.fields).forEach(([k, v]) => {
        formData.append(k, v as string);
      });
      formData.append("file", audioBlob);
      
      const uploadRes = await fetch(urlData.url, {
        method: "POST",
        body: formData,
      });
      if (!uploadRes.ok) throw new Error("Failed to upload audio to storage");

      // 3. Confirm upload with Backend
      const confirmRes = await fetch("http://localhost:8000/api/v1/hr/interview/audio-ready", {
        method: "POST",
        headers: { 
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ s3_key: urlData.key, duration_seconds: 0 })
      });

      if (!confirmRes.ok) throw new Error("Failed to submit answer");
      
      await fetchQuestion(token);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  const skipQuestion = async () => {
    setProcessing(true);
    try {
      await fetch("http://localhost:8000/api/v1/hr/interview/skip", {
        method: "POST",
        headers: { "Authorization": `Bearer ${session.session_token || session.auth_token}` }
      });
      await fetchQuestion(session.session_token || session.auth_token);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Loader2 className="w-12 h-12 text-primary animate-spin" />
      </div>
    );
  }

  return (
    <div className="min-h-screen p-6 md:p-8 max-w-4xl mx-auto flex flex-col pt-10 md:pt-16">
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl md:text-3xl font-bold text-white tracking-tight">HR Interview</h1>
          <p className="text-slate-400 text-sm mt-1">{localStorage.getItem("candidate_name") || "Candidate"}</p>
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

      {question && (
        <div className="w-full h-1.5 bg-surface rounded-full mb-8 overflow-hidden">
          <div className="h-full bg-gradient-to-r from-primary to-primary-hover rounded-full transition-all duration-500" style={{ width: `${(question.question_number / question.total_questions) * 100}%` }} />
        </div>
      )}

      {error && (
        <div className="mb-6 p-4 rounded-xl bg-danger/10 border border-danger/20 text-danger text-sm font-medium">
          {error}
        </div>
      )}

      {question && (
        <div className="glass-panel p-8 rounded-2xl relative overflow-hidden mb-8 shadow-xl">
          <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-primary to-primary-hover" />
          <div className="flex items-center gap-3 mb-5">
            <span className="px-3 py-1 bg-success/10 text-success border border-success/30 rounded-lg text-xs font-bold uppercase tracking-wider">
              {question.category || "Behavioral"}
            </span>
            <span className="text-xs text-slate-500">~{question.suggested_duration_seconds}s</span>
          </div>
          <h2 className="text-lg md:text-xl font-medium text-white leading-relaxed">
            {question.question_text}
          </h2>
        </div>
      )}

      <div className="flex flex-col items-center justify-center flex-grow space-y-8 min-h-[300px]">
        {processing ? (
          <div className="flex flex-col items-center">
            <Loader2 className="w-16 h-16 animate-spin mb-4 text-primary" />
            <p className="text-lg font-medium animate-pulse text-white">Evaluating response with AI...</p>
            <p className="text-slate-400 text-sm mt-2">Transcribing audio and generating feedback metrics</p>
          </div>
        ) : (
          <>
            <button 
              onClick={recording ? stopRecording : startRecording}
              className={`w-32 h-32 rounded-full flex items-center justify-center transition-all duration-300 shadow-xl ${
                recording 
                ? 'bg-danger hover:bg-red-600 shadow-[0_0_40px_rgba(239,68,68,0.5)] scale-105' 
                : 'bg-primary hover:bg-primary-hover shadow-[0_0_30px_rgba(99,102,241,0.3)]'
              }`}
            >
              {recording ? (
                <Square className="w-12 h-12 text-white" fill="white" />
              ) : (
                <Mic className="w-12 h-12 text-white" />
              )}
            </button>
            <p className="text-slate-400 font-medium tracking-wide">
              {recording ? "Recording in progress... Click to finish and submit." : "Click microphone to start answering"}
            </p>
          </>
        )}
      </div>

      <div className="flex justify-between items-center mt-auto pt-8 border-t border-border">
        <button 
          onClick={skipQuestion} 
          disabled={recording || processing}
          className="px-6 py-3 rounded-xl border border-border text-slate-300 hover:bg-surface transition-colors disabled:opacity-50 flex items-center gap-2"
        >
          Skip Question <FastForward className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
