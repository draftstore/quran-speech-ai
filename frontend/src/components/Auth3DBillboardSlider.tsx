"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchCmsFromDb, loadCmsSections } from "@/lib/cms";
import { ArrowLeft, Award, CheckCircle2, Mic, ShieldCheck, Sparkles, Volume2 } from "lucide-react";

const SLIDE_DURATION_MS = 4800;


interface BillboardSlide {
  id: string;
  badge: string;
  title: string;
  subtitle: string;
}

function parseDynamicSlides(source: Record<string, unknown>, fallback: BillboardSlide[]): BillboardSlide[] {
  if (Array.isArray(source.slides) && source.slides.length > 0) {
    return source.slides
      .filter((s): s is Record<string, unknown> => Boolean(s && typeof s === "object"))
      .map((s, idx) => ({
        id: String(s.id || `slide-${idx + 1}`),
        badge: String(s.badge || fallback[idx]?.badge || ""),
        title: String(s.title || fallback[idx]?.title || ""),
        subtitle: String(s.subtitle || fallback[idx]?.subtitle || ""),
      }))
      .filter((s) => s.title || s.subtitle);
  }

  const indices = new Set<number>();
  for (const key of Object.keys(source)) {
    const m = key.match(/^slide(d+)(Badge|Title|Subtitle)$/);
    if (m) indices.add(Number(m[1]));
  }
  const sorted = Array.from(indices).sort((a, b) => a - b);
  if (sorted.length === 0) return fallback;

  const built = sorted
    .map((n) => {
      const fb = fallback[n - 1];
      return {
        id: fb?.id || `slide-${n}`,
        badge: String(source[`slide${n}Badge`] || fb?.badge || ""),
        title: String(source[`slide${n}Title`] || fb?.title || ""),
        subtitle: String(source[`slide${n}Subtitle`] || fb?.subtitle || ""),
      };
    })
    .filter((s) => s.title || s.subtitle);

  return built.length > 0 ? built : fallback;
}

const SLIDES: BillboardSlide[] = [
  {
    id: "ai-tajweed",
    badge: "লাইভ এআই তাজউইদ",
    title: "প্রতিটি হরফ ও মাখরাজের রিয়েল-টাইম বিশ্লেষণ",
    subtitle: "তিলাওয়াত করলেই এআই সাথে সাথে ভুল ধরিয়ে দিয়ে শুদ্ধ উচ্চারণ শেখাবে।",
  },
  {
    id: "mushaf-scan",
    badge: "স্মার্ট মুসহাফ স্ক্যানার",
    title: "মাদ্দ, গুন্নাহ ও ক্বলক্বলাহ নিখুঁতভাবে চিহ্নিত",
    subtitle: "আয়াতের প্রতিটি শব্দের ওপর ভিজ্যুয়াল গাইড ও তাৎক্ষণিক শ্বাস নেওয়ার নির্দেশনা।",
  },
  {
    id: "ustad-review",
    badge: "উস্তাদ ও মাদ্রাসা কানেক্ট",
    title: "অভিজ্ঞ উস্তাদদের সরাসরি মূল্যায়ন ও অগ্রগতি",
    subtitle: "সাধারণ শিক্ষার্থী, মাদ্রাসা ও উস্তাদ—সবার জন্য একীভূত আধুনিক প্ল্যাটফর্ম।",
  },
];

export function Auth3DBillboardSlider() {
  const [active, setActive] = useState(0);
  const [slides, setSlides] = useState(SLIDES);
  const [footerNote, setFooterNote] = useState("{footerNote}");

  useEffect(() => {
    function syncFromCms() {
      const sec = loadCmsSections().find((s) => s.id === "auth_billboard");
      if (!sec) return;
      const map: Record<string, string> = {};
      for (const item of sec.fields) map[item.key] = item.value;
      setSlides(parseDynamicSlides(map, SLIDES));
      if (map.footerNote) setFooterNote(map.footerNote);
    }
    syncFromCms();
    fetchCmsFromDb<Record<string, unknown>>("auth_billboard").then((db) => {
      if (!db) return;
      setSlides(parseDynamicSlides(db, SLIDES));
      if (typeof db.footerNote === "string" && db.footerNote.trim()) {
        setFooterNote(db.footerNote);
      }
    });
    window.addEventListener("quranai-cms-updated", syncFromCms);
    window.addEventListener("storage", syncFromCms);
    return () => {
      window.removeEventListener("quranai-cms-updated", syncFromCms);
      window.removeEventListener("storage", syncFromCms);
    };
  }, []);
  const [tilt, setTilt] = useState({ x: 0, y: 0 });

  useEffect(() => {
    if (slides.length <= 1) return;
    setActive((prev) => (prev >= slides.length ? 0 : prev));
    const timer = setInterval(() => {
      setActive((prev) => (prev + 1) % slides.length);
    }, SLIDE_DURATION_MS);
    return () => clearInterval(timer);
  }, [slides.length]);

  function handleMouseMove(e: React.MouseEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = (e.clientX - rect.left) / rect.width - 0.5;
    const ny = (e.clientY - rect.top) / rect.height - 0.5;
    setTilt({ x: -ny * 10, y: nx * 12 });
  }

  function handleMouseLeave() {
    setTilt({ x: 0, y: 0 });
  }

  const current = slides[active] || SLIDES[0];

  return (
    <div
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className="hidden lg:flex lg:col-span-5 relative overflow-hidden rounded-3xl border border-emerald-200/80 bg-gradient-to-br from-[#ECFDF5] via-[#F4FBF7] to-[#D1FAE5] text-slate-900 shadow-[0_20px_50px_-24px_rgba(6,78,59,0.16)] flex-col justify-between p-7 select-none"
    >
      {/* Pure GPU CSS Keyframes (Zero Heavy Videos) */}
      <style>{`
        @keyframes bbFloatSlow {
          0%, 100% { transform: translateZ(55px) translateY(0px); }
          50% { transform: translateZ(72px) translateY(-10px); }
        }
        @keyframes bbFloatPop {
          0%, 100% { transform: translateZ(85px) translateY(0px) rotate(-2deg); }
          50% { transform: translateZ(105px) translateY(-8px) rotate(2deg); }
        }
        @keyframes bbWaveBar {
          0%, 100% { transform: scaleY(0.35); }
          50% { transform: scaleY(1); }
        }
        @keyframes bbScanBeam {
          0% { transform: translateY(-28px); opacity: 0; }
          20% { opacity: 0.9; }
          80% { opacity: 0.9; }
          100% { transform: translateY(72px); opacity: 0; }
        }
        @keyframes bbStageSway {
          0%, 100% { transform: rotateY(-8deg) rotateX(5deg); }
          50% { transform: rotateY(8deg) rotateX(2deg); }
        }
      `}</style>

      {/* Soft Ambient Glow Orbs */}
      <div className="pointer-events-none absolute -top-20 -right-20 w-64 h-64 rounded-full bg-amber-300/20 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 -left-16 w-72 h-72 rounded-full bg-emerald-400/20 blur-3xl" />

      {/* Top Navigation */}
      <div className="relative z-10 flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-bold text-[#064E3B] hover:text-emerald-950 transition"
        >
          <ArrowLeft className="w-4 h-4" /> মূল পাতায় ফিরুন
        </Link>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-white/90 border border-emerald-200 px-3 py-1 text-[11px] font-bold text-[#064E3B] shadow-sm">
          <Sparkles className="w-3.5 h-3.5 text-amber-500" /> {current.badge}
        </span>
      </div>

      {/* CENTER 3D ANAMORPHIC BILLBOARD STAGE */}
      <div
        className="relative z-10 my-4 flex items-center justify-center h-[270px]"
        style={{ perspective: "1100px" }}
      >
        <div
          className="relative w-full max-w-[330px] h-[220px] transition-transform duration-300 ease-out"
          style={{
            transformStyle: "preserve-3d",
            transform: `rotateX(${tilt.x}deg) rotateY(${tilt.y}deg)`,
          }}
        >
          {/* Auto-swaying 3D Billboard Chassis */}
          <div
            className="relative w-full h-full rounded-[26px] border-2 border-emerald-900/15 bg-gradient-to-br from-[#064E3B] via-[#053D2E] to-[#022C22] shadow-[0_32px_50px_-18px_rgba(6,78,59,0.45)] p-5"
            style={{
              transformStyle: "preserve-3d",
              animation: "bbStageSway 9s ease-in-out infinite",
            }}
          >
            {/* Billboard Inner Screen Depth Grid */}
            <div
              className="pointer-events-none absolute inset-2 rounded-[20px] border border-emerald-400/20 opacity-40"
              style={{
                backgroundImage:
                  "radial-gradient(rgba(252,211,77,0.35) 1px, transparent 1px)",
                backgroundSize: "16px 16px",
              }}
            />

            {/* SLIDE 1: 3D POP-OUT AI MICROPHONE & LIVE WAVEFORM */}
            <div
              className={`absolute inset-0 p-5 flex flex-col justify-between transition-all duration-700 ${
                active === 0 ? "opacity-100 scale-100" : "opacity-0 scale-95 pointer-events-none"
              }`}
              style={{ transformStyle: "preserve-3d" }}
            >
              <div className="flex items-center justify-between text-emerald-200/90 text-[11px] font-bold">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
                  রেকর্ডিং সক্রিয়
                </span>
                <span className="font-mono text-amber-300">WAV • 16kHz</span>
              </div>

              {/* Pop-Out 3D Floating Microphone Orb */}
              <div
                className="mx-auto flex items-center gap-4"
                style={{ transformStyle: "preserve-3d", animation: "bbFloatSlow 3.6s ease-in-out infinite" }}
              >
                <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-amber-300 via-amber-400 to-orange-500 text-[#042F2E] shadow-[0_18px_32px_rgba(245,158,11,0.45)] flex items-center justify-center ring-4 ring-white/25">
                  <Mic className="w-8 h-8" />
                </div>

                {/* Animated Audio Bars */}
                <div className="flex items-center gap-1.5 h-12">
                  {[0.1, 0.25, 0.4, 0.15, 0.5, 0.3, 0.05].map((delay, i) => (
                    <span
                      key={i}
                      className="w-1.5 h-10 rounded-full bg-gradient-to-t from-emerald-400 to-amber-300 origin-center"
                      style={{
                        animation: `bbWaveBar 1.1s ease-in-out ${delay}s infinite`,
                      }}
                    />
                  ))}
                </div>
              </div>

              {/* Foreground Pop-Out Accuracy Pill (Breaks out of Billboard Edge) */}
              <div
                className="self-end -mr-7 -mb-3 rounded-2xl bg-white px-4 py-2 shadow-[0_20px_35px_rgba(6,78,59,0.3)] border border-emerald-100 flex items-center gap-2"
                style={{ animation: "bbFloatPop 4.2s ease-in-out infinite" }}
              >
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span className="text-xs font-extrabold text-[#064E3B]">মাখরাজ শুদ্ধতা ৯৮.৬%</span>
              </div>
            </div>

            {/* SLIDE 2: 3D POP-OUT MUSHAF AYAH & LASER TAJWEED SCANNER */}
            <div
              className={`absolute inset-0 p-5 flex flex-col justify-between transition-all duration-700 ${
                active === 1 ? "opacity-100 scale-100" : "opacity-0 scale-95 pointer-events-none"
              }`}
              style={{ transformStyle: "preserve-3d" }}
            >
              <div className="flex items-center justify-between text-emerald-200/90 text-[11px] font-bold">
                <span>সূরা আল-ফাতিহা • আয়াত ১</span>
                <Volume2 className="w-4 h-4 text-amber-300" />
              </div>

              {/* Pop-Out 3D Quran Ayah Card with Scanning Beam */}
              <div
                className="relative rounded-2xl bg-white/95 px-4 py-4 text-center shadow-[0_22px_38px_rgba(0,0,0,0.32)] border border-amber-200 overflow-hidden"
                style={{ animation: "bbFloatSlow 3.8s ease-in-out infinite" }}
              >
                <div
                  className="pointer-events-none absolute inset-x-0 h-1 bg-gradient-to-r from-transparent via-amber-400 to-transparent shadow-[0_0_16px_#F59E0B]"
                  style={{ animation: "bbScanBeam 2.4s ease-in-out infinite" }}
                />
                <p className="text-xl font-bold text-[#064E3B] tracking-wide" dir="rtl">
                  بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ
                </p>
                <p className="text-[11px] font-semibold text-slate-500 mt-1">
                  বিসমিল্লাহির রাহমানির রাহীম
                </p>
              </div>

              {/* Pop-Out Tajweed Tags Floating in Front */}
              <div
                className="flex items-center justify-between -mx-6 -mb-3"
                style={{ animation: "bbFloatPop 4s ease-in-out infinite" }}
              >
                <span className="rounded-xl bg-amber-400 text-[#042F2E] px-3 py-1.5 text-[11px] font-extrabold shadow-lg">
                  মাদ্দে আরিদ ✓
                </span>
                <span className="rounded-xl bg-white text-[#064E3B] border border-emerald-200 px-3 py-1.5 text-[11px] font-extrabold shadow-lg">
                  র-তাফখীম ✓
                </span>
              </div>
            </div>

            {/* SLIDE 3: 3D POP-OUT USTAD APPROVAL & PROGRESS MEDALLION */}
            <div
              className={`absolute inset-0 p-5 flex flex-col justify-between transition-all duration-700 ${
                active === 2 ? "opacity-100 scale-100" : "opacity-0 scale-95 pointer-events-none"
              }`}
              style={{ transformStyle: "preserve-3d" }}
            >
              <div className="flex items-center justify-between text-emerald-200/90 text-[11px] font-bold">
                <span>মাদ্রাসা ও উস্তাদ রিভিউ</span>
                <ShieldCheck className="w-4 h-4 text-emerald-300" />
              </div>

              {/* Pop-Out 3D Progress Bars */}
              <div
                className="space-y-2.5 my-auto"
                style={{ animation: "bbFloatSlow 3.6s ease-in-out infinite" }}
              >
                {[
                  { label: "মাখরাজ ও সিফাত", pct: "96%", w: "w-[96%]" },
                  { label: "গুন্নাহ ও ইদগাম", pct: "92%", w: "w-[92%]" },
                ].map((bar) => (
                  <div key={bar.label} className="rounded-xl bg-white/10 backdrop-blur-sm p-2.5 border border-white/15">
                    <div className="flex justify-between text-[11px] font-bold text-white mb-1">
                      <span>{bar.label}</span>
                      <span className="text-amber-300">{bar.pct}</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-black/30 overflow-hidden">
                      <div className={`h-full ${bar.w} rounded-full bg-gradient-to-r from-emerald-300 to-amber-300`} />
                    </div>
                  </div>
                ))}
              </div>

              {/* Pop-Out Floating Ustad Award Badge */}
              <div
                className="self-start -ml-6 -mb-3 rounded-2xl bg-gradient-to-r from-amber-400 to-orange-400 text-[#042F2E] px-4 py-2 shadow-[0_18px_32px_rgba(245,158,11,0.4)] flex items-center gap-2"
                style={{ animation: "bbFloatPop 4.2s ease-in-out infinite" }}
              >
                <Award className="w-4 h-4" />
                <span className="text-xs font-extrabold">মাশাআল্লাহ! উস্তাদ অনুমোদিত</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Dynamic Caption (No Dots, Pure Smooth Transition) */}
      <div className="relative z-10 space-y-2">
        <h2
          key={`t-${current.id}`}
          className="text-xl font-extrabold leading-snug text-[#064E3B] transition-all duration-500"
        >
          {current.title}
        </h2>
        <p
          key={`s-${current.id}`}
          className="text-xs text-slate-600 leading-relaxed transition-all duration-500"
        >
          {current.subtitle}
        </p>
        <div className="pt-2 text-[11px] font-medium text-emerald-900/65">
          © {new Date().getFullYear()} কুরআনএআই • নিরাপদ ও যাচাইকৃত প্ল্যাটফর্ম
        </div>
      </div>
    </div>
  );
}