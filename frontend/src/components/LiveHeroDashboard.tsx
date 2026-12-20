"use client";

import { useEffect, useState } from "react";
import { Activity, Award, CheckCircle2, Flame, Mic, TrendingUp } from "lucide-react";

const STATUSES = ["লাইভ তিলাওয়াত...", "অটো-সিঙ্ক হচ্ছে", "তাজউইদ যাচাই", "সম্পন্ন"];

const INITIAL_LEADERS = [
  { id: 1, name: "ওমর ফারুক", surah: "সূরা আন-নাবা", score: 96, streak: 14, status: "লাইভ তিলাওয়াত..." },
  { id: 2, name: "আব্দুল্লাহ আল মামুন", surah: "সূরা আল-ফাতিহা", score: 94, streak: 21, status: "অটো-সিঙ্ক হচ্ছে" },
  { id: 3, name: "মরিয়ম আক্তার", surah: "সূরা আল-মুলক", score: 92, streak: 9, status: "তাজউইদ যাচাই" },
  { id: 4, name: "তানভীর আহমেদ", surah: "সূরা আল-আসর", score: 89, streak: 7, status: "সম্পন্ন" },
];

export function LiveHeroDashboard() {
  const [leaders, setLeaders] = useState(INITIAL_LEADERS);
  const [activeReciters, setActiveReciters] = useState(128);
  const [avgAccuracy, setAvgAccuracy] = useState(94.2);
  const [syncedToday, setSyncedToday] = useState(3412);
  const [highlightId, setHighlightId] = useState<number>(1);
  const [bars, setBars] = useState<number[]>([40, 75, 55, 90, 60, 80, 45]);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const waveTimer = setInterval(() => {
      setBars((prev) => prev.map(() => Math.floor(Math.random() * 75) + 25));
    }, 350);

    const dataTimer = setInterval(() => {
      setTick((t) => t + 1);
      setActiveReciters((n) => Math.max(115, n + (Math.random() > 0.45 ? 2 : -1)));
      setSyncedToday((n) => n + Math.floor(Math.random() * 4) + 1);
      setAvgAccuracy((a) => Number(Math.min(98.9, Math.max(92.4, a + (Math.random() - 0.48) * 0.4)).toFixed(1)));

      setLeaders((prev) => {
        const targetIdx = Math.floor(Math.random() * prev.length);
        const updated = prev.map((item, idx) => {
          if (idx !== targetIdx) return item;
          const nextScore = Math.min(99, Math.max(88, item.score + (Math.random() > 0.4 ? 2 : -1)));
          const nextStatus = STATUSES[Math.floor(Math.random() * STATUSES.length)];
          setHighlightId(item.id);
          return { ...item, score: nextScore, status: nextStatus };
        });
        return [...updated].sort((a, b) => b.score - a.score);
      });
    }, 1800);

    return () => {
      clearInterval(waveTimer);
      clearInterval(dataTimer);
    };
  }, []);

  return (
    <div className="w-full max-w-xl rounded-2xl bg-gradient-to-br from-[#064E3B] via-[#043D2E] to-[#022C22] text-white border border-emerald-700/60 shadow-[0_20px_50px_-15px_rgba(6,78,59,0.45)] overflow-hidden">
      {/* Compact Header */}
      <div className="px-5 py-3 border-b border-emerald-800/70 flex items-center justify-between bg-emerald-950/40">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
          <span className="text-xs font-bold text-emerald-50">লাইভ তিলাওয়াত ড্যাশবোর্ড</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-end gap-0.5 h-3.5">
            {bars.map((h, i) => (
              <span
                key={i}
                className="w-1 rounded-full bg-amber-400 transition-all duration-300"
                style={{ height: `${h}%` }}
              />
            ))}
          </div>
          <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-900/90 text-amber-300 border border-emerald-700/60">
            লাইভ
          </span>
        </div>
      </div>

      {/* Compact Metrics Strip */}
      <div className="grid grid-cols-3 gap-2.5 p-4 border-b border-emerald-800/60">
        <div className="rounded-xl bg-emerald-950/60 border border-emerald-800/50 px-3 py-2.5">
          <div className="flex items-center justify-between text-[11px] text-emerald-300">
            <span>সক্রিয় শিক্ষার্থী</span>
            <Activity className="w-3.5 h-3.5 text-emerald-400" />
          </div>
          <p className="text-xl font-bold text-white mt-0.5">{activeReciters}</p>
        </div>

        <div className="rounded-xl bg-emerald-950/60 border border-emerald-800/50 px-3 py-2.5">
          <div className="flex items-center justify-between text-[11px] text-emerald-300">
            <span>গড় তাজউইদ</span>
            <TrendingUp className="w-3.5 h-3.5 text-amber-400" />
          </div>
          <p className="text-xl font-bold text-amber-300 mt-0.5">{avgAccuracy}%</p>
        </div>

        <div className="rounded-xl bg-emerald-950/60 border border-emerald-800/50 px-3 py-2.5">
          <div className="flex items-center justify-between text-[11px] text-emerald-300">
            <span>আজকের সিঙ্ক</span>
            <Mic className="w-3.5 h-3.5 text-emerald-400" />
          </div>
          <p className="text-xl font-bold text-emerald-200 mt-0.5">{syncedToday}</p>
        </div>
      </div>

      {/* Compact Live Leaderboard */}
      <div className="p-4 space-y-2">
        <div className="flex items-center justify-between text-[11px] font-semibold text-emerald-200 px-1">
          <span className="inline-flex items-center gap-1.5">
            <Award className="w-3.5 h-3.5 text-amber-400" /> শীর্ষ তিলাওয়াতকারী (লিডারবোর্ড)
          </span>
          <span className="text-emerald-400">অটো আপডেট</span>
        </div>

        <div className="space-y-1.5">
          {leaders.map((row, idx) => {
            const isHighlighted = row.id === highlightId;
            return (
              <div
                key={row.id}
                className={`rounded-xl px-3.5 py-2 flex items-center justify-between gap-2 border transition-all duration-500 ${
                  isHighlighted
                    ? "bg-emerald-800/70 border-amber-400/60 scale-[1.01]"
                    : "bg-emerald-950/50 border-emerald-800/40"
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <span
                    className={`w-6 h-6 rounded-md text-xs font-bold flex items-center justify-center shrink-0 ${
                      idx === 0 ? "bg-amber-400 text-emerald-950" : "bg-emerald-900 text-emerald-200"
                    }`}
                  >
                    {idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="text-xs font-bold text-white truncate">{row.name}</p>
                    <p className="text-[10px] text-emerald-300 truncate">
                      {row.surah} • {row.status}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3 shrink-0">
                  <span className="hidden sm:inline-flex items-center gap-1 text-[11px] font-semibold text-amber-300">
                    <Flame className="w-3 h-3" /> {row.streak} দিন
                  </span>
                  <div className="w-16">
                    <div className="flex justify-between text-[10px] font-bold mb-0.5">
                      <span className="text-emerald-200">স্কোর</span>
                      <span className="text-white">{row.score}%</span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-emerald-900 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-amber-400 transition-all duration-500"
                        style={{ width: `${row.score}%` }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Compact Footer */}
      <div className="px-5 py-2.5 bg-emerald-950/60 border-t border-emerald-800/70 flex items-center justify-between text-[11px] text-emerald-200">
        <span className="inline-flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          এআই ইঞ্জিন সচল • সিঙ্ক #{1040 + tick}
        </span>
        <span className="text-amber-300 font-semibold">১৬ কিলোহার্টজ+</span>
      </div>
    </div>
  );
}