"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  Eye,
  EyeOff,
  Fingerprint,
  KeyRound,
  Lock,
  Mail,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  User,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function AdminAuthPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [masterKey, setMasterKey] = useState("");
  const [showPass, setShowPass] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const passStrength =
    password.length === 0 ? 0 : password.length < 8 ? 33 : password.length < 10 ? 66 : 100;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const endpoint = mode === "login" ? "/api/admin/auth/login" : "/api/admin/auth/register";
      const payload =
        mode === "login"
          ? { email, password }
          : { fullName, email, password, masterKey };

      const res = await apiFetch<{ token: string; admin: { fullName: string; email: string; role: string } }>(
        endpoint,
        { method: "POST", body: JSON.stringify(payload) }
      );

      localStorage.setItem("quranai_admin_token", res.token);
      localStorage.setItem("quranai_admin_user", JSON.stringify(res.admin));
      router.push("/admin");
    } catch (err) {
      setError(err instanceof Error ? err.message : "প্রমাণীকরণ ব্যর্থ হয়েছে। আবার চেষ্টা করুন।");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen w-full bg-[#070B0A] text-slate-100 flex items-center justify-center p-4 sm:p-6 relative overflow-hidden">
      {/* Subtle Ambient Emerald-Gold Glow */}
      <div className="pointer-events-none absolute -top-32 -left-32 w-96 h-96 rounded-full bg-emerald-600/15 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 -right-32 w-96 h-96 rounded-full bg-amber-500/10 blur-3xl" />

      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 rounded-[28px] overflow-hidden border border-emerald-800/50 bg-[#0D1412]/90 backdrop-blur-xl shadow-[0_30px_90px_-20px_rgba(0,0,0,0.8)] relative z-10">
        {/* LEFT: Enterprise Security Telemetry Showcase */}
        <div className="lg:col-span-5 bg-gradient-to-br from-[#064E3B] via-[#043629] to-[#021F18] p-7 sm:p-9 flex flex-col justify-between gap-6 border-b lg:border-b-0 lg:border-r border-emerald-700/40">
          <div className="space-y-4">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/10 border border-white/15 px-3.5 py-1 text-[11px] font-bold text-amber-300">
              <Fingerprint className="w-3.5 h-3.5" />
              সুরক্ষিত অ্যাডমিন পোর্টাল
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold text-white leading-snug">
              কুরআনএআই অপারেশন ও এআই কন্ট্রোল হাব
            </h1>
            <p className="text-xs sm:text-sm text-emerald-100/80 leading-relaxed">
              শুধুমাত্র অনুমোদিত সুপার অ্যাডমিনদের জন্য সংরক্ষিত। প্রতিটি লগইন ও পরিবর্তন রিয়েল-টাইম অডিট লগে সংরক্ষিত হয়।
            </p>
          </div>

          <div className="space-y-2.5">
            {[
              { title: "ব্রুট-ফোর্স লকআউট", desc: "৫ বার ভুল চেষ্টায় আইপি ১৫ মিনিটের জন্য অটো-ব্লক" },
              { title: "মাস্টার ইনভাইট কী", desc: "সার্ভারের গোপন কী ছাড়া নতুন অ্যাডমিন নিবন্ধন অসম্ভব" },
              { title: "ক্রিপ্টোগ্রাফিক RBAC", desc: "১২ ঘণ্টার এনক্রিপ্টেড সুপার অ্যাডমিন সেশন টোকেন" },
            ].map((item) => (
              <div
                key={item.title}
                className="rounded-2xl bg-emerald-950/60 border border-emerald-700/40 px-4 py-3 flex items-start gap-3"
              >
                <CheckCircle2 className="w-4 h-4 text-amber-300 shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-bold text-white">{item.title}</p>
                  <p className="text-[11px] text-emerald-200/80 mt-0.5">{item.desc}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between text-[11px] font-semibold text-emerald-200/80 pt-2 border-t border-emerald-700/40">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              সাবডোমেইন রেডি (ops.*)
            </span>
            <span className="text-amber-300">৫-স্তরের সুরক্ষা</span>
          </div>
        </div>

        {/* RIGHT: Interactive Admin Sign-In / Invite-Only Sign-Up Form */}
        <div className="lg:col-span-7 p-7 sm:p-10 flex flex-col justify-center">
          <div className="flex items-start justify-between gap-4 mb-6">
            <div>
              <h2 className="text-2xl font-bold text-white">
                {mode === "login" ? "অ্যাডমিন সাইন-ইন" : "নতুন অ্যাডমিন নিবন্ধন"}
              </h2>
              <p className="text-xs text-slate-400 mt-1">
                {mode === "login"
                  ? "আপনার সুপার অ্যাডমিন ইমেইল ও পাসওয়ার্ড দিয়ে প্রবেশ করুন"
                  : "সার্ভারের মাস্টার ইনভাইট কী দিয়ে সুপার অ্যাডমিন অ্যাকাউন্ট তৈরি করুন"}
              </p>
            </div>

            <button
              type="button"
              onClick={() => {
                setMode(mode === "login" ? "register" : "login");
                setError(null);
              }}
              className="shrink-0 rounded-full bg-emerald-500/15 border border-emerald-500/30 hover:bg-emerald-500/25 px-4 py-1.5 text-xs font-bold text-emerald-300 transition cursor-pointer"
            >
              {mode === "login" ? "নিবন্ধন করুন" : "সাইন-ইন করুন"}
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1.5">পূর্ণ নাম</label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="যেমন: আব্দুল্লাহ আল মামুন"
                    className="w-full rounded-xl border border-emerald-900/70 bg-[#080E0C] pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-500 transition"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1.5">অ্যাডমিন ইমেইল</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@quranai.app"
                  className="w-full rounded-xl border border-emerald-900/70 bg-[#080E0C] pl-10 pr-4 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-500 transition"
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-bold text-slate-300">পাসওয়ার্ড</label>
                {mode === "register" && (
                  <span className="text-[11px] font-semibold text-slate-400">কমপক্ষে ১০ অক্ষর</span>
                )}
              </div>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type={showPass ? "text" : "password"}
                  required
                  minLength={mode === "register" ? 10 : 6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="শক্তিশালী পাসওয়ার্ড লিখুন"
                  className="w-full rounded-xl border border-emerald-900/70 bg-[#080E0C] pl-10 pr-11 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-500 transition"
                />
                <button
                  type="button"
                  onClick={() => setShowPass((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white p-1"
                >
                  {showPass ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              {mode === "register" && password.length > 0 && (
                <div className="mt-2 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${
                      passStrength === 100 ? "bg-emerald-400" : passStrength === 66 ? "bg-amber-400" : "bg-red-500"
                    }`}
                    style={{ width: `${passStrength}%` }}
                  />
                </div>
              )}
            </div>

            {mode === "register" && (
              <div>
                <label className="block text-xs font-bold text-amber-300 mb-1.5">
                  মাস্টার ইনভাইট কী (সার্ভার সিক্রেট)
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-amber-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    required
                    value={masterKey}
                    onChange={(e) => setMasterKey(e.target.value)}
                    placeholder="যেমন: QAI-MASTER-2026"
                    className="w-full rounded-xl border border-amber-500/40 bg-[#080E0C] pl-10 pr-4 py-2.5 text-sm text-amber-200 placeholder:text-slate-500 focus:outline-none focus:border-amber-400 transition"
                  />
                </div>
              </div>
            )}

            {error && (
              <div className="rounded-xl bg-red-500/10 border border-red-500/40 px-4 py-2.5 flex items-center gap-2 text-xs font-bold text-red-300">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#064E3B] via-emerald-700 to-[#064E3B] hover:from-emerald-600 hover:to-emerald-800 text-white font-bold py-3.5 text-sm shadow-lg transition disabled:opacity-60 cursor-pointer"
            >
              <Sparkles className="w-4 h-4 text-amber-300" />
              {loading
                ? "নিরাপত্তা যাচাই হচ্ছে..."
                : mode === "login"
                  ? "ড্যাশবোর্ডে প্রবেশ করুন"
                  : "সুপার অ্যাডমিন অ্যাকাউন্ট তৈরি করুন"}
            </button>

            <div className="pt-2 flex items-center justify-center gap-1.5 text-[11px] font-semibold text-slate-500">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-500" />
              এন্ড-টু-এন্ড এনক্রিপ্টেড ও অডিট-লগড অ্যাডমিন সেশন
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}