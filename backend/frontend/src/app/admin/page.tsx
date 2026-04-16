"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  Users, Link as LinkIcon, Activity, Database, Plus, RefreshCw, Layers, LogOut,
  BarChart3, FileText, ClipboardList, Trash2, Edit3, X, ChevronRight, ChevronLeft,
  Copy, CheckCircle, Search, Filter
} from "lucide-react";

const API = "http://localhost:8000/api/v1/admin";

function getToken() { return localStorage.getItem("admin_token") || ""; }
function authHeaders() { return { Authorization: `Bearer ${getToken()}`, "Content-Type": "application/json" }; }

const TABS = [
  { id: "overview", label: "Overview", icon: Layers },
  { id: "interviews", label: "Interviews", icon: ClipboardList },
  { id: "candidates", label: "Candidates", icon: Users },
  { id: "questions", label: "Questions", icon: FileText },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
];

export default function AdminDashboard() {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState("overview");
  const [interviews, setInterviews] = useState<any[]>([]);
  const [candidates, setCandidates] = useState<any[]>([]);
  const [analytics, setAnalytics] = useState<any[]>([]);
  const [questions, setQuestions] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Question Bank state
  const [meta, setMeta] = useState<any>({ roles: [], experience_levels: [], categories: [], module_types: [] });
  const [qFilter, setQFilter] = useState({ role: "", experience_level: "", module_type: "" });
  const [showAddForm, setShowAddForm] = useState(false);
  const [newQ, setNewQ] = useState({ question_text: "", module_type: "hr", category: "introduction", role: "", experience_level: "", is_skippable: true, ideal_answer: "", suggested_duration_seconds: 120, options: [] as any[] });
  const [editingQ, setEditingQ] = useState<any>(null);

  // Interview wizard state
  const [wizardStep, setWizardStep] = useState(0);
  const [wizardRole, setWizardRole] = useState("");
  const [wizardExp, setWizardExp] = useState("");
  const [wizardHrQuestions, setWizardHrQuestions] = useState<any[]>([]);
  const [wizardTechQuestions, setWizardTechQuestions] = useState<any[]>([]);
  const [selectedHrIds, setSelectedHrIds] = useState<Set<string>>(new Set());
  const [selectedTechIds, setSelectedTechIds] = useState<Set<string>>(new Set());
  const [generatedLinks, setGeneratedLinks] = useState<any>(null);
  const [roleLinks, setRoleLinks] = useState<any[]>([]);
  const [copied, setCopied] = useState("");

  useEffect(() => { fetchInterviews(); fetchMeta(); fetchRoleLinks(); }, []);

  const apiFetch = async (url: string, opts: RequestInit = {}) => {
    const res = await fetch(url, { ...opts, headers: { ...authHeaders(), ...(opts.headers || {}) } });
    if (res.status === 401) { localStorage.removeItem("admin_token"); router.replace("/admin/login"); throw new Error("Session expired"); }
    return res;
  };

  const fetchInterviews = async () => { setLoading(true); try { const res = await apiFetch(`${API}/interviews`); const data = await res.json(); setInterviews(Array.isArray(data) ? data : data.items || []); } catch {} finally { setLoading(false); } };
  const fetchCandidates = async () => { setLoading(true); try { const res = await apiFetch(`${API}/candidates`); const data = await res.json(); setCandidates(Array.isArray(data) ? data : []); } catch {} finally { setLoading(false); } };
  const fetchAnalytics = async () => { setLoading(true); try { const res = await apiFetch(`${API}/analytics`); const data = await res.json(); setAnalytics(Array.isArray(data) ? data : []); } catch {} finally { setLoading(false); } };
  const fetchMeta = async () => { try { const res = await apiFetch(`${API}/questions/meta`); setMeta(await res.json()); } catch {} };
  
  const fetchRoleLinks = async () => {
    try {
      const res = await apiFetch(`${API}/role-links`);
      const data = await res.json();
      setRoleLinks(Array.isArray(data) ? data : []);
    } catch {}
  };

  const fetchQuestions = async (filters?: any) => {
    setLoading(true);
    try {
      const f = filters || qFilter;
      const params = new URLSearchParams();
      if (f.role) params.set("role", f.role);
      if (f.experience_level) params.set("experience_level", f.experience_level);
      if (f.module_type) params.set("module_type", f.module_type);
      const res = await apiFetch(`${API}/questions?${params}`);
      setQuestions(await res.json());
    } catch {} finally { setLoading(false); }
  };

  const switchTab = (tab: string) => {
    setActiveTab(tab);
    if (tab === "interviews") { fetchInterviews(); fetchRoleLinks(); }
    else if (tab === "candidates") fetchCandidates();
    else if (tab === "analytics") fetchAnalytics();
    else if (tab === "questions") { fetchQuestions(); fetchMeta(); }
    else if (tab === "overview") fetchInterviews();
  };

  const addQuestion = async () => {
    try {
      await apiFetch(`${API}/questions`, { method: "POST", body: JSON.stringify({ questions: [newQ] }) });
      setShowAddForm(false);
      setNewQ({ question_text: "", module_type: "hr", category: "introduction", role: "", experience_level: "", is_skippable: true, ideal_answer: "", suggested_duration_seconds: 120, options: [] });
      fetchQuestions();
    } catch {}
  };

  const saveEditQuestion = async () => {
    if (!editingQ) return;
    try {
      await apiFetch(`${API}/questions/${editingQ.id}`, { method: "PUT", body: JSON.stringify({ question_text: editingQ.question_text, category: editingQ.category, role: editingQ.role, experience_level: editingQ.experience_level, module_type: editingQ.module_type, ideal_answer: editingQ.ideal_answer, suggested_duration_seconds: editingQ.suggested_duration_seconds }) });
      setEditingQ(null);
      fetchQuestions();
    } catch {}
  };

  const deleteQuestion = async (id: string) => {
    try { await apiFetch(`${API}/questions/${id}`, { method: "DELETE" }); fetchQuestions(); } catch {}
  };

  // Wizard
  const loadWizardQuestions = async () => {
    try {
      const hrRes = await apiFetch(`${API}/questions?module_type=hr&role=${wizardRole}&experience_level=${wizardExp}`);
      setWizardHrQuestions(await hrRes.json());
      const techRes = await apiFetch(`${API}/questions?module_type=technical&role=${wizardRole}&experience_level=${wizardExp}`);
      setWizardTechQuestions(await techRes.json());
    } catch {}
  };

  const generateRoleLinks = async () => {
    try {
      const res = await apiFetch(`${API}/role-links`, {
        method: "POST",
        body: JSON.stringify({ role: wizardRole, experience_level: wizardExp, selected_hr_questions: Array.from(selectedHrIds), selected_tech_questions: Array.from(selectedTechIds) })
      });
      setGeneratedLinks(await res.json());
      fetchRoleLinks();
    } catch {}
  };

  const copyLink = (link: string, label: string) => { navigator.clipboard.writeText(link); setCopied(label); setTimeout(() => setCopied(""), 2000); };
  const logout = () => { localStorage.removeItem("admin_token"); router.push("/admin/login"); };
  const toggleSet = (set: Set<string>, id: string) => { const n = new Set(set); n.has(id) ? n.delete(id) : n.add(id); return n; };

  const totalInterviews = interviews.length;
  const completedInterviews = interviews.filter((i: any) => i.status === "completed").length;
  const activeInterviews = interviews.filter((i: any) => i.status === "active" || i.status === "in_progress").length;

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b border-border px-6 py-4">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <div className="flex items-center gap-4">
            <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/30 shadow-[0_0_20px_rgba(99,102,241,0.15)]">
              <Layers className="w-5 h-5 text-primary" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white tracking-tight">PineStack ATS Hub</h1>
              <p className="text-slate-500 text-xs font-medium">Interview & Question Management</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="px-3 py-1.5 bg-success/10 border border-success/20 rounded-lg text-success text-xs font-semibold flex items-center gap-1.5">
              <Activity className="w-3 h-3 animate-pulse" /> Online
            </div>
            <button onClick={logout} className="px-4 py-2 bg-surface hover:bg-surface-hover border border-border rounded-xl text-sm text-slate-300 hover:text-white transition-all flex items-center gap-2">
              <LogOut className="w-4 h-4" /> Logout
            </button>
          </div>
        </div>
      </header>

      {/* Tab bar */}
      <nav className="border-b border-border px-6">
        <div className="max-w-7xl mx-auto flex gap-1">
          {TABS.map((tab) => (
            <button key={tab.id} onClick={() => switchTab(tab.id)} className={`px-5 py-3.5 text-sm font-medium flex items-center gap-2 border-b-2 transition-all ${activeTab === tab.id ? "border-primary text-primary" : "border-transparent text-slate-400 hover:text-white hover:border-slate-600"}`}>
              <tab.icon className="w-4 h-4" />{tab.label}
            </button>
          ))}
        </div>
      </nav>

      <main className="max-w-7xl mx-auto p-6 space-y-6">

        {/* =============== OVERVIEW =============== */}
        {activeTab === "overview" && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              {[
                { label: "Total Interviews", value: totalInterviews, color: "text-primary", bg: "bg-primary/10" },
                { label: "Completed", value: completedInterviews, color: "text-success", bg: "bg-success/10" },
                { label: "Active", value: activeInterviews, color: "text-warning", bg: "bg-warning/10" },
                { label: "Questions in Bank", value: questions.length || "—", color: "text-slate-300", bg: "bg-slate-500/10" },
              ].map((s) => (
                <div key={s.label} className="glass-panel p-6 rounded-2xl">
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">{s.label}</p>
                  <p className={`text-3xl font-bold ${s.color}`}>{s.value}</p>
                </div>
              ))}
            </div>
            <div className="glass-panel p-6 rounded-2xl">
              <h3 className="text-lg font-semibold text-white mb-4 flex items-center gap-2"><Activity className="w-5 h-5 text-primary" /> Recent Sessions</h3>
              <div className="space-y-3">
                {interviews.slice(0, 5).map((int: any, idx: number) => (
                  <div key={idx} className="flex items-center justify-between p-3 bg-surface/50 rounded-xl border border-border">
                    <div>
                      <p className="text-sm font-medium text-white">{int.candidate_name || "Unknown"}</p>
                      <p className="text-xs text-slate-400">{int.position || "No position"} · {int.module_type}</p>
                    </div>
                    <span className={`px-3 py-1 rounded-lg text-xs font-bold border ${int.status === "completed" ? "bg-success/10 text-success border-success/30" : int.status === "active" || int.status === "in_progress" ? "bg-warning/10 text-warning border-warning/30" : "bg-slate-500/10 text-slate-300 border-slate-500/30"}`}>
                      {int.status ? int.status.charAt(0).toUpperCase() + int.status.slice(1) : "Pending"}
                    </span>
                  </div>
                ))}
                {interviews.length === 0 && <p className="text-sm text-slate-500 text-center py-6">No interviews yet.</p>}
              </div>
            </div>
          </>
        )}

        {/* =============== INTERVIEWS — WIZARD =============== */}
        {activeTab === "interviews" && (
          <>
            <div className="glass-panel p-8 rounded-2xl relative overflow-hidden">
              <div className="absolute top-0 right-0 w-64 h-64 bg-primary/5 rounded-full filter blur-[80px]" />
              <h3 className="text-lg font-semibold text-white mb-6 flex items-center gap-2 relative z-10">
                <Plus className="w-5 h-5 text-primary" /> Create Interview Link
              </h3>

              {/* Step indicators */}
              <div className="flex items-center gap-2 mb-8 relative z-10">
                {["Select Role", "Pick Questions", "Generate Links"].map((label, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <div className={`w-8 h-8 rounded-lg flex items-center justify-center text-xs font-bold border ${wizardStep >= i ? "bg-primary text-white border-primary" : "bg-surface text-slate-400 border-border"}`}>{i + 1}</div>
                    <span className={`text-sm font-medium ${wizardStep >= i ? "text-white" : "text-slate-500"}`}>{label}</span>
                    {i < 2 && <ChevronRight className="w-4 h-4 text-slate-600 mx-2" />}
                  </div>
                ))}
              </div>

              {/* Step 1: Role & Experience */}
              {wizardStep === 0 && (
                <div className="space-y-4 relative z-10">
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Role</label>
                      <select value={wizardRole} onChange={e => setWizardRole(e.target.value)} className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm text-white focus:border-primary focus:outline-none">
                        <option value="">Select role...</option>
                        {meta.roles?.map((r: string) => <option key={r} value={r}>{r}</option>)}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Experience</label>
                      <select value={wizardExp} onChange={e => setWizardExp(e.target.value)} className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm text-white focus:border-primary focus:outline-none">
                        <option value="">Select experience...</option>
                        {meta.experience_levels?.map((e: string) => <option key={e} value={e}>{e}</option>)}
                      </select>
                    </div>
                  </div>
                  <button disabled={!wizardRole || !wizardExp} onClick={() => { setWizardStep(1); loadWizardQuestions(); }} className="w-full py-3.5 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all disabled:opacity-40 flex items-center justify-center gap-2">
                    Next: Select Questions <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              )}

              {/* Step 2: Pick Questions */}
              {wizardStep === 1 && (
                <div className="space-y-6 relative z-10">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    {/* HR */}
                    <div>
                      <h4 className="text-sm font-bold text-success uppercase tracking-wider mb-3 flex items-center gap-2">
                        <CheckCircle className="w-4 h-4" /> HR Questions ({selectedHrIds.size} selected)
                      </h4>
                      <div className="space-y-2 max-h-80 overflow-y-auto pr-2">
                        {wizardHrQuestions.length === 0 ? <p className="text-xs text-slate-500 py-4">No HR questions for this role/experience. Add some in the Questions tab.</p> : wizardHrQuestions.map((q: any) => (
                          <label key={q.id} className={`flex items-start gap-3 p-3 rounded-xl border cursor-pointer transition-all ${selectedHrIds.has(q.id) ? "bg-success/10 border-success/30" : "bg-surface/30 border-border hover:border-success/30"}`}>
                            <input type="checkbox" checked={selectedHrIds.has(q.id)} onChange={() => setSelectedHrIds(toggleSet(selectedHrIds, q.id))} className="mt-0.5 accent-primary" />
                            <div className="flex-1 min-w-0">
                              <p className="text-sm text-white">{q.question_text}</p>
                              <p className="text-xs text-slate-500 mt-1">{q.category}</p>
                            </div>
                          </label>
                        ))}
                      </div>
                    </div>
                    {/* Technical */}
                    <div>
                      <h4 className="text-sm font-bold text-warning uppercase tracking-wider mb-3 flex items-center gap-2">
                        <CheckCircle className="w-4 h-4" /> Technical Questions ({selectedTechIds.size} selected)
                      </h4>
                      <div className="space-y-2 max-h-80 overflow-y-auto pr-2">
                        {wizardTechQuestions.length === 0 ? <p className="text-xs text-slate-500 py-4">No Technical questions for this role/experience. Add some in the Questions tab.</p> : wizardTechQuestions.map((q: any) => (
                          <label key={q.id} className={`flex items-start gap-3 p-3 rounded-xl border cursor-pointer transition-all ${selectedTechIds.has(q.id) ? "bg-warning/10 border-warning/30" : "bg-surface/30 border-border hover:border-warning/30"}`}>
                            <input type="checkbox" checked={selectedTechIds.has(q.id)} onChange={() => setSelectedTechIds(toggleSet(selectedTechIds, q.id))} className="mt-0.5 accent-primary" />
                            <div className="flex-1 min-w-0">
                              <p className="text-sm text-white">{q.question_text}</p>
                              <p className="text-xs text-slate-500 mt-1">{q.category}</p>
                            </div>
                          </label>
                        ))}
                      </div>
                    </div>
                  </div>
                  <div className="flex gap-3">
                    <button onClick={() => setWizardStep(0)} className="px-6 py-3 border border-border rounded-xl text-slate-300 hover:bg-surface transition-colors flex items-center gap-2"><ChevronLeft className="w-4 h-4" /> Back</button>
                    <button disabled={selectedHrIds.size === 0 && selectedTechIds.size === 0} onClick={() => { setWizardStep(2); generateRoleLinks(); }} className="flex-1 py-3 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all disabled:opacity-40 flex items-center justify-center gap-2">
                      Generate Links <ChevronRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )}

              {/* Step 3: Generated Links */}
              {wizardStep === 2 && (
                <div className="space-y-4 relative z-10">
                  {generatedLinks ? (
                    <>
                      <div className="p-5 bg-success/10 border border-success/20 rounded-2xl space-y-4">
                        <p className="text-sm font-bold text-success flex items-center gap-2"><CheckCircle className="w-4 h-4" /> Links Generated for {wizardRole} — {wizardExp}</p>
                        {generatedLinks.hr_magic_link && (
                          <div className="flex items-center justify-between gap-3 p-3 bg-surface/50 rounded-xl border border-border">
                            <div className="min-w-0 flex-1">
                              <p className="text-xs text-slate-400 font-semibold uppercase">HR Interview Link</p>
                              <p className="text-xs text-slate-300 font-mono mt-1 truncate">{generatedLinks.hr_magic_link}</p>
                            </div>
                            <button onClick={() => copyLink(generatedLinks.hr_magic_link, "hr")} className="p-2.5 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors shrink-0">
                              {copied === "hr" ? <CheckCircle className="w-4 h-4 text-success" /> : <Copy className="w-4 h-4 text-slate-300" />}
                            </button>
                          </div>
                        )}
                        {generatedLinks.tech_magic_link && (
                          <div className="flex items-center justify-between gap-3 p-3 bg-surface/50 rounded-xl border border-border">
                            <div className="min-w-0 flex-1">
                              <p className="text-xs text-slate-400 font-semibold uppercase">Technical Interview Link</p>
                              <p className="text-xs text-slate-300 font-mono mt-1 truncate">{generatedLinks.tech_magic_link}</p>
                            </div>
                            <button onClick={() => copyLink(generatedLinks.tech_magic_link, "tech")} className="p-2.5 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors shrink-0">
                              {copied === "tech" ? <CheckCircle className="w-4 h-4 text-success" /> : <Copy className="w-4 h-4 text-slate-300" />}
                            </button>
                          </div>
                        )}
                      </div>
                      <button onClick={() => { setWizardStep(0); setWizardRole(""); setWizardExp(""); setSelectedHrIds(new Set()); setSelectedTechIds(new Set()); setGeneratedLinks(null); }} className="w-full py-3 border border-border rounded-xl text-slate-300 hover:bg-surface transition-colors">
                        ← Create Another Interview
                      </button>
                    </>
                  ) : (
                    <div className="flex items-center justify-center py-12"><RefreshCw className="w-8 h-8 animate-spin text-primary" /></div>
                  )}
                </div>
              )}
            </div>
            
            {/* Generated Role Links Table */}
            <div className="glass-panel p-6 rounded-2xl mb-8">
              <div className="flex items-center justify-between mb-6">
                <h3 className="text-lg font-semibold text-white flex items-center gap-2"><LinkIcon className="w-5 h-5 text-primary" /> Generated Role Links</h3>
                <button onClick={fetchRoleLinks} className="p-2 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors"><RefreshCw className={`w-4 h-4 text-slate-300 ${loading ? "animate-spin" : ""}`} /></button>
              </div>
              <div className="overflow-x-auto rounded-xl border border-border">
                <table className="w-full text-left text-sm text-slate-300">
                  <thead className="bg-surface/80 text-xs text-slate-400 border-b border-border">
                    <tr><th className="px-5 py-4 font-semibold tracking-wider uppercase">Role & Exp.</th><th className="px-5 py-4 font-semibold tracking-wider uppercase">Created</th><th className="px-5 py-4 font-semibold tracking-wider uppercase">HR Link</th><th className="px-5 py-4 font-semibold tracking-wider uppercase">Tech Link</th></tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface/30">
                    {roleLinks.length === 0 ? (
                      <tr><td colSpan={4} className="px-5 py-10 text-center text-slate-500">No role links generated yet.</td></tr>
                    ) : roleLinks.map((link: any) => (
                      <tr key={link.id} className="hover:bg-surface/80 transition-colors">
                        <td className="px-5 py-4">
                          <div className="font-medium text-white">{link.role}</div>
                          <div className="text-xs text-slate-500 mt-1">{link.experience_level}</div>
                        </td>
                        <td className="px-5 py-4 text-xs text-slate-400">
                          {new Date(link.created_at).toLocaleDateString()}
                        </td>
                        <td className="px-5 py-4 font-mono text-xs max-w-[200px] truncate text-slate-400 cursor-pointer hover:text-white transition-colors" title="Click to copy" onClick={() => copyLink(link.hr_magic_link, "hr")}>{link.hr_magic_link}</td>
                        <td className="px-5 py-4 font-mono text-xs max-w-[200px] truncate text-slate-400 cursor-pointer hover:text-white transition-colors" title="Click to copy" onClick={() => copyLink(link.tech_magic_link, "tech")}>{link.tech_magic_link}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Sessions Table */}
            <div className="glass-panel p-6 rounded-2xl">
              <div className="flex items-center justify-between mb-6">
                <h3 className="text-lg font-semibold text-white flex items-center gap-2"><Users className="w-5 h-5 text-primary" /> Candidate Sessions</h3>
                <button onClick={fetchInterviews} className="p-2 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors"><RefreshCw className={`w-4 h-4 text-slate-300 ${loading ? "animate-spin" : ""}`} /></button>
              </div>
              <div className="overflow-x-auto rounded-xl border border-border">
                <table className="w-full text-left text-sm text-slate-300">
                  <thead className="bg-surface/80 text-xs text-slate-400 border-b border-border">
                    <tr><th className="px-5 py-4 font-semibold tracking-wider uppercase">Candidate</th><th className="px-5 py-4 font-semibold tracking-wider uppercase">Email</th><th className="px-5 py-4 font-semibold tracking-wider uppercase">Module</th><th className="px-5 py-4 font-semibold tracking-wider uppercase">Status</th></tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface/30">
                    {interviews.length === 0 ? (
                      <tr><td colSpan={4} className="px-5 py-10 text-center text-slate-500">{loading ? "Loading..." : "No sessions yet."}</td></tr>
                    ) : interviews.map((int: any, idx: number) => (
                      <tr key={idx} className="hover:bg-surface/80 transition-colors">
                        <td className="px-5 py-4 font-medium text-white">{int.candidate_name || "—"}</td>
                        <td className="px-5 py-4 text-xs font-mono text-slate-400">{int.candidate_email || "—"}</td>
                        <td className="px-5 py-4"><span className="px-2.5 py-1 bg-surface border border-border rounded-lg text-xs font-semibold uppercase">{int.module_type}</span></td>
                        <td className="px-5 py-4"><span className={`px-3 py-1 rounded-lg text-xs font-bold border ${int.status === "completed" ? "bg-success/10 text-success border-success/30" : int.status === "active" ? "bg-warning/10 text-warning border-warning/30" : "bg-slate-500/10 text-slate-300 border-slate-500/30"}`}>{int.status || "Pending"}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {/* =============== CANDIDATES =============== */}
        {activeTab === "candidates" && (
          <div className="glass-panel p-6 rounded-2xl">
            <div className="flex items-center justify-between mb-6">
              <h3 className="text-lg font-semibold text-white flex items-center gap-2"><Users className="w-5 h-5 text-primary" /> Candidates</h3>
              <button onClick={fetchCandidates} className="p-2 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors"><RefreshCw className={`w-4 h-4 text-slate-300 ${loading ? "animate-spin" : ""}`} /></button>
            </div>
            <div className="overflow-x-auto rounded-xl border border-border">
              <table className="w-full text-left text-sm text-slate-300">
                <thead className="bg-surface/80 text-xs text-slate-400 border-b border-border">
                  <tr><th className="px-5 py-4">Name</th><th className="px-5 py-4">Email</th><th className="px-5 py-4">Sessions</th><th className="px-5 py-4">Joined</th></tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface/30">
                  {candidates.length === 0 ? <tr><td colSpan={4} className="px-5 py-10 text-center text-slate-500">{loading ? "Loading..." : "No candidates."}</td></tr> : candidates.map((c: any, i: number) => (
                    <tr key={i} className="hover:bg-surface/80 transition-colors">
                      <td className="px-5 py-4 font-medium text-white">{c.name}</td>
                      <td className="px-5 py-4 text-xs font-mono text-slate-400">{c.email}</td>
                      <td className="px-5 py-4"><span className="px-2.5 py-1 bg-primary/10 text-primary border border-primary/20 rounded-lg text-xs font-bold">{c.sessions?.length || 0}</span></td>
                      <td className="px-5 py-4 text-xs text-slate-500">{c.created_at ? new Date(c.created_at).toLocaleDateString() : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* =============== QUESTIONS — FULL CRUD =============== */}
        {activeTab === "questions" && (
          <>
            {/* Filter Bar */}
            <div className="glass-panel p-5 rounded-2xl">
              <div className="flex items-center gap-3 flex-wrap">
                <Filter className="w-4 h-4 text-slate-400 shrink-0" />
                <select value={qFilter.role} onChange={e => { const f = { ...qFilter, role: e.target.value }; setQFilter(f); fetchQuestions(f); }} className="bg-surface/50 border border-border rounded-xl px-3 py-2 text-sm text-white focus:border-primary focus:outline-none">
                  <option value="">All Roles</option>
                  {meta.roles?.map((r: string) => <option key={r} value={r}>{r}</option>)}
                </select>
                <select value={qFilter.experience_level} onChange={e => { const f = { ...qFilter, experience_level: e.target.value }; setQFilter(f); fetchQuestions(f); }} className="bg-surface/50 border border-border rounded-xl px-3 py-2 text-sm text-white focus:border-primary focus:outline-none">
                  <option value="">All Experience</option>
                  {meta.experience_levels?.map((e: string) => <option key={e} value={e}>{e}</option>)}
                </select>
                <select value={qFilter.module_type} onChange={e => { const f = { ...qFilter, module_type: e.target.value }; setQFilter(f); fetchQuestions(f); }} className="bg-surface/50 border border-border rounded-xl px-3 py-2 text-sm text-white focus:border-primary focus:outline-none">
                  <option value="">All Modules</option>
                  <option value="hr">HR</option>
                  <option value="technical">Technical</option>
                </select>
                <div className="flex-1" />
                <button onClick={() => setShowAddForm(true)} className="px-4 py-2 bg-primary hover:bg-primary-hover text-white rounded-xl text-sm font-medium transition-all flex items-center gap-2 shadow-[0_0_15px_rgba(99,102,241,0.2)]">
                  <Plus className="w-4 h-4" /> Add Question
                </button>
              </div>
            </div>

            {/* Add Question Form */}
            {showAddForm && (
              <div className="glass-panel p-6 rounded-2xl border-2 border-primary/30 animate-in fade-in slide-in-from-top-2 duration-200">
                <div className="flex items-center justify-between mb-5">
                  <h3 className="text-base font-semibold text-white flex items-center gap-2"><Plus className="w-4 h-4 text-primary" /> New Question</h3>
                  <button onClick={() => setShowAddForm(false)} className="p-1.5 hover:bg-surface rounded-lg transition-colors"><X className="w-4 h-4 text-slate-400" /></button>
                </div>
                <div className="space-y-4">
                  <textarea value={newQ.question_text} onChange={e => setNewQ({ ...newQ, question_text: e.target.value })} placeholder="Enter question text..." className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm text-white focus:border-primary focus:outline-none min-h-[80px] resize-y placeholder-slate-600" />
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <select value={newQ.module_type} onChange={e => setNewQ({ ...newQ, module_type: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      <option value="hr">HR</option>
                      <option value="technical">Technical</option>
                    </select>
                    <select value={newQ.category} onChange={e => setNewQ({ ...newQ, category: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      {meta.categories?.map((c: string) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
                    </select>
                    <select value={newQ.role} onChange={e => setNewQ({ ...newQ, role: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      <option value="">Select Role</option>
                      {meta.roles?.map((r: string) => <option key={r} value={r}>{r}</option>)}
                    </select>
                    <select value={newQ.experience_level} onChange={e => setNewQ({ ...newQ, experience_level: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      <option value="">Select Experience</option>
                      {meta.experience_levels?.map((e: string) => <option key={e} value={e}>{e}</option>)}
                    </select>
                  </div>
                  <textarea value={newQ.ideal_answer} onChange={e => setNewQ({ ...newQ, ideal_answer: e.target.value })} placeholder="Ideal answer (for AI grading)..." className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm text-white focus:border-primary focus:outline-none min-h-[60px] resize-y placeholder-slate-600" />
                  <button onClick={addQuestion} disabled={!newQ.question_text || !newQ.role || !newQ.experience_level} className="w-full py-3 bg-primary hover:bg-primary-hover text-white rounded-xl font-medium transition-all disabled:opacity-40">
                    Add to Question Bank
                  </button>
                </div>
              </div>
            )}

            {/* Edit Modal */}
            {editingQ && (
              <div className="glass-panel p-6 rounded-2xl border-2 border-warning/30 animate-in fade-in duration-200">
                <div className="flex items-center justify-between mb-5">
                  <h3 className="text-base font-semibold text-white flex items-center gap-2"><Edit3 className="w-4 h-4 text-warning" /> Edit Question</h3>
                  <button onClick={() => setEditingQ(null)} className="p-1.5 hover:bg-surface rounded-lg transition-colors"><X className="w-4 h-4 text-slate-400" /></button>
                </div>
                <div className="space-y-4">
                  <textarea value={editingQ.question_text} onChange={e => setEditingQ({ ...editingQ, question_text: e.target.value })} className="w-full bg-surface/50 border border-border rounded-xl px-4 py-3 text-sm text-white focus:border-primary focus:outline-none min-h-[80px] resize-y" />
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <select value={editingQ.module_type} onChange={e => setEditingQ({ ...editingQ, module_type: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      <option value="hr">HR</option><option value="technical">Technical</option>
                    </select>
                    <select value={editingQ.category} onChange={e => setEditingQ({ ...editingQ, category: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      {meta.categories?.map((c: string) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
                    </select>
                    <select value={editingQ.role || ""} onChange={e => setEditingQ({ ...editingQ, role: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      {meta.roles?.map((r: string) => <option key={r} value={r}>{r}</option>)}
                    </select>
                    <select value={editingQ.experience_level || ""} onChange={e => setEditingQ({ ...editingQ, experience_level: e.target.value })} className="bg-surface/50 border border-border rounded-xl px-3 py-2.5 text-sm text-white focus:border-primary focus:outline-none">
                      {meta.experience_levels?.map((e: string) => <option key={e} value={e}>{e}</option>)}
                    </select>
                  </div>
                  <button onClick={saveEditQuestion} className="w-full py-3 bg-warning hover:bg-yellow-600 text-white rounded-xl font-medium transition-all">Save Changes</button>
                </div>
              </div>
            )}

            {/* Question List */}
            <div className="glass-panel p-6 rounded-2xl">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-base font-semibold text-white">{questions.length} Question{questions.length !== 1 ? "s" : ""}</h3>
                <button onClick={() => fetchQuestions()} className="p-1.5 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors"><RefreshCw className={`w-3.5 h-3.5 text-slate-300 ${loading ? "animate-spin" : ""}`} /></button>
              </div>
              <div className="space-y-3">
                {questions.length === 0 ? <p className="text-center text-slate-500 py-10">{loading ? "Loading..." : "No questions found. Add some!"}</p> : questions.map((q: any) => (
                  <div key={q.id} className="p-4 bg-surface/50 border border-border rounded-xl group hover:border-primary/30 transition-all">
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-2 flex-wrap">
                          <span className={`px-2 py-0.5 text-xs font-bold rounded-md uppercase ${q.module_type === "hr" ? "bg-success/10 text-success" : "bg-warning/10 text-warning"}`}>{q.module_type}</span>
                          <span className="px-2 py-0.5 bg-primary/10 text-primary text-xs font-bold rounded-md">{q.category?.replace(/_/g, " ")}</span>
                          {q.role && <span className="px-2 py-0.5 bg-slate-500/10 text-slate-300 text-xs font-medium rounded-md">{q.role}</span>}
                          {q.experience_level && <span className="px-2 py-0.5 bg-slate-500/10 text-slate-400 text-xs rounded-md">{q.experience_level}</span>}
                        </div>
                        <p className="text-sm text-white">{q.question_text}</p>
                      </div>
                      <div className="flex items-center gap-1 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                        <button onClick={() => setEditingQ(q)} className="p-2 hover:bg-surface rounded-lg transition-colors"><Edit3 className="w-3.5 h-3.5 text-slate-400 hover:text-warning" /></button>
                        <button onClick={() => deleteQuestion(q.id)} className="p-2 hover:bg-surface rounded-lg transition-colors"><Trash2 className="w-3.5 h-3.5 text-slate-400 hover:text-danger" /></button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {/* =============== ANALYTICS =============== */}
        {activeTab === "analytics" && (
          <div className="glass-panel p-6 rounded-2xl">
            <div className="flex items-center justify-between mb-6">
              <h3 className="text-lg font-semibold text-white flex items-center gap-2"><BarChart3 className="w-5 h-5 text-primary" /> AI Leaderboard</h3>
              <button onClick={fetchAnalytics} className="p-2 bg-surface hover:bg-surface-hover rounded-lg border border-border transition-colors"><RefreshCw className={`w-4 h-4 text-slate-300 ${loading ? "animate-spin" : ""}`} /></button>
            </div>
            <div className="overflow-x-auto rounded-xl border border-border">
              <table className="w-full text-left text-sm text-slate-300">
                <thead className="bg-surface/80 text-xs text-slate-400 border-b border-border">
                  <tr><th className="px-5 py-4">#</th><th className="px-5 py-4">Candidate</th><th className="px-5 py-4">Role</th><th className="px-5 py-4">Score</th></tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface/30">
                  {analytics.length === 0 ? <tr><td colSpan={4} className="px-5 py-10 text-center text-slate-500">{loading ? "Loading..." : "No graded interviews yet."}</td></tr> : analytics.map((a: any, i: number) => (
                    <tr key={i} className="hover:bg-surface/80 transition-colors">
                      <td className="px-5 py-4"><span className={`w-7 h-7 inline-flex items-center justify-center rounded-lg text-xs font-bold ${i === 0 ? "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30" : i === 1 ? "bg-slate-400/20 text-slate-300 border border-slate-400/30" : "bg-surface text-slate-400 border border-border"}`}>{i + 1}</span></td>
                      <td className="px-5 py-4 font-medium text-white">{a.candidate_name}</td>
                      <td className="px-5 py-4 text-slate-400">{a.role}</td>
                      <td className="px-5 py-4"><div className="flex items-center gap-2"><div className="w-20 h-2 bg-surface rounded-full overflow-hidden"><div className="h-full bg-primary rounded-full" style={{ width: `${a.ai_score || 0}%` }} /></div><span className="text-xs font-bold text-primary">{a.ai_score?.toFixed(1) || "—"}</span></div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
