"use client";

import { useState, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Target, ArrowRight, AlertCircle, CheckCircle } from "lucide-react";

const API_BASE = "http://localhost:8000/api/v1";

export default function CandidateLanding() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [token, setToken] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [step, setStep] = useState<"token" | "credentials">("token");
  const [moduleType, setModuleType] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [validating, setValidating] = useState(false);

  // Auto-fill token from URL query param
  useEffect(() => {
    const urlToken = searchParams.get("token");
    if (urlToken) {
      setToken(urlToken);
      validateToken(urlToken);
    }
  }, [searchParams]);

  const validateToken = async (t: string) => {
    setValidating(true);
    setError("");
    try {
      // Try to decode module_type from JWT payload (base64)
      const parts = t.split(".");
      if (parts.length === 3) {
        try {
          const payload = JSON.parse(atob(parts[1]));
          if (payload.module_type) {
            setModuleType(payload.module_type);
            setStep("credentials");
            setValidating(false);
            return;
          }
        } catch { /* Not a JWT — fall through to validate endpoint */ }
      }

      // Fallback: validate via HR auth endpoint (session-based token)
      const res = await fetch(`${API_BASE}/hr/auth/validate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: t }),
      });
      const data = await res.json();
      if (data.valid) {
        setModuleType(data.module_type || "hr");
        setStep("credentials");
      } else {
        // Try tech validate
        const res2 = await fetch(`${API_BASE}/tech/auth/validate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token: t }),
        });
        const data2 = await res2.json();
        if (data2.valid) {
          setModuleType(data2.module_type || "technical");
          setStep("credentials");
        } else {
          setError(data.reason === "expired" || data2.reason === "expired"
            ? "This interview link has expired."
            : data.reason === "completed" || data2.reason === "completed"
              ? "This interview has already been completed."
              : "Invalid interview token. Please check and try again.");
        }
      }
    } catch {
      setError("Could not validate token. Please check your connection.");
    } finally {
      setValidating(false);
    }
  };

  const handleTokenSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    await validateToken(token.trim());
  };

  const handleStartInterview = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      const isJwt = token.split(".").length === 3;
      const authPrefix = moduleType === "technical" ? "tech" : "hr";

      if (isJwt) {
        // New JWT magic link flow: call start-from-role with JWT token
        const res = await fetch(`${API_BASE}/${authPrefix}/interview/start-from-role`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            token,
            name,
            email,
          }),
        });
        if (!res.ok) {
          const data = await res.json();
          throw new Error(data.detail || "Failed to start interview");
        }
        const data = await res.json();
        localStorage.setItem("interview_session", JSON.stringify(data));
        localStorage.setItem("candidate_name", name);
        router.push(`/interview/${moduleType === "technical" ? "tech" : "hr"}`);
      } else {
        // Legacy session token flow: call auth/start/{token}
        const res = await fetch(`${API_BASE}/${authPrefix}/auth/start/${token}`, {
          method: "POST",
        });
        if (!res.ok) {
          const data = await res.json();
          throw new Error(data.detail || "Failed to start interview");
        }
        const data = await res.json();
        localStorage.setItem("interview_session", JSON.stringify({
          success: true,
          session_token: data.access_token,
        }));
        localStorage.setItem("candidate_name", data.candidate_name || name);
        router.push(`/interview/${data.module_type === "technical" ? "tech" : "hr"}`);
      }
    } catch (err: any) {
      setError(err.message || "Failed to start interview");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 relative">
      {/* Background Decor */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-primary rounded-full mix-blend-screen filter blur-[100px] opacity-20 animate-pulse" />
        <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-surface-hover rounded-full mix-blend-screen filter blur-[100px] opacity-30" />
      </div>

      <div className="glass-panel w-full max-w-md p-8 rounded-2xl relative z-10">
        <div className="flex flex-col items-center mb-8">
          <div className="w-16 h-16 bg-surface rounded-2xl flex items-center justify-center mb-4 border border-border shadow-md">
            <Target className="w-8 h-8 text-primary" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white mb-1">
            Welcome to PineStack
          </h1>
          <p className="text-slate-400 text-sm font-medium">AI-Powered Interview Platform</p>
        </div>

        {step === "token" && (
          <form onSubmit={handleTokenSubmit} className="space-y-5">
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider ml-1">
                Interview Token
              </label>
              <input
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all font-mono text-white placeholder-slate-600"
                placeholder="Paste your interview magic link token"
              />
            </div>

            {error && (
              <div className="p-3 bg-danger/10 border border-danger/20 rounded-xl text-danger text-sm font-medium flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                {error}
              </div>
            )}

            <button
              disabled={validating}
              type="submit"
              className="w-full py-3.5 px-4 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all shadow-[0_0_20px_rgba(99,102,241,0.3)] hover:shadow-[0_0_25px_rgba(99,102,241,0.5)] disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {validating ? (
                <span className="flex items-center gap-2">
                  <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  Validating...
                </span>
              ) : (
                <>
                  Validate Token <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </form>
        )}

        {step === "credentials" && (
          <>
            {/* Module badge */}
            <div className="flex justify-center mb-6">
              <span className={`px-4 py-1.5 rounded-lg text-xs font-bold uppercase border ${
                moduleType === "technical"
                  ? "bg-warning/10 text-warning border-warning/30"
                  : "bg-success/10 text-success border-success/30"
              }`}>
                <CheckCircle className="w-3 h-3 inline mr-1" />
                {moduleType === "technical" ? "Technical" : "HR"} Interview
              </span>
            </div>

            <form onSubmit={handleStartInterview} className="space-y-5">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider ml-1">Full Name</label>
                <input
                  type="text" required
                  value={name} onChange={(e) => setName(e.target.value)}
                  className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all text-white"
                  placeholder="John Doe"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider ml-1">Email Address</label>
                <input
                  type="email" required
                  value={email} onChange={(e) => setEmail(e.target.value)}
                  className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all text-white"
                  placeholder="john@example.com"
                />
              </div>

              {error && (
                <div className="p-3 bg-danger/10 border border-danger/20 rounded-xl text-danger text-sm font-medium flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  {error}
                </div>
              )}

              <button
                disabled={loading}
                type="submit"
                className="w-full py-3.5 px-4 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all shadow-[0_0_20px_rgba(99,102,241,0.3)] hover:shadow-[0_0_25px_rgba(99,102,241,0.5)] disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {loading ? (
                  <span className="flex items-center gap-2">
                    <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    Starting Session...
                  </span>
                ) : (
                  <>Begin Interview</>
                )}
              </button>

              <button
                type="button"
                onClick={() => { setStep("token"); setError(""); setModuleType(null); }}
                className="w-full text-center text-xs text-slate-500 hover:text-slate-300 transition-colors"
              >
                ← Use a different token
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
