"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Mic,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Square,
  UploadCloud,
} from "lucide-react";
import { apiFetch, API_BASE, getStoredUser, getToken } from "@/lib/api";
import { StudioExtraSections } from "@/components/StudioExtraSections";

interface SurahSummary {
  surah: number;
  surahNameEn: string;
  surahNameAr: string;
  totalAyahs: number;
}

interface Verse {
  id: string;
  surah: number;
  ayah: number;
  surahNameEn: string;
  textUthmani: string;
  transliterationBn: string;
  translationBn: string;
}

interface RecitationItem {
  id: string;
  verseId: string;
  status: string;
  createdAt: string;
  verse?: { surah: number; ayah: number; surahNameEn: string };
}

export default function RecitationStudioPage() {
  const [user, setUser] = useState<{ fullName: string; role: string } | null>(null);
  const [mode, setMode] = useState<"mic" | "upload">("mic");

  const [surahs, setSurahs] = useState<SurahSummary[]>([]);
  const [selectedSurah, setSelectedSurah] = useState<number>(78);
  const [verses, setVerses] = useState<Verse[]>([]);
  const [ayahIndex, setAyahIndex] = useState<number>(0);

  const [isRecording, setIsRecording] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [syncMessage, setSyncMessage] = useState("মাইক্রোফোনে ট্যাপ করে তিলাওয়াত শুরু করুন");
  const [recentRecitations, setRecentRecitations] = useState<RecitationItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [waveTick, setWaveTick] = useState(0);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const waveRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
    apiFetch<{ surahs: SurahSummary[] }>("/api/verses/surahs")
      .then((d) => setSurahs(d.surahs || []))
      .catch(() => {});
    loadMyRecitations();
  }, []);

  useEffect(() => {
    apiFetch<{ verses: Verse[] }>(`/api/verses/surah/${selectedSurah}`)
      .then((d) => {
        setVerses(d.verses || []);
        setAyahIndex(0);
      })
      .catch(() => {});
  }, [selectedSurah]);

  function loadMyRecitations() {
    if (!getToken()) return;
    apiFetch<{ recitations: RecitationItem[] }>("/api/recitations/my")
      .then((d) => setRecentRecitations(d.recitations || []))
      .catch(() => {});
  }

  const currentVerse = verses[ayahIndex];
  const progressPct = verses.length > 0 ? Math.round(((ayahIndex + 1) / verses.length) * 100) : 0;

  async function uploadChunk(blob: Blob) {
    const token = getToken();
    if (!token || !currentVerse) return;
    const form = new FormData();
    form.append("audio", blob, `chunk-${Date.now()}.webm`);
    form.append("verseId", currentVerse.id);
    try {
      await fetch(`${API_BASE}/api/recitations/chunk`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      setSyncMessage("অটো-সিঙ্ক সম্পন্ন • ব্যাকগ্রাউন্ডে সংরক্ষিত হচ্ছে");
      loadMyRecitations();
    } catch {
      setSyncMessage("সিঙ্ক করার চেষ্টা চলছে...");
    }
  }

  async function startRecording() {
    if (!getToken()) {
      setSyncMessage("অটো-সিঙ্ক চালু করতে আগে লগইন বা অ্যাকাউন্ট খুলুন");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) {
          void uploadChunk(e.data);
        }
      };

      recorder.start(5000);
      setIsRecording(true);
      setIsPaused(false);
      setSyncMessage("লাইভ তিলাওয়াত চলছে • প্রতি ৫ সেকেন্ডে অটো-সিঙ্ক হচ্ছে");

      timerRef.current = setInterval(() => setElapsed((s) => s + 1), 1000);
      waveRef.current = setInterval(() => setWaveTick((t) => t + 1), 220);
    } catch {
      setSyncMessage("মাইক্রোফোন অনুমতি পাওয়া যায়নি। ব্রাউজার সেটিংস চেক করুন।");
    }
  }

  function stopRecording() {
    mediaRecorderRef.current?.stop();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    if (timerRef.current) clearInterval(timerRef.current);
    if (waveRef.current) clearInterval(waveRef.current);
    setIsRecording(false);
    setIsPaused(false);
    setSyncMessage("সেশন সংরক্ষিত হয়েছে • পুনরায় শুরু করতে মাইকে ট্যাপ করুন");
  }

  function togglePause() {
    if (!mediaRecorderRef.current || !isRecording) return;
    if (isPaused) {
      mediaRecorderRef.current.resume();
      timerRef.current = setInterval(() => setElapsed((s) => s + 1), 1000);
      setIsPaused(false);
      setSyncMessage("তিলাওয়াত পুনরায় চালু হয়েছে");
    } else {
      mediaRecorderRef.current.pause();
      if (timerRef.current) clearInterval(timerRef.current);
      setIsPaused(true);
      setSyncMessage("তিলাওয়াত বিরতিতে আছে");
    }
  }

  function resetStudio() {
    stopRecording();
    setElapsed(0);
    setSyncMessage("মাইক্রোফোনে ট্যাপ করে তিলাওয়াত শুরু করুন");
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !currentVerse) return;
    const token = getToken();
    if (!token) {
      setSyncMessage("অডিও আপলোড করতে আগে লগইন করুন");
      return;
    }
    setUploading(true);
    setSyncMessage("অডিও ফাইল আপলোড ও সিঙ্ক হচ্ছে...");
    try {
      const form = new FormData();
      form.append("audio", file);
      form.append("verseId", currentVerse.id);
      const res = await fetch(`${API_BASE}/api/recitations/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (!res.ok) throw new Error("Upload failed");
      setSyncMessage("অডিও সফলভাবে আপলোড ও সংরক্ষিত হয়েছে!");
      loadMyRecitations();
    } catch {
      setSyncMessage("আপলোড ব্যর্থ হয়েছে। আবার চেষ্টা করুন।");
    } finally {
      setUploading(false);
    }
  }

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <div className="min-h-screen bg-[#FAFAF8] text-slate-900 flex flex-col">
      
      <main className="flex-1 w-full px-6 sm:px-10 lg:px-16 py-8">
        {/* প্রধান স্টুডিও কার্ড (Option 1: Apple/OpenAI Glassmorphic Design) */}
        <div className="w-full rounded-[28px] bg-white border border-slate-200/90 shadow-[0_20px_60px_-24px_rgba(6,78,59,0.14)] overflow-hidden">
          {/* Top Segmented Tabs */}
          <div className="p-3 bg-slate-50/80 border-b border-slate-200/80 grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setMode("mic")}
              className={`inline-flex items-center justify-center gap-2 py-3 rounded-2xl text-sm font-bold transition ${
                mode === "mic"
                  ? "bg-white text-[#064E3B] shadow-sm border border-slate-200/80"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <Mic className="w-4 h-4" /> পূর্ণ সূরা রেকর্ড (মাইক)
            </button>
            <button
              type="button"
              onClick={() => setMode("upload")}
              className={`inline-flex items-center justify-center gap-2 py-3 rounded-2xl text-sm font-bold transition ${
                mode === "upload"
                  ? "bg-white text-[#064E3B] shadow-sm border border-slate-200/80"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <UploadCloud className="w-4 h-4" /> অডিও ফাইল আপলোড (.mp3 / .wav)
            </button>
          </div>

          {/* Main 2-Column Studio Workspace */}
          <div className="p-6 sm:p-8 lg:p-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-stretch">
            {/* LEFT: Verse & Mushaf Panel */}
            <div className="lg:col-span-6 flex flex-col justify-between gap-6">
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="inline-flex items-center gap-2 rounded-full bg-emerald-50 border border-emerald-200/80 px-3.5 py-1.5 text-xs font-bold text-[#064E3B]">
                    <span className={`w-2 h-2 rounded-full ${isRecording ? "bg-red-500 animate-ping" : "bg-emerald-500"}`} />
                    {isRecording ? "লাইভ তিলাওয়াত চলছে" : "শোনার জন্য প্রস্তুত"}
                  </span>

                  <select
                    value={selectedSurah}
                    onChange={(e) => setSelectedSurah(Number(e.target.value))}
                    className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs sm:text-sm font-semibold text-slate-800 focus:outline-none focus:border-[#064E3B]"
                  >
                    {surahs.length === 0 ? (
                      <option value={78}>সূরা ৭৮: আন-নাবা (৪০ আয়াত)</option>
                    ) : (
                      surahs.map((s) => (
                        <option key={s.surah} value={s.surah}>
                          সূরা {s.surah}: {s.surahNameEn} ({s.totalAyahs} আয়াত)
                        </option>
                      ))
                    )}
                  </select>
                </div>

                <div>
                  <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">
                    সূরা {selectedSurah}: {currentVerse?.surahNameEn || "আন-নাবা"}
                  </h1>
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500 mt-1.5 mb-2">
                    <span>
                      আয়াত {ayahIndex + 1} / {verses.length || 40} • চাংক-বাই-চাংক অটো-সেভ সক্রিয়
                    </span>
                    <span className="text-[#064E3B]">{progressPct}%</span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-[#064E3B] via-emerald-500 to-amber-400 transition-all duration-500"
                      style={{ width: `${Math.max(progressPct, 3)}%` }}
                    />
                  </div>
                </div>

                {/* Arabic & Bengali Verse Card */}
                <div className="rounded-2xl bg-[#FAFAF8] border border-slate-200/80 p-6 space-y-5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-500">
                      বর্তমান আয়াত (আয়াত {currentVerse?.ayah ?? 1})
                    </span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={ayahIndex === 0}
                        onClick={() => setAyahIndex((i) => Math.max(0, i - 1))}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                      >
                        <ChevronLeft className="w-3.5 h-3.5" /> পূর্ববর্তী
                      </button>
                      <button
                        type="button"
                        disabled={ayahIndex >= verses.length - 1}
                        onClick={() => setAyahIndex((i) => Math.min(verses.length - 1, i + 1))}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                      >
                        পরবর্তী <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  <p dir="rtl" className="text-3xl sm:text-4xl font-serif text-right text-slate-900 leading-[2]">
                    {currentVerse?.textUthmani || "আয়াত লোড হচ্ছে..."}
                  </p>

                  <div className="space-y-1.5 border-t border-slate-200/70 pt-4">
                    <p className="text-base font-bold text-slate-800">
                      {currentVerse?.transliterationBn || ""}
                    </p>
                    <p className="text-sm text-slate-600 leading-relaxed">
                      {currentVerse?.translationBn || ""}
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-2xl bg-slate-50 border border-slate-200/80 px-4 py-3 flex items-center gap-2.5 text-xs font-semibold text-slate-700">
                <Sparkles className="w-4 h-4 text-[#D97706] shrink-0" />
                <span>হ্যান্ডস-ফ্রি মোড: তিলাওয়াতের সাথে সাথেই প্রতি ৫ সেকেন্ডে অটো-সাবমিট হয়।</span>
              </div>
            </div>

            {/* RIGHT: Option 1 Glassmorphic AI Microphone Orb Console */}
            <div className="lg:col-span-6 rounded-3xl bg-gradient-to-br from-[#F4FBF8] via-white to-[#FDF9F0] border border-emerald-900/10 shadow-inner p-8 flex flex-col items-center justify-center text-center relative overflow-hidden min-h-[420px]">
              {/* Subtle Ambient Emerald-Gold Halo */}
              <div className="pointer-events-none absolute w-72 h-72 rounded-full bg-gradient-to-tr from-emerald-400/15 via-amber-300/15 to-transparent blur-3xl" />

              {mode === "mic" ? (
                <div className="relative z-10 w-full flex flex-col items-center space-y-7">
                  {/* Fluid Acoustic Wave + Concentric Emerald-Gold AI Orb */}
                  <div className="relative w-full flex items-center justify-center py-4">
                    {/* Fluid Left & Right Gradient Waveforms */}
                    <svg
                      viewBox="0 0 460 120"
                      className="w-full max-w-md h-28 absolute pointer-events-none"
                      fill="none"
                    >
                      <defs>
                        <linearGradient id="fluidWave" x1="0" y1="0" x2="460" y2="0" gradientUnits="userSpaceOnUse">
                          <stop offset="0%" stopColor="#064E3B" stopOpacity="0.15" />
                          <stop offset="30%" stopColor="#10B981" stopOpacity="0.85" />
                          <stop offset="50%" stopColor="#F59E0B" stopOpacity="0.95" />
                          <stop offset="70%" stopColor="#10B981" stopOpacity="0.85" />
                          <stop offset="100%" stopColor="#D97706" stopOpacity="0.2" />
                        </linearGradient>
                      </defs>
                      <path
                        d={
                          isRecording && !isPaused
                            ? `M 10 60 Q 65 ${30 + (waveTick % 3) * 10} 120 60 T 230 60 T 340 60 T 450 60`
                            : "M 10 60 Q 70 42 130 60 T 230 60 T 330 60 T 450 60"
                        }
                        stroke="url(#fluidWave)"
                        strokeWidth="3"
                        strokeLinecap="round"
                        className="transition-all duration-300"
                      />
                      <path
                        d={
                          isRecording && !isPaused
                            ? `M 25 60 Q 85 ${88 - (waveTick % 3) * 10} 145 60 T 230 60 T 315 60 T 435 60`
                            : "M 25 60 Q 85 78 145 60 T 230 60 T 315 60 T 435 60"
                        }
                        stroke="url(#fluidWave)"
                        strokeOpacity="0.45"
                        strokeWidth="2"
                        strokeLinecap="round"
                        className="transition-all duration-300"
                      />
                    </svg>

                    {/* Concentric Glowing Emerald-Gold Orb Button */}
                    <button
                      type="button"
                      onClick={() => (isRecording ? stopRecording() : void startRecording())}
                      className="relative group focus:outline-none"
                      aria-label={isRecording ? "রেকর্ডিং বন্ধ করুন" : "রেকর্ডিং শুরু করুন"}
                    >
                      <span
                        className={`absolute -inset-4 rounded-full bg-gradient-to-tr from-emerald-500/30 via-amber-400/35 to-emerald-600/20 blur-md transition duration-500 ${
                          isRecording ? "scale-110 opacity-100 animate-pulse" : "scale-95 opacity-75 group-hover:scale-105"
                        }`}
                      />
                      <span className="relative w-28 h-28 rounded-full p-[3px] bg-gradient-to-tr from-[#064E3B] via-[#D97706] to-[#10B981] flex items-center justify-center shadow-[0_14px_35px_-10px_rgba(6,78,59,0.55)] transition-transform active:scale-95">
                        <span className="w-full h-full rounded-full bg-gradient-to-b from-[#0A6B52] via-[#064E3B] to-[#022C22] flex items-center justify-center text-white">
                          {isRecording ? (
                            <Square className="w-8 h-8 fill-amber-300 text-amber-300" />
                          ) : (
                            <Mic className="w-10 h-10 text-white group-hover:text-amber-200 transition" />
                          )}
                        </span>
                      </span>
                    </button>
                  </div>

                  {/* Timer + Studio Clear Pill */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-center gap-3">
                      <span className="inline-flex items-center gap-2 font-mono text-2xl font-bold text-slate-900">
                        <span className={`w-2.5 h-2.5 rounded-full ${isRecording ? "bg-red-500 animate-pulse" : "bg-slate-300"}`} />
                        {mm}:{ss}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200/80 px-3 py-1 text-xs font-bold text-[#064E3B]">
                        <CheckCircle2 className="w-3.5 h-3.5" /> স্টুডিও ক্লিয়ার
                      </span>
                    </div>
                    <p className="text-xs sm:text-sm font-medium text-slate-600">{syncMessage}</p>
                  </div>

                  {/* Tactile Pause & Reset Pills */}
                  <div className="flex items-center justify-center gap-3">
                    <button
                      type="button"
                      disabled={!isRecording}
                      onClick={togglePause}
                      className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/90 shadow-sm hover:bg-slate-50 px-5 py-2.5 text-xs font-bold text-slate-700 disabled:opacity-45 transition"
                    >
                      {isPaused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                      {isPaused ? "চালু করুন" : "বিরতি"}
                    </button>
                    <button
                      type="button"
                      onClick={resetStudio}
                      className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/90 shadow-sm hover:bg-slate-50 px-5 py-2.5 text-xs font-bold text-slate-700 transition"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> রিসেট
                    </button>
                  </div>

                  {!user && (
                    <Link
                      href="/auth"
                      className="text-xs font-bold text-[#064E3B] hover:underline"
                    >
                      অটো-সিঙ্ক চালু করতে লগইন বা অ্যাকাউন্ট খুলুন →
                    </Link>
                  )}
                </div>
              ) : (
                /* Upload Audio File View */
                <div className="relative z-10 w-full max-w-md space-y-5">
                  <div className="w-16 h-16 rounded-2xl bg-emerald-50 text-[#064E3B] flex items-center justify-center mx-auto border border-emerald-200/80">
                    <UploadCloud className="w-8 h-8" />
                  </div>
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">অডিও ফাইল আপলোড করুন</h3>
                    <p className="text-xs text-slate-500 mt-1">
                      সর্বোচ্চ ৫০ মেগাবাইট (.mp3, .wav, .m4a) — সরাসরি ক্লাউডে সংরক্ষিত হবে।
                    </p>
                  </div>
                  <label className="block w-full cursor-pointer rounded-2xl border-2 border-dashed border-emerald-700/30 bg-white/80 hover:bg-emerald-50/40 p-6 transition">
                    <span className="text-sm font-bold text-[#064E3B]">
                      {uploading ? "আপলোড হচ্ছে..." : "ফাইল নির্বাচন করতে এখানে ক্লিক করুন"}
                    </span>
                    <input
                      type="file"
                      accept="audio/*"
                      disabled={uploading}
                      onChange={handleFileUpload}
                      className="hidden"
                    />
                  </label>
                  <p className="text-xs font-semibold text-slate-600">{syncMessage}</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* সিঙ্ককৃত আয়াত ও সাম্প্রতিক সেশন */}
        <div className="w-full mt-6 rounded-2xl bg-white border border-slate-200/80 p-6 shadow-sm">
          <h2 className="text-sm font-bold text-slate-900 mb-3">
            সিঙ্ককৃত আয়াত ও সাম্প্রতিক সেশন
          </h2>
          {recentRecitations.length === 0 ? (
            <p className="text-xs text-slate-500">
              এখনো কোনো সেশন সিঙ্ক হয়নি। মাইক্রোফোনে তিলাওয়াত শুরু করুন অথবা অডিও ফাইল আপলোড করুন — সবকিছু এখানে অটো-সেভ হবে।
            </p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {recentRecitations.slice(0, 6).map((r) => (
                <div
                  key={r.id}
                  className="rounded-xl bg-[#FAFAF8] border border-slate-200/80 px-4 py-3 flex items-center justify-between text-xs"
                >
                  <div>
                    <p className="font-bold text-slate-800">
                      সূরা {r.verse?.surah ?? r.verseId} • আয়াত {r.verse?.ayah ?? "-"}
                    </p>
                    <p className="text-slate-500 text-[11px]">
                      {new Date(r.createdAt).toLocaleString("bn-BD")}
                    </p>
                  </div>
                  <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-[#064E3B] font-bold">
                    সংরক্ষিত
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* ৭টি রিলেটেড ইন্টারঅ্যাক্টিভ সেকশন */}
        <StudioExtraSections />
      </main>
    </div>
  );
}