"use client";

import { useRef, useState } from "react";
import { ClipboardPaste, Check } from "lucide-react";

interface OtpInput4Props {
  value: string;
  onChange: (val: string) => void;
  disabled?: boolean;
}

export function OtpInput4({ value, onChange, disabled }: OtpInput4Props) {
  const inputsRef = useRef<Array<HTMLInputElement | null>>([]);
  const [pasteMsg, setPasteMsg] = useState<string | null>(null);
  const digits = Array.from({ length: 4 }, (_, i) => value[i] || "");

  function handleChange(index: number, raw: string) {
    const cleaned = raw.replace(/\D/g, "");
    if (cleaned.length > 1) {
      const next = cleaned.slice(0, 4);
      onChange(next);
      inputsRef.current[Math.min(next.length, 3)]?.focus();
      return;
    }
    const arr = [...digits];
    arr[index] = cleaned;
    onChange(arr.join(""));
    if (cleaned && index < 3) {
      inputsRef.current[index + 1]?.focus();
    }
  }

  function handleKeyDown(index: number, e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Backspace" && !digits[index] && index > 0) {
      inputsRef.current[index - 1]?.focus();
    }
  }

  function handlePaste(e: React.ClipboardEvent<HTMLInputElement>) {
    e.preventDefault();
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 4);
    if (pasted) {
      onChange(pasted);
      inputsRef.current[Math.min(pasted.length, 3)]?.focus();
    }
  }

  async function handleOneClickPaste() {
    try {
      const text = await navigator.clipboard.readText();
      const cleaned = text.replace(/\D/g, "").slice(0, 4);
      if (cleaned.length === 4) {
        onChange(cleaned);
        setPasteMsg("কোড বসানো হয়েছে!");
        setTimeout(() => setPasteMsg(null), 2000);
      } else {
        setPasteMsg("ক্লিপবোর্ডে ৪ সংখ্যার কোড পাওয়া যায়নি");
        setTimeout(() => setPasteMsg(null), 2500);
      }
    } catch {
      setPasteMsg("অনুগ্রহ করে বক্সে চেপে ধরে পেস্ট করুন");
      setTimeout(() => setPasteMsg(null), 2500);
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-center gap-3">
        {digits.map((digit, idx) => (
          <input
            key={idx}
            ref={(el) => {
              inputsRef.current[idx] = el;
            }}
            type="text"
            inputMode="numeric"
            autoComplete={idx === 0 ? "one-time-code" : "off"}
            maxLength={4}
            disabled={disabled}
            value={digit}
            onChange={(e) => handleChange(idx, e.target.value)}
            onKeyDown={(e) => handleKeyDown(idx, e)}
            onPaste={handlePaste}
            aria-label={`ডিজিট ${idx + 1}`}
            className="w-14 h-16 rounded-2xl border-2 border-slate-200 bg-white text-center text-2xl font-extrabold text-[#064E3B] focus:border-[#064E3B] focus:ring-4 focus:ring-emerald-500/15 focus:outline-none transition"
          />
        ))}
      </div>

      <div className="flex flex-col items-center gap-1">
        <button
          type="button"
          disabled={disabled}
          onClick={() => void handleOneClickPaste()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 px-3.5 py-1.5 text-xs font-bold text-[#064E3B] transition cursor-pointer"
        >
          {pasteMsg === "কোড বসানো হয়েছে!" ? (
            <Check className="w-3.5 h-3.5 text-emerald-600" />
          ) : (
            <ClipboardPaste className="w-3.5 h-3.5" />
          )}
          {pasteMsg || "কোড পেস্ট করুন"}
        </button>
      </div>
    </div>
  );
}