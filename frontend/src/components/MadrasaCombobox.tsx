"use client";

import { useEffect, useRef, useState } from "react";
import { Building2, Check, ChevronDown, Loader2, Plus, Search } from "lucide-react";
import { API_BASE } from "@/lib/api";

export interface MadrasaItem {
  id: string;
  code: string;
  teacherInviteCode?: string;
  eiin?: string | null;
  name: string;
  district: string;
  type: string;
}

interface Props {
  codeValue: string;
  onSelect: (code: string, name: string) => void;
  placeholder?: string;
  mode?: "student" | "teacher";
}

export function MadrasaCombobox({
  codeValue,
  onSelect,
  placeholder = "মাদ্রাসার নাম বা EIIN লিখে খুঁজুন...",
  mode = "student",
}: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [list, setList] = useState<MadrasaItem[]>([]);
  const [selectedName, setSelectedName] = useState("");
  const [loading, setLoading] = useState(false);
  const [adding, setAdding] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  const resolveCode = (m: MadrasaItem) =>
    mode === "teacher" ? m.teacherInviteCode || m.code : m.code;

  useEffect(() => {
    function onOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  // Debounced live server-side search from PostgreSQL
  useEffect(() => {
    if (!open) return;
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await fetch(`${API_BASE}/api/madrasas?q=${encodeURIComponent(query.trim())}`);
        const data = await res.json();
        if (Array.isArray(data.madrasas)) setList(data.madrasas);
      } catch {
        setList([]);
      } finally {
        setLoading(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [query, open]);

  async function addCustomMadrasa() {
    const clean = query.trim();
    if (clean.length < 3 || adding) return;
    setAdding(true);
    try {
      const res = await fetch(`${API_BASE}/api/madrasas`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: clean }),
      });
      const data = await res.json();
      if (res.ok && data.madrasa) {
        const m: MadrasaItem = data.madrasa;
        setList((prev) => [m, ...prev]);
        setSelectedName(m.name);
        onSelect(resolveCode(m), m.name);
        setQuery("");
        setOpen(false);
      }
    } finally {
      setAdding(false);
    }
  }

  return (
    <div ref={ref} className="relative w-full">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={`w-full flex items-center justify-between gap-2 rounded-xl border bg-white px-3.5 py-2.5 text-left text-sm transition-all cursor-pointer ${
          open
            ? "border-[#064E3B] ring-2 ring-emerald-500/20 shadow-sm"
            : "border-slate-200 hover:border-emerald-300"
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          <Building2 className="w-4 h-4 shrink-0 text-slate-400" />
          <span className={`truncate ${selectedName || codeValue ? "text-slate-900 font-medium" : "text-slate-400"}`}>
            {selectedName || codeValue || placeholder}
          </span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {codeValue && (
            <span className="hidden sm:inline-block rounded-md bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 text-[10px] font-bold text-[#064E3B]">
              {codeValue}
            </span>
          )}
          <ChevronDown
            className={`w-4 h-4 text-slate-400 transition-transform duration-200 ${
              open ? "rotate-180 text-[#064E3B]" : ""
            }`}
          />
        </div>
      </button>

      {open && (
        <div className="absolute left-0 right-0 mt-1.5 z-50 rounded-2xl border border-emerald-100 bg-white/95 backdrop-blur-xl shadow-[0_20px_50px_-15px_rgba(6,78,59,0.22)] p-2 space-y-1.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="মাদ্রাসার নাম, জেলা বা EIIN লিখুন..."
              autoFocus
              className="w-full rounded-xl border border-slate-200 bg-slate-50 pl-8 pr-8 py-1.5 text-xs text-slate-900 focus:border-[#064E3B] focus:bg-white focus:outline-none"
            />
            {loading && <Loader2 className="w-3.5 h-3.5 text-emerald-600 animate-spin absolute right-2.5 top-1/2 -translate-y-1/2" />}
          </div>

          <div className="max-h-52 overflow-y-auto space-y-0.5">
            {list.map((m) => {
              const targetCode = resolveCode(m);
              const active = targetCode === codeValue;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => {
                    setSelectedName(m.name);
                    onSelect(targetCode, m.name);
                    setOpen(false);
                  }}
                  className={`w-full flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-left transition cursor-pointer ${
                    active ? "bg-emerald-50 text-[#064E3B]" : "hover:bg-slate-50 text-slate-700"
                  }`}
                >
                  <div className="min-w-0">
                    <p className="text-xs font-semibold truncate">{m.name}</p>
                    <p className="text-[10px] text-slate-500">
                      {m.district} • {m.type} • {mode === "teacher" ? `উস্তাদ কোড: ${targetCode}` : m.eiin ? `EIIN: ${m.eiin}` : `কোড: ${targetCode}`}
                    </p>
                  </div>
                  {active && <Check className="w-4 h-4 shrink-0 text-[#064E3B]" />}
                </button>
              );
            })}

            {!loading && list.length === 0 && query.trim().length >= 3 && (
              <button
                type="button"
                onClick={addCustomMadrasa}
                disabled={adding}
                className="w-full flex items-center gap-2 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-[#064E3B] px-3 py-2.5 text-xs font-bold transition cursor-pointer disabled:opacity-60"
              >
                {adding ? <Loader2 className="w-4 h-4 animate-spin shrink-0" /> : <Plus className="w-4 h-4 shrink-0" />}
                <span>“{query.trim()}” নতুন মাদ্রাসা হিসেবে ডেটাবেজে যোগ করুন</span>
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}