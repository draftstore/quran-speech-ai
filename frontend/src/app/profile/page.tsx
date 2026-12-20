"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Camera,
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  Lock,
  LogOut,
  Mail,
  ShieldCheck,
  User,
  X,
} from "lucide-react";
import { API_BASE } from "@/lib/api";

export default function UserProfilePage() {
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [loading, setLoading] = useState(true);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [backupRemaining, setBackupRemaining] = useState(0);

  // Profile Save State
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMsg, setProfileMsg] = useState<string | null>(null);
  const [profileErr, setProfileErr] = useState<string | null>(null);

  // Password Change State
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [savingPass, setSavingPass] = useState(false);
  const [passMsg, setPassMsg] = useState<string | null>(null);
  const [passErr, setPassErr] = useState<string | null>(null);

  // Backup Codes Popup State
  const [generatingCodes, setGeneratingCodes] = useState(false);
  const [generatedCodes, setGeneratedCodes] = useState<string[] | null>(null);
  const [copiedAll, setCopiedAll] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem("quranai_user_token");
    if (!token) {
      router.replace("/auth");
      return;
    }

    fetch(`${API_BASE}/api/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((data) => {
        setFullName(data.user.fullName || "");
        setEmail(data.user.email || "");
        setAvatarUrl(data.user.avatarUrl || "");
        setBackupRemaining(data.user.backupCodesRemaining || 0);
        localStorage.setItem("quranai_user_name", data.user.fullName || "");
        localStorage.setItem("quranai_user_avatar", data.user.avatarUrl || "");
      })
      .catch(() => {
        localStorage.removeItem("quranai_user_token");
        router.replace("/auth");
      })
      .finally(() => setLoading(false));
  }, [router]);

  function handleAvatarPick(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 500 * 1024) {
      setProfileErr("ছবির সাইজ ৫০০ KB-এর কম হতে হবে।");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") setAvatarUrl(reader.result);
    };
    reader.readAsDataURL(file);
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setProfileErr(null);
    setProfileMsg(null);
    setSavingProfile(true);
    try {
      const token = localStorage.getItem("quranai_user_token");
      const res = await fetch(`${API_BASE}/api/auth/profile`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ fullName, email, avatarUrl }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "আপডেট করা যায়নি।");

      localStorage.setItem("quranai_user_name", data.user.fullName);
      localStorage.setItem("quranai_user_email", data.user.email);
      localStorage.setItem("quranai_user_avatar", data.user.avatarUrl || "");
      window.dispatchEvent(new Event("quranai-auth-changed"));
      setProfileMsg(data.message);
    } catch (err) {
      setProfileErr(err instanceof Error ? err.message : "ত্রুটি হয়েছে।");
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPassErr(null);
    setPassMsg(null);
    if (newPassword !== confirmPassword) {
      setPassErr("নতুন পাসওয়ার্ড দুটি মেলেনি।");
      return;
    }
    setSavingPass(true);
    try {
      const token = localStorage.getItem("quranai_user_token");
      const res = await fetch(`${API_BASE}/api/auth/change-password`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ currentPassword, newPassword }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "পাসওয়ার্ড পরিবর্তন করা যায়নি।");

      setPassMsg(data.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setPassErr(err instanceof Error ? err.message : "ত্রুটি হয়েছে।");
    } finally {
      setSavingPass(false);
    }
  }

  async function handleGenerateBackupCodes() {
    setGeneratingCodes(true);
    try {
      const token = localStorage.getItem("quranai_user_token");
      const res = await fetch(`${API_BASE}/api/auth/backup-codes/generate`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "কোড তৈরি করা যায়নি।");

      setGeneratedCodes(data.codes);
      setBackupRemaining(data.remaining);
      setCopiedAll(false);
    } catch {
      setProfileErr("ব্যাকআপ কোড তৈরি করা যায়নি।");
    } finally {
      setGeneratingCodes(false);
    }
  }

  async function handleCopyBackupCodes() {
    if (!generatedCodes) return;
    await navigator.clipboard.writeText(generatedCodes.join("\n"));
    setCopiedAll(true);
    setTimeout(() => setCopiedAll(false), 2500);
  }

  function handleLogout() {
    localStorage.removeItem("quranai_user_token");
    localStorage.removeItem("quranai_user_email");
    localStorage.removeItem("quranai_user_name");
    localStorage.removeItem("quranai_user_avatar");
    window.dispatchEvent(new Event("quranai-auth-changed"));
    router.push("/");
  }

  if (loading) {
    return (
      <div className="min-h-[70vh] flex items-center justify-center bg-[#FAFAF8] text-sm font-semibold text-slate-500">
        প্রোফাইল লোড হচ্ছে...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FAFAF8] py-10 px-4 sm:px-6 text-slate-900">
      <div className="max-w-2xl mx-auto space-y-6">
        {/* Top Header */}
        <div className="flex items-center justify-between">
          <div>
            <Link href="/studio" className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-500 hover:text-[#064E3B] mb-2">
              <ArrowLeft className="w-3.5 h-3.5" /> স্টুডিওতে ফিরুন
            </Link>
            <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">অ্যাকাউন্ট ও প্রোফাইল</h1>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-red-50 hover:bg-red-100 px-3.5 py-2 text-xs font-bold text-red-700 transition cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" /> লগআউট
          </button>
        </div>

        {/* SECTION 1: PROFILE DETAILS & AVATAR */}
        <section className="bg-white rounded-3xl border border-slate-200/80 shadow-[0_12px_36px_-18px_rgba(6,78,59,0.1)] p-6 sm:p-8 space-y-6">
          <div className="flex items-center gap-5">
            <div className="relative group">
              <div className="w-20 h-20 rounded-2xl bg-emerald-50 border-2 border-[#064E3B]/20 overflow-hidden flex items-center justify-center text-2xl font-extrabold text-[#064E3B]">
                {avatarUrl ? (
                  <img src={avatarUrl} alt={fullName} className="w-full h-full object-cover" />
                ) : (
                  (fullName?.[0] || "U").toUpperCase()
                )}
              </div>
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                className="absolute -bottom-2 -right-2 w-8 h-8 rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white flex items-center justify-center shadow-md transition cursor-pointer"
                title="ছবি পরিবর্তন করুন"
              >
                <Camera className="w-4 h-4" />
              </button>
              <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={handleAvatarPick} />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">{fullName || "ব্যবহারকারী"}</h2>
              <p className="text-xs text-slate-500">{email}</p>
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                className="mt-1.5 text-xs font-bold text-[#064E3B] hover:underline cursor-pointer"
              >
                নতুন ছবি আপলোড করুন (সর্বোচ্চ ৫০০ KB)
              </button>
            </div>
          </div>

          {profileErr && <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-xs font-bold text-red-700">{profileErr}</div>}
          {profileMsg && (
            <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs font-bold text-emerald-800 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" /> {profileMsg}
            </div>
          )}

          <form onSubmit={handleSaveProfile} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">পূর্ণ নাম</label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-4 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">ইমেইল ঠিকানা</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-4 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={savingProfile}
                className="rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white px-6 py-2.5 text-xs font-bold shadow-sm transition disabled:opacity-60 cursor-pointer"
              >
                {savingProfile ? "সংরক্ষণ হচ্ছে..." : "পরিবর্তন সংরক্ষণ করুন"}
              </button>
            </div>
          </form>
        </section>

        {/* SECTION 2: BACKUP CODES (LIKE GMAIL) */}
        <section className="bg-white rounded-3xl border border-slate-200/80 shadow-[0_12px_36px_-18px_rgba(6,78,59,0.1)] p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#064E3B]" /> ব্যাকআপ কোড (জরুরি প্রবেশ)
            </h2>
            <p className="text-xs text-slate-500">
              ইমেইলে ঢুকতে না পারলে এই এককালীন কোড দিয়ে নিরাপদে অ্যাকাউন্টে প্রবেশ করতে পারবেন।
            </p>
            <p className="text-xs font-bold text-[#064E3B] pt-1">
              সক্রিয় ব্যাকআপ কোড: {backupRemaining}টি
            </p>
          </div>
          <button
            type="button"
            disabled={generatingCodes}
            onClick={() => void handleGenerateBackupCodes()}
            className="shrink-0 rounded-xl border border-[#064E3B] bg-emerald-50 hover:bg-[#064E3B] text-[#064E3B] hover:text-white px-4 py-2.5 text-xs font-bold transition cursor-pointer"
          >
            {generatingCodes ? "তৈরি হচ্ছে..." : "ব্যাকআপ কোড তৈরি করুন"}
          </button>
        </section>

        {/* SECTION 3: SEPARATE PASSWORD CHANGE SECTION */}
        <section className="bg-white rounded-3xl border border-slate-200/80 shadow-[0_12px_36px_-18px_rgba(6,78,59,0.1)] p-6 sm:p-8 space-y-5">
          <div>
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-[#064E3B]" /> পাসওয়ার্ড পরিবর্তন
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">আপনার অ্যাকাউন্ট নিরাপদ রাখতে শক্তিশালী পাসওয়ার্ড ব্যবহার করুন।</p>
          </div>

          {passErr && <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-xs font-bold text-red-700">{passErr}</div>}
          {passMsg && (
            <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs font-bold text-emerald-800 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" /> {passMsg}
            </div>
          )}

          <form onSubmit={handleChangePassword} className="space-y-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5">বর্তমান পাসওয়ার্ড</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-xl border border-slate-200 pl-10 pr-4 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">নতুন পাসওয়ার্ড</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="কমপক্ষে ৬ অক্ষর"
                  className="w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">নতুন পাসওয়ার্ড নিশ্চিত করুন</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="পুনরায় লিখুন"
                  className="w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={savingPass}
                className="rounded-xl bg-slate-900 hover:bg-slate-800 text-white px-6 py-2.5 text-xs font-bold shadow-sm transition disabled:opacity-60 cursor-pointer"
              >
                {savingPass ? "আপডেট হচ্ছে..." : "পাসওয়ার্ড আপডেট করুন"}
              </button>
            </div>
          </form>
        </section>
      </div>

      {/* BACKUP CODES POPUP MODAL */}
      {generatedCodes && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-white rounded-3xl border border-slate-200 shadow-2xl p-6 sm:p-7 space-y-5">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-lg font-extrabold text-slate-900">আপনার ব্যাকআপ কোডসমূহ</h3>
                <p className="text-xs text-slate-500 mt-1">
                  এই কোডগুলো নিরাপদ জায়গায় সংরক্ষণ করুন। উইন্ডোটি বন্ধ করলে এগুলো আর দেখা যাবে না।
                </p>
              </div>
              <button
                type="button"
                onClick={() => setGeneratedCodes(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2.5 bg-[#F8FAF9] border border-slate-200 rounded-2xl p-4">
              {generatedCodes.map((code) => (
                <div
                  key={code}
                  className="rounded-xl bg-white border border-slate-200/80 py-2 text-center font-mono text-sm font-bold text-[#064E3B] tracking-wider"
                >
                  {code}
                </div>
              ))}
            </div>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => void handleCopyBackupCodes()}
                className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-xs font-bold shadow-md transition cursor-pointer"
              >
                {copiedAll ? <Check className="w-4 h-4 text-amber-300" /> : <Copy className="w-4 h-4" />}
                {copiedAll ? "সব কোড কপি হয়েছে!" : "সব কোড কপি করুন"}
              </button>
              <button
                type="button"
                onClick={() => setGeneratedCodes(null)}
                className="rounded-xl border border-slate-200 hover:bg-slate-50 px-4 py-3 text-xs font-bold text-slate-700 cursor-pointer"
              >
                বন্ধ করুন
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}