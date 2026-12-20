"use client";

import { useEffect, useState } from "react";
import { Loader2, Plus, Trash2, Database } from "lucide-react";
import { API_BASE } from "@/lib/api";

interface SystemOption {
  id: string;
  category: string;
  value: string;
  label: string;
  sortOrder?: number;
}

const CATEGORIES = [
  { key: "MADRASA_DEPARTMENT", title: "মাদ্রাসা বিভাগ (সাইন-আপ ড্রপডাউন)", placeholder: "যেমন: হিফজুল কুরআন" },
  { key: "USTAD_QUALIFICATION", title: "উস্তাদের যোগ্যতা (সাইন-আপ ড্রপডাউন)", placeholder: "যেমন: দাওরায়ে হাদীস (তাকমীল)" },
  { key: "LEARNER_CATEGORY", title: "শিক্ষার্থী ক্যাটাগরি (সাইন-আপ ড্রপডাউন)", placeholder: "যেমন: সফটওয়্যার / আইটি পেশাজীবী" },
] as const;

export function SystemOptionsManager() {
  const [activeCat, setActiveCat] = useState<string>(CATEGORIES[0].key);
  const [options, setOptions] = useState<SystemOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [label, setLabel] = useState("");
  const [status, setStatus] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const getToken = () =>
    typeof window !== "undefined"
      ? localStorage.getItem("quranai_admin_token") || localStorage.getItem("token")
      : null;

  async function fetchOptions(category: string) {
    setLoading(true);
    setStatus(null);
    try {
      const res = await fetch(`${API_BASE}/api/options?category=${encodeURIComponent(category)}`, {
        cache: "no-store",
      });
      const data = await res.json();
      setOptions(Array.isArray(data?.options) ? data.options : []);
    } catch {
      setOptions([]);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchOptions(activeCat);
  }, [activeCat]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    const clean = label.trim();
    if (!clean || saving) return;

    const token = getToken();
    if (!token) {
      setStatus({ type: "err", msg: "অ্যাডমিন টোকেন পাওয়া যায়নি। আবার লগইন করুন।" });
      return;
    }

    setSaving(true);
    setStatus(null);
    try {
      const res = await fetch(`${API_BASE}/api/options`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          category: activeCat,
          value: clean,
          label: clean,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setStatus({ type: "err", msg: data?.error || "অপশন যোগ করা যায়নি।" });
      } else {
        setLabel("");
        setStatus({ type: "ok", msg: "নতুন অপশন ডেটাবেজে সংরক্ষিত হয়েছে।" });
        await fetchOptions(activeCat);
      }
    } catch {
      setStatus({ type: "err", msg: "সার্ভারের সাথে সংযোগ ব্যর্থ হয়েছে।" });
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    const token = getToken();
    if (!token) return;
    setStatus(null);
    try {
      const res = await fetch(`${API_BASE}/api/options/${encodeURIComponent(id)}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        setOptions((prev) => prev.filter((item) => item.id !== id));
        setStatus({ type: "ok", msg: "অপশনটি ডিলিট করা হয়েছে।" });
      } else {
        const data = await res.json().catch(() => ({}));
        setStatus({ type: "err", msg: data?.error || "ডিলিট করা যায়নি।" });
      }
    } catch {
      setStatus({ type: "err", msg: "সার্ভার এরর।" });
    }
  }

  const currentMeta = CATEGORIES.find((c) => c.key === activeCat) || CATEGORIES[0];

  return (
    <div className="rounded-3xl border border-slate-200/80 bg-white/90 dark:bg-slate-900/80 dark:border-slate-800 p-6 space-y-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-emerald-50 text-[#064E3B] dark:bg-emerald-950/60 dark:text-emerald-300">
            <Database className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              ডাইনামিক সিস্টেম অপশন (PostgreSQL)
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              এখান থেকে যেকোনো বিভাগ বা যোগ্যতা যোগ/ডিলিট করলে সাথে সাথে /auth সাইন-আপ ফর্মে আপডেট হবে।
            </p>
          </div>
        </div>

        <div className="flex gap-2">
          {CATEGORIES.map((cat) => (
            <button
              key={cat.key}
              type="button"
              onClick={() => setActiveCat(cat.key)}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer ${
                activeCat === cat.key
                  ? "bg-[#064E3B] text-white shadow-sm"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              {cat.key === "MADRASA_DEPARTMENT" ? "মাদ্রাসা বিভাগ" : cat.key === "USTAD_QUALIFICATION" ? "উস্তাদের যোগ্যতা" : "শিক্ষার্থী ক্যাটাগরি"}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleAdd} className="flex flex-col sm:flex-row gap-2.5">
        <input
          type="text"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          placeholder={currentMeta.placeholder}
          className="flex-1 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3.5 py-2.5 text-sm text-slate-900 dark:text-white focus:border-[#064E3B] focus:bg-white focus:outline-none"
        />
        <button
          type="submit"
          disabled={saving || !label.trim()}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#064E3B] hover:bg-emerald-900 text-white px-5 py-2.5 text-sm font-semibold transition cursor-pointer disabled:opacity-50"
        >
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
          <span>যোগ করুন</span>
        </button>
      </form>

      {status && (
        <p
          className={`text-xs font-medium px-3 py-2 rounded-xl ${
            status.type === "ok"
              ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
              : "bg-rose-50 text-rose-700 border border-rose-200"
          }`}
        >
          {status.msg}
        </p>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-8 text-slate-400">
          <Loader2 className="w-5 h-5 animate-spin" />
        </div>
      ) : options.length === 0 ? (
        <p className="text-xs text-slate-500 text-center py-6">কোনো অপশন পাওয়া যায়নি।</p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {options.map((opt) => (
            <div
              key={opt.id}
              className="flex items-center justify-between gap-2 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 px-3.5 py-2.5"
            >
              <span className="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">
                {opt.label}
              </span>
              <button
                type="button"
                onClick={() => handleDelete(opt.id)}
                title="ডিলিট করুন"
                className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 transition cursor-pointer shrink-0"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}