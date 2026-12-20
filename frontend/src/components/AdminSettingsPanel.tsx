"use client";

import { Check, Image as ImageIcon, KeyRound, ShieldCheck, Type, User } from "lucide-react";
import { BENGALI_FONTS } from "@/lib/cms";

interface AdminSettingsPanelProps {
  dark: boolean;
  activeFont: string;
  onSelectFont: (fontId: string) => void;
  profileName: string;
  setProfileName: (v: string) => void;
  profileAvatar: string;
  setProfileAvatar: (v: string) => void;
  currentPassword: string;
  setCurrentPassword: (v: string) => void;
  newPassword: string;
  setNewPassword: (v: string) => void;
  onUpdateProfile: (e: React.FormEvent) => void;
  onChangePassword: (e: React.FormEvent) => void;
}

export function AdminSettingsPanel({
  dark,
  activeFont,
  onSelectFont,
  profileName,
  setProfileName,
  profileAvatar,
  setProfileAvatar,
  currentPassword,
  setCurrentPassword,
  newPassword,
  setNewPassword,
  onUpdateProfile,
  onChangePassword,
}: AdminSettingsPanelProps) {
  const cardCls = dark
    ? "bg-[#111816]/90 border-emerald-900/50 text-slate-100 shadow-lg"
    : "bg-white border-slate-200/80 text-slate-900 shadow-[0_8px_30px_-14px_rgba(6,78,59,0.08)]";
  const subtleCls = dark ? "bg-[#0D1311] border-emerald-900/40" : "bg-[#F8FAF9] border-slate-200/70";
  const mutedText = dark ? "text-slate-400" : "text-slate-500";
  const inputCls = dark
    ? "bg-[#090D0C] border-emerald-900/70 text-white placeholder:text-slate-500 focus:border-emerald-500"
    : "bg-white border-slate-200 text-slate-900 placeholder:text-slate-400 focus:border-[#064E3B]";

  return (
    <div className="space-y-6">
      {/* ১. ওয়েবসাইট বাংলা ফন্ট সুইচার */}
      <section className={`rounded-3xl border p-6 sm:p-8 space-y-5 ${cardCls}`}>
        <div>
          <h2 className="text-lg font-bold flex items-center gap-2">
            <Type className="w-5 h-5 text-emerald-500" /> ওয়েবসাইট বাংলা ফন্ট সুইচার
          </h2>
          <p className={`text-xs mt-1 ${mutedText}`}>
            এক ক্লিকে পুরো ওয়েবসাইটের বাংলা ফন্ট পরিবর্তন করুন — তাৎক্ষণিকভাবে সব পেজে প্রয়োগ ও ব্যাকএন্ডে সেভ হবে।
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {BENGALI_FONTS.map((f) => {
            const selected = activeFont === f.id;
            return (
              <button
                key={f.id}
                type="button"
                onClick={() => onSelectFont(f.id)}
                className={`text-left rounded-2xl border p-5 transition cursor-pointer ${
                  selected
                    ? "bg-[#064E3B] text-white border-[#064E3B] shadow-lg"
                    : `${subtleCls} hover:border-emerald-600/50`
                }`}
              >
                <div className="flex items-center justify-between mb-3">
                  <span
                    className={`text-[10px] font-bold px-2.5 py-1 rounded-full ${
                      selected ? "bg-white/15 text-amber-300" : "bg-emerald-500/10 text-emerald-600"
                    }`}
                  >
                    {f.badge}
                  </span>
                  {selected && <Check className="w-4 h-4 text-amber-300" />}
                </div>
                <p className="text-base font-bold">{f.name}</p>
                <p className={`text-xs mt-2 ${selected ? "text-emerald-100" : mutedText}`}>
                  বিসমিল্লাহির রাহমানির রাহীম — শুদ্ধ কুরআন তিলাওয়াত।
                </p>
              </button>
            );
          })}
        </div>
      </section>

      {/* ২. অ্যাডমিন প্রোফাইল, ছবি ও পাসওয়ার্ড পরিবর্তন */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Profile & Avatar Form */}
        <form onSubmit={onUpdateProfile} className={`rounded-3xl border p-6 sm:p-7 space-y-5 ${cardCls}`}>
          <div className="flex items-center gap-3">
            {profileAvatar ? (
              <img
                src={profileAvatar}
                alt="Admin Avatar"
                className="w-12 h-12 rounded-2xl object-cover border border-emerald-500/40"
              />
            ) : (
              <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-[#064E3B] to-amber-500 text-white font-bold text-lg flex items-center justify-center">
                {profileName?.charAt(0) || "অ"}
              </div>
            )}
            <div>
              <h3 className="text-base font-bold">অ্যাডমিন প্রোফাইল ও ছবি</h3>
              <p className={`text-xs ${mutedText}`}>আপনার নাম ও প্রোফাইল ছবি আপডেট করুন</p>
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <label className={`block text-xs font-bold mb-1.5 ${mutedText}`}>পূর্ণ নাম</label>
              <div className="relative">
                <User className={`w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 ${mutedText}`} />
                <input
                  required
                  value={profileName}
                  onChange={(e) => setProfileName(e.target.value)}
                  placeholder="আপনার নাম লিখুন"
                  className={`w-full rounded-xl border pl-10 pr-4 py-2.5 text-sm focus:outline-none transition ${inputCls}`}
                />
              </div>
            </div>

            <div>
              <label className={`block text-xs font-bold mb-1.5 ${mutedText}`}>প্রোফাইল ছবির লিংক (URL)</label>
              <div className="relative">
                <ImageIcon className={`w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 ${mutedText}`} />
                <input
                  value={profileAvatar}
                  onChange={(e) => setProfileAvatar(e.target.value)}
                  placeholder="https://example.com/avatar.jpg"
                  className={`w-full rounded-xl border pl-10 pr-4 py-2.5 text-sm focus:outline-none transition ${inputCls}`}
                />
              </div>
            </div>
          </div>

          <button
            type="submit"
            className="w-full rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white py-3 text-xs font-bold shadow-md transition cursor-pointer"
          >
            প্রোফাইল সংরক্ষণ করুন
          </button>
        </form>

        {/* Password Change Form */}
        <form onSubmit={onChangePassword} className={`rounded-3xl border p-6 sm:p-7 space-y-5 ${cardCls}`}>
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-amber-500/15 border border-amber-500/30 text-amber-500 flex items-center justify-center">
              <KeyRound className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-base font-bold">পাসওয়ার্ড পরিবর্তন করুন</h3>
              <p className={`text-xs ${mutedText}`}>অ্যাকাউন্টের নিরাপত্তায় শক্তিশালী পাসওয়ার্ড ব্যবহার করুন</p>
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <label className={`block text-xs font-bold mb-1.5 ${mutedText}`}>বর্তমান পাসওয়ার্ড</label>
              <input
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="বর্তমান পাসওয়ার্ড লিখুন"
                className={`w-full rounded-xl border px-4 py-2.5 text-sm focus:outline-none transition ${inputCls}`}
              />
            </div>

            <div>
              <label className={`block text-xs font-bold mb-1.5 ${mutedText}`}>
                নতুন পাসওয়ার্ড (কমপক্ষে ১০ অক্ষর)
              </label>
              <input
                type="password"
                required
                minLength={10}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="নতুন শক্তিশালী পাসওয়ার্ড লিখুন"
                className={`w-full rounded-xl border px-4 py-2.5 text-sm focus:outline-none transition ${inputCls}`}
              />
            </div>
          </div>

          <button
            type="submit"
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-slate-950 py-3 text-xs font-bold shadow-md transition cursor-pointer"
          >
            <ShieldCheck className="w-4 h-4" /> পাসওয়ার্ড আপডেট করুন
          </button>
        </form>
      </div>
    </div>
  );
}