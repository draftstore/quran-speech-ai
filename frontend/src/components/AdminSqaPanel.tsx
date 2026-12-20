"use client";

import { useEffect, useState } from "react";
import { Shield, ShieldOff, Play, FileDown, CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { API_BASE } from "@/lib/api";

type TestRow = {
  title: string;
  project: string;
  status: string;
  durationMs: number;
  error?: string;
};

type SqaReport = {
  success: boolean;
  timestamp: string;
  passed: number;
  failed: number;
  total: number;
  rows: TestRow[];
};

function flattenPlaywrightJson(data: any): SqaReport {
  const rows: TestRow[] = [];
  function walk(suite: any) {
    if (!suite) return;
    for (const spec of suite.specs || []) {
      for (const t of spec.tests || []) {
        const res = (t.results || [])[0] || {};
        rows.push({
          title: spec.title || "Test",
          project: t.projectName || "Default",
          status: res.status || t.status || "unknown",
          durationMs: res.duration || 0,
          error: res.error?.message,
        });
      }
    }
    for (const child of suite.suites || []) walk(child);
  }
  for (const s of data?.results?.suites || []) walk(s);
  const passed = rows.filter((r) => r.status === "passed").length;
  const failed = rows.length - passed;
  return {
    success: Boolean(data?.success) && failed === 0,
    timestamp: data?.timestamp || new Date().toISOString(),
    passed,
    failed,
    total: rows.length,
    rows,
  };
}

export function AdminSqaPanel() {
  const [ddosOn, setDdosOn] = useState(true);
  const [toggling, setToggling] = useState(false);
  const [running, setRunning] = useState(false);
  const [report, setReport] = useState<SqaReport | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/sqa/status`)
      .then((r) => r.json())
      .then((d) => {
        if (typeof d.ddosProtectionEnabled === "boolean") setDdosOn(d.ddosProtectionEnabled);
      })
      .catch(() => {});
  }, []);

  async function toggleDdos() {
    setToggling(true);
    setMessage(null);
    try {
      const next = !ddosOn;
      const res = await fetch(`${API_BASE}/api/sqa/toggle-ddos`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(typeof window !== "undefined" && (localStorage.getItem("quranai_admin_token") || localStorage.getItem("token"))
            ? { Authorization: `Bearer ${localStorage.getItem("quranai_admin_token") || localStorage.getItem("token")}` }
            : {}),
        },
        body: JSON.stringify({ enabled: next }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "পরিবর্তন করা যায়নি।");
      setDdosOn(data.ddosProtectionEnabled);
      setMessage(data.message);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "সার্ভার ত্রুটি।");
    } finally {
      setToggling(false);
    }
  }

  async function runRegression() {
    setRunning(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/api/sqa/run`, {
        method: "POST",
        headers:
          typeof window !== "undefined" && (localStorage.getItem("quranai_admin_token") || localStorage.getItem("token"))
            ? { Authorization: `Bearer ${localStorage.getItem("quranai_admin_token") || localStorage.getItem("token")}` }
            : {},
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "টেস্ট রান ব্যর্থ হয়েছে।");
      setReport(flattenPlaywrightJson(data));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "টেস্ট চালানো যায়নি।");
    } finally {
      setRunning(false);
    }
  }

  function downloadPdfReport() {
    if (!report) return;
    const win = window.open("", "_blank", "width=900,height=700");
    if (!win) return;

    const rowsHtml = report.rows
      .map(
        (r, i) => `
      <tr>
        <td>${i + 1}</td>
        <td>${r.project}</td>
        <td>${r.title}${r.error ? `<div class="err">${r.error.replace(/</g, "&lt;").slice(0, 260)}</div>` : ""}</td>
        <td class="${r.status === "passed" ? "pass" : "fail"}">${r.status.toUpperCase()}</td>
        <td>${(r.durationMs / 1000).toFixed(2)}s</td>
      </tr>`
      )
      .join("");

    win.document.write(`<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>QuranAI SQA Regression Report</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; padding: 28px; color: #0f172a; }
    h1 { color: #064E3B; margin: 0 0 6px; font-size: 22px; }
    .meta { color: #475569; font-size: 12px; margin-bottom: 18px; }
    .summary { display: flex; gap: 16px; margin-bottom: 20px; }
    .box { border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 16px; min-width: 110px; }
    .box b { font-size: 18px; display: block; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    th, td { border: 1px solid #e2e8f0; padding: 7px 9px; text-align: left; vertical-align: top; }
    th { background: #f8fafc; font-weight: 700; }
    .pass { color: #059669; font-weight: 700; }
    .fail { color: #dc2626; font-weight: 700; }
    .err { margin-top: 4px; color: #b91c1c; font-family: monospace; font-size: 10px; background: #fef2f2; padding: 4px; border-radius: 4px; }
  </style>
</head>
<body>
  <h1>QuranAI — Automated SQA Regression & Responsive Report</h1>
  <div class="meta">Generated: ${new Date(report.timestamp).toLocaleString()}</div>
  <div class="summary">
    <div class="box"><span>Total Tests</span><b>${report.total}</b></div>
    <div class="box"><span>Passed</span><b style="color:#059669">${report.passed}</b></div>
    <div class="box"><span>Failed</span><b style="color:#dc2626">${report.failed}</b></div>
  </div>
  <table>
    <thead><tr><th>#</th><th>Device</th><th>Test Case</th><th>Status</th><th>Time</th></tr></thead>
    <tbody>${rowsHtml}</tbody>
  </table>
  <script>window.onload = () => { window.print(); };</script>
</body>
</html>`);
    win.document.close();
  }

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-extrabold text-slate-900">SQA অটোমেশন ও DDoS কন্ট্রোল</h2>
          <p className="text-xs text-slate-500">
            রিগ্রেশন টেস্ট চালানোর আগে DDoS সুরক্ষা সাময়িকভাবে OFF করুন এবং টেস্ট শেষে আবার ON করে দিন।
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* DDoS Toggle Button */}
          <button
            type="button"
            onClick={toggleDdos}
            disabled={toggling || running}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-bold border transition cursor-pointer ${
              ddosOn
                ? "bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100"
                : "bg-amber-50 border-amber-300 text-amber-900 hover:bg-amber-100"
            }`}
          >
            {ddosOn ? <Shield className="w-4 h-4 text-emerald-600" /> : <ShieldOff className="w-4 h-4 text-amber-600" />}
            <span>DDoS সুরক্ষা: {ddosOn ? "ON (সক্রিয়)" : "OFF (টেস্ট মোড)"}</span>
          </button>

          {/* Run Playwright Regression */}
          <button
            type="button"
            onClick={runRegression}
            disabled={running}
            className="inline-flex items-center gap-2 rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white px-5 py-2.5 text-xs font-bold shadow-sm transition disabled:opacity-60 cursor-pointer"
          >
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            <span>{running ? "রিগ্রেশন টেস্ট চলছে..." : "পুরো ওয়েবসাইট টেস্ট করুন"}</span>
          </button>

          {/* Download PDF Report */}
          {report && (
            <button
              type="button"
              onClick={downloadPdfReport}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 px-4 py-2.5 text-xs font-bold transition cursor-pointer"
            >
              <FileDown className="w-4 h-4 text-[#064E3B]" />
              <span>PDF রিপোর্ট ডাউনলোড</span>
            </button>
          )}
        </div>
      </div>

      {message && (
        <div className="rounded-xl bg-slate-50 border border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-700">
          {message}
        </div>
      )}

      {report && (
        <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            {report.failed === 0 ? (
              <CheckCircle2 className="w-6 h-6 text-emerald-600" />
            ) : (
              <XCircle className="w-6 h-6 text-red-600" />
            )}
            <div>
              <p className="text-sm font-extrabold text-slate-900">
                {report.passed}/{report.total} টেস্ট পাস করেছে {report.failed > 0 ? `(${report.failed}টি ফেইল)` : "— সবকিছু পারফেক্ট!"}
              </p>
              <p className="text-[11px] text-slate-500">
                সময়: {new Date(report.timestamp).toLocaleString()} • Mobile, Tablet, Laptop ও Desktop কভার্ড
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={downloadPdfReport}
            className="text-xs font-bold text-[#064E3B] hover:underline cursor-pointer"
          >
            বিস্তারিত PDF সেভ করুন →
          </button>
        </div>
      )}
    </div>
  );
}