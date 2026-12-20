"use client";

import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface SelectOption {
  value: string;
  label: string;
  desc?: string;
}

interface Props {
  value: string;
  onChange: (val: string) => void;
  options: SelectOption[];
  placeholder?: string;
}

export function AnimatedSelect({ value, onChange, options, placeholder = "নির্বাচন করুন" }: Props) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const selected = options.find((o) => o.value === value);

  useEffect(() => {
    function onOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  return (
    <div ref={ref} className="relative w-full">
      <button
        type="button" role="combobox" aria-haspopup="listbox"
        onClick={() => setOpen((o) => !o)}
        className={`w-full flex items-center justify-between gap-2 rounded-xl border bg-white px-3.5 py-2.5 text-left text-sm transition-all cursor-pointer ${
          open
            ? "border-[#064E3B] ring-2 ring-emerald-500/20 shadow-sm"
            : "border-slate-200 hover:border-emerald-400 hover:bg-emerald-50/40"
        }`}
      >
        <span className={`truncate ${selected ? "text-slate-900 font-medium" : "text-slate-400"}`}>
          {selected ? selected.label : placeholder}
        </span>
        <ChevronDown
          className={`w-4 h-4 shrink-0 text-slate-400 transition-transform duration-200 ${
            open ? "rotate-180 text-[#064E3B]" : ""
          }`}
        />
      </button>

      {open && (
        <div className="absolute left-0 right-0 mt-1.5 z-50 rounded-2xl border border-emerald-100 bg-white/95 backdrop-blur-xl shadow-[0_20px_50px_-15px_rgba(6,78,59,0.22)] p-1.5 max-h-60 overflow-y-auto">
          {options.length === 0 ? (
            <div className="px-3 py-3 text-center text-xs text-slate-400">লোড হচ্ছে...</div>
          ) : (
            options.map((opt) => {
              const active = opt.value === value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    onChange(opt.value);
                    setOpen(false);
                  }}
                  className={`w-full flex items-start justify-between gap-2 rounded-xl px-3 py-2 text-left transition cursor-pointer ${
                    active ? "bg-emerald-100/80 text-[#064E3B]" : "text-slate-700 hover:bg-emerald-50/70 hover:text-[#064E3B]"
                  }`}
                >
                  <div className="min-w-0">
                    <p className="text-xs sm:text-[13px] font-semibold truncate">{opt.label}</p>
                    {opt.desc && <p className="text-[11px] text-slate-500 truncate">{opt.desc}</p>}
                  </div>
                  {active && <Check className="w-4 h-4 shrink-0 text-[#064E3B] mt-0.5" />}
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}