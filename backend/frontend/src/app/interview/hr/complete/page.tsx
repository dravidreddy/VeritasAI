"use client";

import { CheckCircle2 } from "lucide-react";
import { useRouter } from "next/navigation";

export default function CompletePage() {
  const router = useRouter();
  
  return (
    <div className="min-h-screen flex items-center justify-center p-4 relative">
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-96 h-96 bg-success rounded-full mix-blend-screen filter blur-[120px] opacity-20 animate-pulse" />
      </div>

      <div className="glass-panel max-w-lg w-full p-12 rounded-3xl text-center relative z-10 shadow-2xl">
        <div className="absolute top-0 left-0 w-full h-1.5 bg-gradient-to-r from-success to-emerald-400" />
        <div className="w-24 h-24 bg-success/10 rounded-full flex items-center justify-center mx-auto mb-8 shadow-[0_0_50px_rgba(16,185,129,0.2)]">
          <CheckCircle2 className="w-12 h-12 text-success" />
        </div>
        <h1 className="text-3xl font-bold text-white mb-4">Interview Complete!</h1>
        <p className="text-slate-400 mb-8 leading-relaxed">
          Thank you for completing the assessment. Your audio responses have been successfully
          processed and evaluated by the AI engine. Our team will review your results and be in touch shortly.
        </p>
        <button 
          onClick={() => { localStorage.clear(); router.push("/"); }}
          className="px-8 py-3.5 bg-surface hover:bg-surface-hover border border-border text-white rounded-xl transition-all font-medium hover:shadow-lg shadow-black/50"
        >
          Return to Portal
        </button>
      </div>
    </div>
  );
}
