"use client";
import { AnimatedSelect, SelectOption } from "@/components/AnimatedSelect";
import { MadrasaCombobox } from "@/components/MadrasaCombobox";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  BookOpen,
  Building2,
  CheckCircle2,
  GraduationCap,
  KeyRound,
  Lock,
  Mail,
  Phone,
  ShieldCheck,
  User,
} from "lucide-react";
import { API_BASE } from "@/lib/api";
import { OtpInput4 } from "@/components/OtpInput4";
import { Auth3DBillboardSlider } from "@/components/Auth3DBillboardSlider";

type AuthMode = "login" | "signup" | "forgot" | "reset" | "backup";
type SignupTab = "INDIVIDUAL_LEARNER" | "MADRASA_STUDENT" | "USTAD";


const LEFT_BG_IMAGE = "/images/auth-quran-visual.svg";


function getDashboardRoute(role?: string): string {
  switch (role) {
    case "SUPER_ADMIN":
    case "MODERATOR":
    case "MADRASA_ADMIN":
      return "/admin";
    case "USTAD":
      return "/ustad";
    default:
      return "/studio";
  }
}

function AuthContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [mode, setMode] = useState<AuthMode>("login");
  const [tab, setTab] = useState<SignupTab>("INDIVIDUAL_LEARNER");
  const [step, setStep] = useState<"form" | "otp">("form");

  // Form fields
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [learnerCategory, setLearnerCategory] = useState("SCHOOL_COLLEGE_STUDENT");
  const [madrasaCode, setMadrasaCode] = useState("");
  const [madrasaProgram, setMadrasaProgram] = useState("");
  const [qualification, setQualification] = useState("");
  const [learnerCatOptions, setLearnerCatOptions] = useState<{ value: string; label: string }[]>([]);
  const [deptOptions, setDeptOptions] = useState<SelectOption[]>([]);
  const [qualOptions, setQualOptions] = useState<SelectOption[]>([]);

  useEffect(() => {
    fetch(`${API_BASE}/api/options`)
      .then((r) => r.json())
      .then((data) => {
        if (!Array.isArray(data.options)) return;
        const depts = data.options
          .filter((o: { category: string }) => o.category === "MADRASA_DEPARTMENT")
          .map((o: { value: string; label: string; desc?: string }) => ({ value: o.value, label: o.label, desc: o.desc || undefined }));
        const quals = data.options
          .filter((o: { category: string }) => o.category === "USTAD_QUALIFICATION")
          .map((o: { value: string; label: string; desc?: string }) => ({ value: o.value, label: o.label, desc: o.desc || undefined }));
        setDeptOptions(depts);
        if (depts.length > 0) setMadrasaProgram((prev) => prev || depts[0].value);
        const learners = data.options
          .filter((o: { category: string }) => o.category === "LEARNER_CATEGORY")
          .map((o: { value: string; label: string }) => ({ value: o.value, label: o.label }));
        setLearnerCatOptions(learners);
        setQualOptions(quals);
      })
      .catch(() => {});
  }, []);

  // OTP / Reset / Backup
  const [otpCode, setOtpCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [backupCode, setBackupCode] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    const rToken = searchParams.get("resetToken");
    if (rToken) {
      setResetToken(rToken);
      setMode("reset");
      return;
    }
    const qEmail = searchParams.get("email");
    const qCode = searchParams.get("code");
    if (qEmail && qCode && qCode.length === 4) {
      setMode("signup");
      setEmail(qEmail);
      setOtpCode(qCode);
      setStep("otp");
    }
  }, [searchParams]);

  function switchMode(next: AuthMode) {
    setMode(next);
    setStep("form");
    setError(null);
    setSuccess(null);
  }

  function persistSession(token: string, user: { fullName: string; email: string; avatarUrl?: string }) {
    localStorage.setItem("quranai_user_token", token);
    localStorage.setItem("quranai_user_name", user.fullName || "");
    localStorage.setItem("quranai_user_email", user.email || "");
    localStorage.setItem("quranai_user_avatar", user.avatarUrl || "");
    window.dispatchEvent(new Event("quranai-auth-changed"));
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "লগইন ব্যর্থ হয়েছে।");

      persistSession(data.token, data.user);
      setSuccess("সফলভাবে প্রবেশ করেছেন! স্টুডিওতে নিয়ে যাওয়া হচ্ছে...");
      setTimeout(() => router.push(getDashboardRoute(data?.user?.role)), 800);
    } catch (err) {
      setError(err instanceof Error ? err.message : "সার্ভার সংযোগে সমস্যা।");
    } finally {
      setLoading(false);
    }
  }

  async function handleBackupLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/login-backup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, code: backupCode }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "ব্যাকআপ কোড সঠিক নয়।");

      persistSession(data.token, data.user);
      setSuccess("ব্যাকআপ কোড যাচাই সফল! স্টুডিওতে নিয়ে যাওয়া হচ্ছে...");
      setTimeout(() => router.push(getDashboardRoute(data?.user?.role)), 800);
    } catch (err) {
      setError(err instanceof Error ? err.message : "লগইন ব্যর্থ হয়েছে।");
    } finally {
      setLoading(false);
    }
  }

  async function handleSignupSendOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/otp/send`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "কোড পাঠানো যায়নি।");
      setStep("otp");
      setSuccess("আপনার ইমেইলে ৪ সংখ্যার ভেরিফিকেশন কোড পাঠানো হয়েছে।");
    } catch (err) {
      setError(err instanceof Error ? err.message : "কোড পাঠানো যায়নি।");
    } finally {
      setLoading(false);
    }
  }

  async function handleOtpVerifyAndCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const vRes = await fetch(`${API_BASE}/api/otp/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, code: otpCode }),
      });
      const vData = await vRes.json();
      if (!vRes.ok) throw new Error(vData.error || "কোডটি সঠিক নয়।");

      const sRes = await fetch(`${API_BASE}/api/auth/signup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fullName: fullName || "ব্যবহারকারী",
          email,
          phone,
          password,
          role: tab,
          learnerCategory: tab === "INDIVIDUAL_LEARNER" ? learnerCategory : undefined,
          madrasaCode: tab !== "INDIVIDUAL_LEARNER" ? madrasaCode : undefined,
          madrasaProgram: tab === "MADRASA_STUDENT" ? madrasaProgram : undefined,
          qualification: tab === "USTAD" ? qualification : undefined,
        }),
      });
      const sData = await sRes.json();
      if (!sRes.ok) throw new Error(sData.error || "অ্যাকাউন্ট তৈরি করা যায়নি।");

      persistSession(sData.token, sData.user);
      setSuccess("অ্যাকাউন্ট সফলভাবে তৈরি হয়েছে! স্টুডিওতে নিয়ে যাওয়া হচ্ছে...");
      setTimeout(() => router.push(getDashboardRoute(vData?.user?.role)), 900);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ভেরিফিকেশন ব্যর্থ হয়েছে।");
    } finally {
      setLoading(false);
    }
  }

  async function handleForgotSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/forgot-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "অনুরোধ পাঠানো যায়নি।");
      setSuccess(data.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "অনুরোধ পাঠানো যায়নি।");
    } finally {
      setLoading(false);
    }
  }

  async function handleResetSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirmPassword) {
      setError("দুটি পাসওয়ার্ড মেলেনি।");
      return;
    }
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/reset-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: resetToken, newPassword: password }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "পাসওয়ার্ড পরিবর্তন করা যায়নি।");
      setSuccess(data.message);
      setPassword("");
      setConfirmPassword("");
      setTimeout(() => switchMode("login"), 1600);
    } catch (err) {
      setError(err instanceof Error ? err.message : "পাসওয়ার্ড পরিবর্তন ব্যর্থ হয়েছে।");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-[calc(100dvh-80px)] w-full bg-[#FAFAF8] text-slate-900 flex items-center justify-center px-4 sm:px-6 py-5 lg:py-6"><div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
      {/* LEFT SPLIT PANEL: 3D BILLBOARD SLIDER */}
      <Auth3DBillboardSlider />

      {/* RIGHT SPLIT PANEL: AUTH FORM */}
      <div className="lg:col-span-7 flex items-center justify-center">
        <div className="w-full h-full bg-white rounded-3xl border border-slate-200/80 shadow-[0_20px_50px_-20px_rgba(6,78,59,0.12)] p-5 sm:p-6 space-y-3 flex flex-col justify-center">
          {/* Top Mode Switcher */}
          {(mode === "login" || mode === "signup") && step === "form" && (
            <div className="grid grid-cols-2 rounded-2xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => switchMode("login")}
                className={`py-2.5 rounded-xl text-xs font-bold transition cursor-pointer ${
                  mode === "login" ? "bg-white text-[#064E3B] shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                লগইন করুন
              </button>
              <button
                type="button"
                onClick={() => switchMode("signup")}
                className={`py-2.5 rounded-xl text-xs font-bold transition cursor-pointer ${
                  mode === "signup" ? "bg-white text-[#064E3B] shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                নতুন অ্যাকাউন্ট
              </button>
            </div>
          )}

          {/* Header */}
          <div className="text-center space-y-1">
            <h1 className="text-2xl font-extrabold text-slate-900">
              {mode === "forgot"
                ? "পাসওয়ার্ড পুনরুদ্ধার"
                : mode === "reset"
                  ? "নতুন পাসওয়ার্ড সেট করুন"
                  : mode === "backup"
                    ? "ব্যাকআপ কোড দিয়ে প্রবেশ"
                    : step === "otp"
                      ? "ইমেইল নিশ্চিত করুন"
                      : mode === "signup"
                        ? "আপনার অ্যাকাউন্ট তৈরি করুন"
                        : "স্বাগতম, আবার ফিরে আসার জন্য"}
            </h1>
            <p className="text-xs text-slate-500">
              {step === "otp"
                ? `${email} ঠিকানায় পাঠানো ৪ সংখ্যার কোডটি বসান`
                : mode === "backup"
                  ? "আপনার সংরক্ষিত ৮ ডিজিটের এককালীন ব্যাকআপ কোড দিন"
                  : "আসল Gmail, Outlook বা প্রফেশনাল ইমেইল ব্যবহার করুন"}
            </p>
          </div>

          {error && <div className="rounded-2xl bg-red-50 border border-red-200 px-4 py-3 text-xs font-bold text-red-700">{error}</div>}
          {success && (
            <div className="rounded-2xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs font-bold text-emerald-800 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span>{success}</span>
            </div>
          )}

          {/* 3-TAB ROLE SELECTOR (SIGNUP ONLY) */}
          {mode === "signup" && step === "form" && (
            <div className="grid grid-cols-3 gap-2">
              {[
                { id: "INDIVIDUAL_LEARNER" as SignupTab, label: "সাধারণ শিক্ষার্থী", icon: User },
                { id: "MADRASA_STUDENT" as SignupTab, label: "মাদ্রাসা শিক্ষার্থী", icon: GraduationCap },
                { id: "USTAD" as SignupTab, label: "উস্তাদ / শিক্ষক", icon: BookOpen },
              ].map((item) => {
                const Icon = item.icon;
                const active = tab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setTab(item.id)}
                    className={`flex flex-col items-center gap-1.5 rounded-2xl border p-3 text-[11px] font-bold transition cursor-pointer ${
                      active
                        ? "border-[#064E3B] bg-emerald-50/70 text-[#064E3B] shadow-sm"
                        : "border-slate-200 bg-white text-slate-600 hover:border-slate-300"
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          )}

          {/* LOGIN FORM */}
          {mode === "login" && (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">ইমেইল ঠিকানা</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@gmail.com"
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-4 py-3 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-bold text-slate-700">পাসওয়ার্ড</label>
                  <button type="button" onClick={() => switchMode("forgot")} className="text-[11px] font-bold text-[#064E3B] hover:underline cursor-pointer">
                    পাসওয়ার্ড ভুলে গেছেন?
                  </button>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-4 py-3 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-sm font-bold shadow-md transition disabled:opacity-60 cursor-pointer"
              >
                {loading ? "প্রবেশ করা হচ্ছে..." : "লগইন করুন →"}
              </button>

              <div className="text-center pt-1">
                <button type="button" onClick={() => switchMode("backup")} className="text-xs font-bold text-slate-500 hover:text-[#064E3B] cursor-pointer">
                  জরুরি ব্যাকআপ কোড দিয়ে প্রবেশ করুন
                </button>
              </div>
            </form>
          )}

          {/* SIGNUP FORM (3 TABS) */}
          {mode === "signup" && step === "form" && (
            <form onSubmit={handleSignupSendOtp} className="space-y-2.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">পূর্ণ নাম</label>
                  <div className="relative">
                    <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="আব্দুল্লাহ আল মামুন"
                      className="w-full rounded-xl border border-slate-200 pl-10 pr-3 py-2 text-sm focus:border-[#064E3B] focus:outline-none"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">মোবাইল নম্বর</label>
                  <div className="relative">
                    <Phone className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="01XXXXXXXXX"
                      className="w-full rounded-xl border border-slate-200 pl-10 pr-3 py-2 text-sm focus:border-[#064E3B] focus:outline-none"
                    />
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">ইমেইল ঠিকানা</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@gmail.com"
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-3 py-2 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>

              {/* ROLE-SPECIFIC FIELDS */}
              {tab === "INDIVIDUAL_LEARNER" && (
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">আপনার পেশা / ক্যাটাগরি</label>
                  <select
                    value={learnerCategory}
                    onChange={(e) => setLearnerCategory(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-[#064E3B] focus:outline-none"
                  >
                    {learnerCatOptions.map((c) => (
                      <option key={c.value} value={c.value}>{c.label}</option>
                    ))}
                  </select>
                </div>
              )}

              {tab === "MADRASA_STUDENT" && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">মাদ্রাসা নির্বাচন করুন</label>
                    <MadrasaCombobox
                      codeValue={madrasaCode}
                      onSelect={(code) => setMadrasaCode(code)}
                      mode="student" placeholder="মাদ্রাসার নাম বা EIIN খুঁজুন..."
                    /></div>
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">বিভাগ / প্রোগ্রাম</label>
                    <AnimatedSelect
                      value={madrasaProgram}
                      onChange={setMadrasaProgram}
                      options={deptOptions}
                      placeholder="বিভাগ নির্বাচন করুন"
                    />
                  </div>
                </div>
              )}

              {tab === "USTAD" && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">মাদ্রাসা নির্বাচন করুন (ঐচ্ছিক)</label>
                    <MadrasaCombobox
                      codeValue={madrasaCode}
                      onSelect={(code) => setMadrasaCode(code)}
                      mode="teacher" placeholder="আপনার মাদ্রাসা খুঁজুন..."
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">শিক্ষাগত যোগ্যতা / পদবি</label>
                    <AnimatedSelect
                      value={qualification}
                      onChange={setQualification}
                      options={qualOptions}
                      placeholder="যোগ্যতা নির্বাচন করুন"
                    />
                  </div>
                </div>
              )}

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">পাসওয়ার্ড</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="কমপক্ষে ৬ অক্ষর"
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-3 py-2 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-sm font-bold shadow-md transition disabled:opacity-60 cursor-pointer"
              >
                {loading ? "কোড পাঠানো হচ্ছে..." : "ভেরিফিকেশন কোড পাঠান →"}
              </button>
            </form>
          )}

          {/* OTP VERIFY STEP */}
          {mode === "signup" && step === "otp" && (
            <form onSubmit={handleOtpVerifyAndCreate} className="space-y-6">
              <OtpInput4 value={otpCode} onChange={setOtpCode} disabled={loading} />
              <button
                type="submit"
                disabled={loading || otpCode.length !== 4}
                className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-sm font-bold shadow-md transition disabled:opacity-50 cursor-pointer"
              >
                {loading ? "যাচাই করা হচ্ছে..." : "ইমেইল নিশ্চিত করুন"}
              </button>
              <div className="flex items-center justify-between text-xs font-bold">
                <button type="button" onClick={() => setStep("form")} className="text-slate-500 hover:text-slate-800 cursor-pointer">
                  ← তথ্য পরিবর্তন করুন
                </button>
                <button type="button" disabled={loading} onClick={(e) => void handleSignupSendOtp(e)} className="text-[#064E3B] hover:underline cursor-pointer">
                  পুনরায় কোড পাঠান
                </button>
              </div>
            </form>
          )}

          {/* FORGOT PASSWORD */}
          {mode === "forgot" && (
            <form onSubmit={handleForgotSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">নিবন্ধিত ইমেইল ঠিকানা</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@gmail.com"
                  className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm focus:border-[#064E3B] focus:outline-none"
                />
              </div>
              <button type="submit" disabled={loading} className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-sm font-bold shadow-md cursor-pointer">
                {loading ? "পাঠানো হচ্ছে..." : "রিসেট লিংক পাঠান →"}
              </button>
              <div className="text-center">
                <button type="button" onClick={() => switchMode("login")} className="text-xs font-bold text-[#064E3B] hover:underline cursor-pointer">
                  ← লগইনে ফিরে যান
                </button>
              </div>
            </form>
          )}

          {/* RESET PASSWORD */}
          {mode === "reset" && (
            <form onSubmit={handleResetSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">নতুন পাসওয়ার্ড</label>
                <input type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm focus:border-[#064E3B] focus:outline-none" />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">নতুন পাসওয়ার্ড নিশ্চিত করুন</label>
                <input type="password" required minLength={6} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm focus:border-[#064E3B] focus:outline-none" />
              </div>
              <button type="submit" disabled={loading} className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-sm font-bold shadow-md cursor-pointer">
                {loading ? "আপডেট হচ্ছে..." : "নতুন পাসওয়ার্ড সংরক্ষণ করুন"}
              </button>
            </form>
          )}

          {/* BACKUP CODE EMERGENCY LOGIN */}
          {mode === "backup" && (
            <form onSubmit={handleBackupLogin} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">ইমেইল ঠিকানা</label>
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@gmail.com" className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm focus:border-[#064E3B] focus:outline-none" />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">ব্যাকআপ কোড (যেমন: 4821-9034)</label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input required value={backupCode} onChange={(e) => setBackupCode(e.target.value)} placeholder="XXXX-XXXX" className="w-full rounded-xl border border-slate-200 pl-10 pr-4 py-3 text-sm font-mono focus:border-[#064E3B] focus:outline-none" />
                </div>
              </div>
              <button type="submit" disabled={loading} className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-sm font-bold shadow-md cursor-pointer">
                {loading ? "যাচাই হচ্ছে..." : "ব্যাকআপ কোড দিয়ে প্রবেশ করুন →"}
              </button>
              <div className="text-center">
                <button type="button" onClick={() => switchMode("login")} className="text-xs font-bold text-[#064E3B] hover:underline cursor-pointer">
                  ← সাধারণ লগইনে ফিরে যান
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
      </div>
  );
}

export default function AuthPage() {
  return (
    <Suspense fallback={<div className="min-h-[100dvh] bg-[#FAFAF8]" />}>
      <AuthContent />
    </Suspense>
  );
}