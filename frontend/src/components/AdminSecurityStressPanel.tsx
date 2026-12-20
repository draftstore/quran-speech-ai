"use client";

import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Gauge,
  Play,
  ShieldAlert,
  ShieldCheck,
  XCircle,
  Zap,
} from "lucide-react";
import { API_BASE } from "@/lib/api";

interface ScanCheck {
  id: string;
  name: string;
  status: "PASS" | "WARN" | "FAIL";
  detail: string;
}

interface ScanResult {
  scannedAt: string;
  durationMs: number;
  score: number;
  checks: ScanCheck[];
}

interface StressResult {
  testedAt: string;
  totalRequests: number;
  succeeded: number;
  failed: number;
  totalDurationMs: number;
  avgMs: number;
  p95Ms: number;
  maxMs: number;
  rps: number;
  memoryMb: number;
  verdict: string;
}

export function AdminSecurityStressPanel({
  dark,
  mode,
}: {
  dark: boolean;
  mode: "security" | "stress";
}) {
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<ScanResult | null>(null);

  const [stressCount, setStressCount] = useState(50);
  const [stressing, setStressing] = useState(false);
  const [stressResult, setStressResult] = useState<StressResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cardCls = dark
    ? "bg-[#111816]/90 border-emerald-900/50 text-slate-100 shadow-lg"
    : "bg-white border-slate-200/80 text-slate-900 shadow-[0_8px_30px_-14px_rgba(6,78,59,0.08)]";
  const subtleCls = dark ? "bg-[#0D1311] border-emerald-900/40" : "bg-[#F8FAF9] border-slate-200/70";
  const mutedText = dark ? "text-slate-400" : "text-slate-500";

  async function runVulnerabilityScan() {
    setError(null);
    setScanning(true);
    try {
      const token = localStorage.getItem("quranai_admin_token");
      const res = await fetch(`${API_BASE}/api/admin/security/scan`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "স্ক্যান ব্যর্থ হয়েছে");
      setScanResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "স্ক্যান চালানো যায়নি");
    } finally {
      setScanning(false);
    }
  }

  async function runStressTest() {
    setError(null);
    setStressing(true);
    try {
      const token = localStorage.getItem("quranai_admin_token");
      const res = await fetch(`${API_BASE}/api/admin/security/stress-test`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ requests: stressCount }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "স্ট্রেস টেস্ট ব্যর্থ হয়েছে");
      setStressResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "স্ট্রেস টেস্ট চালানো যায়নি");
    } finally {
      setStressing(false);
    }
  }

  if (mode === "security") {
    return (
      <section className={`rounded-3xl border p-6 sm:p-8 space-y-6 ${cardCls}`}>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-emerald-500" /> সাইবার সিকিউরিটি ও ভালনারেবিলিটি স্ক্যানার
            </h2>
            <p className={`text-xs mt-1 ${mutedText}`}>
              OWASP হেডার, DDoS রেট-লিমিট, ডেটাবেজ SQLi সুরক্ষা ও সিক্রেট কী-এর দুর্বলতা ১ ক্লিকে পরীক্ষা করুন।
            </p>
          </div>
          <button
            type="button"
            disabled={scanning}
            onClick={() => void runVulnerabilityScan()}
            className="inline-flex items-center gap-2 rounded-2xl bg-[#064E3B] hover:bg-emerald-950 text-white px-5 py-3 text-xs font-bold shadow-md transition disabled:opacity-60 cursor-pointer"
          >
            <Zap className="w-4 h-4 text-amber-300" />
            {scanning ? "স্ক্যান চলছে..." : "পূর্ণ সিকিউরিটি স্ক্যান চালান"}
          </button>
        </div>

        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/40 px-4 py-3 text-xs font-bold text-red-500">
            {error}
          </div>
        )}

        {scanResult && (
          <div className="space-y-4">
            <div className={`rounded-2xl border p-5 flex flex-wrap items-center justify-between gap-4 ${subtleCls}`}>
              <div>
                <p className={`text-xs font-semibold ${mutedText}`}>সামগ্রিক সাইবার সিকিউরিটি স্কোর</p>
                <p className="text-3xl font-bold text-emerald-500 mt-1">{scanResult.score}%</p>
              </div>
              <div className="text-right text-xs">
                <p className={mutedText}>স্ক্যান সময়: {scanResult.durationMs} ms</p>
                <p className="font-bold text-emerald-500 mt-0.5">সকল মডিউল যাচাইকৃত</p>
              </div>
            </div>

            <div className="space-y-2.5">
              {scanResult.checks.map((chk) => (
                <div
                  key={chk.id}
                  className={`rounded-2xl border px-4 py-3.5 flex items-start justify-between gap-4 ${subtleCls}`}
                >
                  <div className="flex items-start gap-3">
                    {chk.status === "PASS" && <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0 mt-0.5" />}
                    {chk.status === "WARN" && <AlertTriangle className="w-5 h-5 text-amber-500 shrink-0 mt-0.5" />}
                    {chk.status === "FAIL" && <XCircle className="w-5 h-5 text-red-500 shrink-0 mt-0.5" />}
                    <div>
                      <p className="text-sm font-bold">{chk.name}</p>
                      <p className={`text-xs mt-0.5 ${mutedText}`}>{chk.detail}</p>
                    </div>
                  </div>
                  <span
                    className={`shrink-0 text-[10px] font-bold px-2.5 py-1 rounded-full ${
                      chk.status === "PASS"
                        ? "bg-emerald-500/15 text-emerald-500"
                        : chk.status === "WARN"
                          ? "bg-amber-500/15 text-amber-500"
                          : "bg-red-500/15 text-red-500"
                    }`}
                  >
                    {chk.status === "PASS" ? "নিরাপদ" : chk.status === "WARN" ? "সতর্কতা" : "ঝুঁকিপূর্ণ"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    );
  }

  return (
    <section className={`rounded-3xl border p-6 sm:p-8 space-y-6 ${cardCls}`}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold flex items-center gap-2">
            <Gauge className="w-5 h-5 text-amber-500" /> ওয়েবসাইট স্ট্রেস টেস্ট ও লোড বেঞ্চমার্ক
          </h2>
          <p className={`text-xs mt-1 ${mutedText}`}>
            একসাথে অনেকগুলো ভার্চুয়াল রিকোয়েস্ট পাঠিয়ে ব্যাকএন্ড সার্ভার ও PostgreSQL ডেটাবেজের সক্ষমতা যাচাই করুন।
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <select
            value={stressCount}
            onChange={(e) => setStressCount(Number(e.target.value))}
            className={`rounded-xl border px-3 py-2.5 text-xs font-bold ${
              dark ? "bg-[#090D0C] border-emerald-900 text-white" : "bg-slate-50 border-slate-200 text-slate-900"
            }`}
          >
            <option value={50}>৫০ কনকারেন্ট রিকোয়েস্ট</option>
            <option value={100}>১০০ কনকারেন্ট রিকোয়েস্ট</option>
            <option value={250}>২৫০ কনকারেন্ট রিকোয়েস্ট (হাই লোড)</option>
          </select>

          <button
            type="button"
            disabled={stressing}
            onClick={() => void runStressTest()}
            className="inline-flex items-center gap-2 rounded-2xl bg-amber-500 hover:bg-amber-600 text-slate-950 px-5 py-2.5 text-xs font-bold shadow-md transition disabled:opacity-60 cursor-pointer"
          >
            <Play className="w-4 h-4" />
            {stressing ? "টেস্ট চলছে..." : "স্ট্রেস টেস্ট শুরু করুন"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-500/10 border border-red-500/40 px-4 py-3 text-xs font-bold text-red-500">
          {error}
        </div>
      )}

      {stressResult && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { icon: Zap, label: "থ্রুপুট (RPS)", val: `${stressResult.rps} req/sec` },
            { icon: Activity, label: "গড় / P95 ল্যাটেন্সি", val: `${stressResult.avgMs}ms / ${stressResult.p95Ms}ms` },
            { icon: ShieldAlert, label: "সফল / ব্যর্থ", val: `${stressResult.succeeded} / ${stressResult.failed}` },
            { icon: Cpu, label: "সার্ভার RAM ব্যবহার", val: `${stressResult.memoryMb} MB` },
          ].map((m) => {
            const Icon = m.icon;
            return (
              <div key={m.label} className={`rounded-2xl border p-5 ${subtleCls}`}>
                <Icon className="w-5 h-5 text-emerald-500 mb-2" />
                <p className={`text-xs ${mutedText}`}>{m.label}</p>
                <p className="text-xl font-bold mt-1">{m.val}</p>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}