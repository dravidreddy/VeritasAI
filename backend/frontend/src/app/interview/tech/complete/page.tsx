"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Star, Clock, FileText } from "lucide-react";

export default function TechInterviewComplete() {
  const [name, setName] = useState("");

  useEffect(() => {
    setName(localStorage.getItem("candidate_name") || "Candidate");
    // Clear session data
    localStorage.removeItem("interview_session");
  }, []);

  return (
    <div className="min-h-screen flex items-center justify-center p-4 relative">
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute top-1/3 left-1/3 w-[500px] h-[500px] bg-success rounded-full mix-blend-screen filter blur-[120px] opacity-10 animate-pulse" />
      </div>

      <div className="glass-panel w-full max-w-lg p-10 rounded-3xl relative z-10 text-center">
        <div className="w-20 h-20 bg-success/10 rounded-3xl flex items-center justify-center mx-auto mb-6 border border-success/30 shadow-[0_0_40px_rgba(16,185,129,0.15)]">
          <CheckCircle className="w-10 h-10 text-success" />
        </div>

        <h1 className="text-3xl font-bold text-white mb-2">Interview Complete!</h1>
        <p className="text-slate-400 mb-8">
          Great job, {name}! Your technical interview has been submitted successfully.
        </p>

        <div className="grid grid-cols-3 gap-3 mb-8">
          {[
            { icon: Star, label: "AI Grading", value: "In progress" },
            { icon: Clock, label: "Results", value: "24-48 hrs" },
            { icon: FileText, label: "Status", value: "Submitted" },
          ].map((item) => (
            <div key={item.label} className="p-4 bg-surface/50 rounded-xl border border-border">
              <item.icon className="w-5 h-5 text-primary mx-auto mb-2" />
              <p className="text-xs text-slate-500 mb-1">{item.label}</p>
              <p className="text-sm font-semibold text-white">{item.value}</p>
            </div>
          ))}
        </div>

        <p className="text-xs text-slate-500">
          Your responses are being evaluated by our AI grading system. You will receive feedback via email.
        </p>
      </div>
    </div>
  );
}
