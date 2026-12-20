"use client";

import { useEffect, useRef, useState } from "react";
import { Check, CheckCircle2, Eye, EyeOff, Lock, RefreshCw, Sparkles, X } from "lucide-react";

function playSuccessTing() {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    [880, 1318.5].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now + i * 0.08);
      gain.gain.setValueAtTime(0.08, now + i * 0.08);
      gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.08 + 0.22);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + i * 0.08);
      osc.stop(now + i * 0.08 + 0.24);
    });
  } catch {
    // Ignore autoplay restrictions
  }
}

function generateStrongPassword(length = 12): string {
  const upper = "ABCDEFGHJKLMNPQRSTUVWXYZ";
  const lower = "abcdefghijkmnopqrstuvwxyz";
  const nums = "23456789";
  const syms = "@#$%!&*";
  const all = upper + lower + nums + syms;
  const pick = (s: string) => s[Math.floor(Math.random() * s.length)];
  const chars = [pick(upper), pick(lower), pick(nums), pick(syms)];
  while (chars.length < length) chars.push(pick(all));
  return chars.sort(() => Math.random() - 0.5).join("");
}

export function evaluatePassword(pw: string) {
  const hasLen = pw.length >= 8;
  const hasUpper = /[A-Z]/.test(pw);
  const hasNum = /[0-9]/.test(pw);
  const hasSym = /[^A-Za-z0-9]/.test(pw);
  const isStrong = hasLen && hasUpper && hasNum && hasSym;
  return { hasLen, hasUpper, hasNum, hasSym, isStrong };
}

interface Props {
  value: string;
  onChange: (val: string) => void;
  mode: "signin" | "signup";
  confirmValue?: string;
  onConfirmChange?: (val: string) => void;
  onForgotClick?: () => void;
}

export function SmartPasswordInput({ value, onChange, mode, confirmValue = "", onConfirmChange, onForgotClick }: Props) {
  const [showPw, setShowPw] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [customPw, setCustomPw] = useState("");
  const prevStrongRef = useRef(false);
  const confirmRef = useRef<HTMLInputElement>(null);

  const check = evaluatePassword(value);
  const confirmMismatch = mode === "signup" && confirmValue.length > 0 && confirmValue !== value;
  const confirmMatched = mode === "signup" && confirmValue.length > 0 && confirmValue === value;

  useEffect(() => {
    if (mode === "signup" && check.isStrong && !prevStrongRef.current) {
      playSuccessTing();
    }
    prevStrongRef.current = check.isStrong;
  }, [check.isStrong, mode]);

  useEffect(() => {
    if (confirmRef.current) {
      confirmRef.current.setCustomValidity(
        mode === "signup" && confirmValue !== value
          ? "\u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09A6\u09C1\u099F\u09CB \u09AE\u09BF\u09B2\u099B\u09C7 \u09A8\u09BE\u0964"
          : ""
      );
    }
  }, [mode, value, confirmValue]);

  function openGenerator() {
    setSuggestions([generateStrongPassword(12), generateStrongPassword(14), generateStrongPassword(12)]);
    setCustomPw(value);
    setModalOpen(true);
  }

  function applyPassword(pw: string) {
    if (!pw.trim()) return;
    onChange(pw);
    if (onConfirmChange) onConfirmChange(pw);
    setShowPw(true);
    setModalOpen(false);
    playSuccessTing();
  }

  return (
    <div className="space-y-3">
      <div>
        <div className="flex items-center justify-between mb-1.5">
          <label className="block text-xs font-bold text-slate-700">{"\u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1"}</label>
          {mode === "signin" && onForgotClick && (
            <button type="button" onClick={onForgotClick} className="text-[11px] font-bold text-[#064E3B] hover:underline cursor-pointer">
              {"\u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09AD\u09C1\u09B2\u09C7 \u0997\u09C7\u099B\u09C7\u09A8?"}
            </button>
          )}
          {mode === "signup" && !check.isStrong && (
            <button
              type="button"
              onClick={openGenerator}
              className="inline-flex items-center gap-1 text-[11px] font-bold text-[#064E3B] hover:text-emerald-700 transition cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {"\u09B8\u09CD\u099F\u09CD\u09B0\u0982 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09A4\u09C8\u09B0\u09BF \u0995\u09B0\u09C1\u09A8"}
            </button>
          )}
        </div>

        <div className="relative">
          <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type={showPw ? "text" : "password"}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={mode === "signup" ? "\u0995\u09AE\u09AA\u0995\u09CD\u09B7\u09C7 \u09EE \u0985\u0995\u09CD\u09B7\u09B0 (A-Z, 0-9, @#$)" : "\u0986\u09AA\u09A8\u09BE\u09B0 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09B2\u09BF\u0996\u09C1\u09A8"}
            required
            minLength={6}
            className={`w-full rounded-xl border bg-white pl-10 pr-16 py-2.5 text-sm transition focus:outline-none ${
              mode === "signup" && check.isStrong
                ? "border-emerald-500 ring-2 ring-emerald-500/15"
                : "border-slate-200 focus:border-[#064E3B]"
            }`}
          />

          <div className="absolute right-3 top-1/2 -translate-y-1/2 flex items-center gap-1.5">
            {mode === "signup" && check.isStrong && (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 animate-bounce" />
            )}
            <button
              type="button"
              onClick={() => setShowPw((s) => !s)}
              aria-label={showPw ? "Hide password" : "Show password"}
              className="text-slate-400 hover:text-[#064E3B] transition cursor-pointer p-0.5"
            >
              {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {mode === "signup" && value.length > 0 && (
          <div className="mt-2">
            {check.isStrong ? (
              <p className="text-[11px] font-semibold text-emerald-700 flex items-center gap-1">
                <Check className="w-3.5 h-3.5" />
                {"\u09A6\u09BE\u09B0\u09C1\u09A3! \u0986\u09AA\u09A8\u09BE\u09B0 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1\u099F\u09BF \u098F\u0996\u09A8 \u09B8\u09AE\u09CD\u09AA\u09C2\u09B0\u09CD\u09A3 \u09B8\u09CD\u099F\u09CD\u09B0\u0982\u0964"}
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <span className={`px-2 py-0.5 rounded-full ${check.hasLen ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
                  {check.hasLen ? "\u2713" : "\u2022"} {"\u09EE+ \u0985\u0995\u09CD\u09B7\u09B0"}
                </span>
                <span className={`px-2 py-0.5 rounded-full ${check.hasUpper ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
                  {check.hasUpper ? "\u2713" : "\u2022"} {"\u09AC\u09DC \u09B9\u09BE\u09A4\u09C7\u09B0 \u0985\u0995\u09CD\u09B7\u09B0 (A-Z)"}
                </span>
                <span className={`px-2 py-0.5 rounded-full ${check.hasNum ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
                  {check.hasNum ? "\u2713" : "\u2022"} {"\u09B8\u0982\u0996\u09CD\u09AF\u09BE (0-9)"}
                </span>
                <span className={`px-2 py-0.5 rounded-full ${check.hasSym ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
                  {check.hasSym ? "\u2713" : "\u2022"} {"\u09B8\u09CD\u09AA\u09C7\u09B6\u09BE\u09B2 \u099A\u09BF\u09B9\u09CD\u09A8 (@#$)"}
                </span>
              </div>
            )}
          </div>
        )}
      </div>

      {mode === "signup" && onConfirmChange && (
        <div>
          <label className="block text-xs font-bold text-slate-700 mb-1.5">{"\u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u0986\u09AC\u09BE\u09B0 \u09B2\u09BF\u0996\u09C1\u09A8"}</label>
          <div className="relative">
            <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              ref={confirmRef}
              type={showConfirm ? "text" : "password"}
              value={confirmValue}
              onChange={(e) => onConfirmChange(e.target.value)}
              placeholder={"\u0989\u09AA\u09B0\u09C7\u09B0 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1\u099F\u09BF \u09AA\u09C1\u09A8\u09B0\u09BE\u09DF \u09B2\u09BF\u0996\u09C1\u09A8"}
              required
              className={`w-full rounded-xl border bg-white pl-10 pr-16 py-2.5 text-sm transition focus:outline-none ${
                confirmMismatch
                  ? "border-rose-400 ring-2 ring-rose-500/15"
                  : confirmMatched
                  ? "border-emerald-500 ring-2 ring-emerald-500/15"
                  : "border-slate-200 focus:border-[#064E3B]"
              }`}
            />
            <div className="absolute right-3 top-1/2 -translate-y-1/2 flex items-center gap-1.5">
              {confirmMatched && <CheckCircle2 className="w-4 h-4 text-emerald-600" />}
              <button
                type="button"
                onClick={() => setShowConfirm((s) => !s)}
                aria-label={showConfirm ? "Hide confirm password" : "Show confirm password"}
                className="text-slate-400 hover:text-[#064E3B] transition cursor-pointer p-0.5"
              >
                {showConfirm ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>
          {confirmMismatch && (
            <p className="mt-1 text-[11px] font-medium text-rose-600">
              {"\u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09A6\u09C1\u099F\u09CB \u09AE\u09BF\u09B2\u099B\u09C7 \u09A8\u09BE\u2014\u0986\u09AC\u09BE\u09B0 \u099A\u09C7\u0995 \u0995\u09B0\u09C1\u09A8\u0964"}
            </p>
          )}
          {confirmMatched && (
            <p className="mt-1 text-[11px] font-medium text-emerald-700">
              {"\u2713 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09AE\u09BF\u09B2\u09C7 \u0997\u09C7\u099B\u09C7!"}
            </p>
          )}
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl border border-emerald-100 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-[#064E3B]" />
                <h3 className="text-sm font-bold text-slate-900">{"\u09B8\u09CD\u099F\u09CD\u09B0\u0982 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09A8\u09BF\u09B0\u09CD\u09AC\u09BE\u099A\u09A8 \u0995\u09B0\u09C1\u09A8"}</h3>
              </div>
              <button type="button" onClick={() => setModalOpen(false)} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-500">{"\u09AF\u09C7\u0995\u09CB\u09A8\u09CB \u098F\u0995\u099F\u09BF\u09A4\u09C7 \u0995\u09CD\u09B2\u09BF\u0995 \u0995\u09B0\u09B2\u09C7\u0987 \u09AB\u09B0\u09CD\u09AE\u09C7 \u09AC\u09B8\u09C7 \u09AF\u09BE\u09AC\u09C7:"}</span>
                <button
                  type="button"
                  onClick={() => setSuggestions([generateStrongPassword(12), generateStrongPassword(14), generateStrongPassword(12)])}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#064E3B] hover:underline cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> {"\u09A8\u09A4\u09C1\u09A8 \u09B8\u09BE\u099C\u09C7\u09B6\u09A8"}
                </button>
              </div>
              {suggestions.map((pw, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => applyPassword(pw)}
                  className="w-full flex items-center justify-between rounded-xl border border-slate-200 hover:border-emerald-400 hover:bg-emerald-50/70 px-3.5 py-2.5 text-left transition cursor-pointer"
                >
                  <span className="font-mono text-sm font-semibold text-slate-800">{pw}</span>
                  <span className="text-[11px] font-semibold text-[#064E3B]">{"\u09AC\u09CD\u09AF\u09AC\u09B9\u09BE\u09B0 \u0995\u09B0\u09C1\u09A8 \u2192"}</span>
                </button>
              ))}
            </div>

            <div className="pt-2 border-t border-slate-100 space-y-2">
              <label className="block text-xs font-semibold text-slate-700">{"\u0985\u09A5\u09AC\u09BE \u09A8\u09BF\u099C\u09C7\u09B0 \u09AA\u099B\u09A8\u09CD\u09A6\u09C7\u09B0 \u09AA\u09BE\u09B8\u0993\u09DF\u09BE\u09B0\u09CD\u09A1 \u09B2\u09BF\u0996\u09C7 \u098F\u09A8\u09CD\u099F\u09BE\u09B0 \u09A6\u09BF\u09A8:"}</label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={customPw}
                  onChange={(e) => setCustomPw(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); applyPassword(customPw); } }}
                  placeholder={"\u09AF\u09C7\u09AE\u09A8: Quran@2026!"}
                  className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#064E3B] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => applyPassword(customPw)}
                  className="rounded-xl bg-[#064E3B] hover:bg-emerald-900 text-white px-4 py-2 text-xs font-semibold transition cursor-pointer"
                >
                  {"\u09AC\u09B8\u09BE\u09A8"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}