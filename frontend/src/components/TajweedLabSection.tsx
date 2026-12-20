"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Sparkles, Volume2, XCircle } from "lucide-react";

const TAJWEED_RULES = [
  {
    id: "makhraj",
    title: "মাখরাজ (সঠিক উচ্চারণস্থল)",
    short: "হলক ও জিহ্বার নিখুঁত অবস্থান",
    arabic: "قُلْ هُوَ اللَّهُ أَحَدٌ",
    highlight: "ق (ক্বফ) বনাম ك (কাফ)",
    desc: "আরবি প্রতিটি হরফের নির্দিষ্ট উচ্চারণস্থল রয়েছে। সামান্য পরিবর্তনেই শব্দের অর্থ বদলে যেতে পারে।",
    mistake: "সাধারণ ক-এর মতো 'কুল' পড়া (অর্থ পরিবর্তনের ঝুঁকি থাকে)।",
    correct: "জিহ্বার গোড়া ওপরের তালুর সাথে লাগিয়ে গভীরভাবে 'ক্বুল' উচ্চারণ করা।",
    aiNote: "কুরআনএআই স্পিচ ইঞ্জিন আপনার কণ্ঠের ফ্রিকোয়েন্সি বিশ্লেষণ করে মাখরাজের পার্থক্য শনাক্ত করে।",
  },
  {
    id: "ghunnah",
    title: "গুন্নাহ (নাসিক্য ধ্বনি)",
    short: "নাকের বাঁশি থেকে ২ হরকত টান",
    arabic: "إِنَّ الْإِنْسَانَ لَفِي خُسْرٍ",
    highlight: "نّ (তাশদীদযুক্ত নূন)",
    desc: "নূন বা মীমে তাশদীদ থাকলে নাকের বাঁশি থেকে মধুর সুরে ১ আলিফ পরিমাণ গুন্নাহ করে পড়া ওয়াজিব।",
    mistake: "তাড়াহুড়ো করে গুন্নাহ না টেনে সরাসরি 'ইন্না' পড়ে চলে যাওয়া।",
    correct: "নাকের সুরে প্রায় ১ সেকেন্ড স্থির রেখে 'ইন্‌-নাল ইনসান' পড়া।",
    aiNote: "আমাদের অডিও মডেল নাসিক্য ধ্বনির সময়কাল (মিলিসেকেন্ডে) পরিমাপ করে সঠিকতা যাচাই করে।",
  },
  {
    id: "madd",
    title: "মাদ্দ (টেনে পড়া)",
    short: "সঠিক পরিমাপে স্বর দীর্ঘ করা",
    arabic: "وَلَا الضَّالِّينَ",
    highlight: "الضَّالِّينَ (মাদ্দে লাযিম)",
    desc: "মাদ্দের হরফের পর তাশদীদ বা হামযাহ থাকলে নিয়ম অনুযায়ী ৩ থেকে ৪ আলিফ টেনে পড়তে হয়।",
    mistake: "টান কমিয়ে দ্রুত 'দোয়াল্লীন' বলে শেষ করে দেওয়া।",
    correct: "সমান ছন্দে ৪ আলিফ পরিমাণ টেনে 'দোয়া~~~ল্লীন' উচ্চারণ করা।",
    aiNote: "প্রতিটি স্বরবর্ণের দৈর্ঘ্য ও ছন্দ রিয়েল-টাইম ওয়েভফর্মের মাধ্যমে ট্র্যাক করা হয়।",
  },
  {
    id: "qalqalah",
    title: "ক্বলক্বলাহ (প্রতিধ্বনি)",
    short: "৫টি হরফে মৃদু প্রতিধ্বনি",
    arabic: "قُلْ أَعُوذُ بِرَبِّ الْفَلَقِ",
    highlight: "ق (সাকিনযুক্ত ক্বফ)",
    desc: "ক্বফ, ত্ব, বা, জীম ও দাল—এই ৫টি হরফে সাকিন বা ওয়াকফ হলে হালকা প্রতিধ্বনি করে পড়তে হয়।",
    mistake: "শব্দ থামিয়ে দিয়ে কোনো প্রতিধ্বনি ছাড়াই 'ফালাক' পড়া।",
    correct: "মাখরাজে ধাক্কা দিয়ে পরিষ্কার প্রতিধ্বনিসহ 'ফালাক্ব' উচ্চারণ করা।",
    aiNote: "অডিওর শেষ অংশে ক্বলক্বলার ধাক্কা (Plosive Burst) শনাক্ত করে তাৎক্ষণিক ফিডব্যাক দেয়।",
  },
];

export function TajweedLabSection() {
  const [selectedId, setSelectedId] = useState("makhraj");
  const active = TAJWEED_RULES.find((r) => r.id === selectedId) || TAJWEED_RULES[0];

  return (
    <section className="w-full bg-white border-y border-slate-200/80 py-20 px-6 sm:px-10 lg:px-16">
      {/* Left-aligned Heading, Subheading & Description */}
      <div className="text-left max-w-3xl mb-12">
        <span className="text-xs font-bold uppercase tracking-widest text-[#D97706]">
          ইন্টারঅ্যাক্টিভ তাজউইদ ল্যাব
        </span>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
          সাধারণ ভুলগুলো চিনুন, শুদ্ধ তাজউইদ আয়ত্ত করুন
        </h2>
        <p className="text-slate-600 mt-3 text-base">
          প্রতিটি তাজউইদের নিয়মে ক্লিক করে দেখুন সাধারণত কোথায় ভুল হয়, শুদ্ধ পদ্ধতি কী এবং আমাদের এআই ইঞ্জিন কীভাবে সেটি শনাক্ত করে।
        </p>
      </div>

      {/* Full-width Interactive Split Panel */}
      <div className="w-full grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Left: 4 Interactive Rule Selector Cards */}
        <div className="lg:col-span-4 flex flex-col gap-3">
          {TAJWEED_RULES.map((rule) => {
            const isActive = rule.id === selectedId;
            return (
              <button
                key={rule.id}
                type="button"
                onClick={() => setSelectedId(rule.id)}
                className={`w-full text-left rounded-2xl p-5 border transition-all duration-200 ${
                  isActive
                    ? "bg-[#064E3B] text-white border-[#064E3B] shadow-lg"
                    : "bg-[#FAFAF8] text-slate-900 border-slate-200/90 hover:border-[#064E3B]/50 hover:bg-emerald-50/40"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-base font-bold">{rule.title}</span>
                  <Volume2 className={`w-4 h-4 shrink-0 ${isActive ? "text-amber-300" : "text-[#064E3B]"}`} />
                </div>
                <p className={`text-xs mt-1 ${isActive ? "text-emerald-100/90" : "text-slate-500"}`}>
                  {rule.short}
                </p>
              </button>
            );
          })}
        </div>

        {/* Right: Active Rule Interactive Breakdown */}
        <div className="lg:col-span-8 rounded-3xl bg-[#FAFAF8] border border-slate-200/90 p-7 sm:p-10 flex flex-col justify-between gap-6">
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100/80 px-3.5 py-1 text-xs font-bold text-[#064E3B]">
                মূল ফোকাস: {active.highlight}
              </span>
              <span className="text-xs font-semibold text-slate-500">উসমানী উদাহরণ</span>
            </div>

            <div className="rounded-2xl bg-white border border-slate-200/80 p-6 text-right">
              <p dir="rtl" className="text-3xl sm:text-4xl font-serif text-slate-900 leading-loose">
                {active.arabic}
              </p>
            </div>

            <p className="text-sm sm:text-base text-slate-700 leading-relaxed">{active.desc}</p>

            {/* Mistake vs Correct Comparison */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="rounded-2xl bg-red-50/70 border border-red-200/80 p-5">
                <div className="flex items-center gap-2 text-xs font-bold text-red-700 mb-2">
                  <XCircle className="w-4 h-4" /> সাধারণ ভুল
                </div>
                <p className="text-sm text-red-950/90 leading-relaxed">{active.mistake}</p>
              </div>

              <div className="rounded-2xl bg-emerald-50/80 border border-emerald-200/80 p-5">
                <div className="flex items-center gap-2 text-xs font-bold text-[#064E3B] mb-2">
                  <CheckCircle2 className="w-4 h-4" /> শুদ্ধ উচ্চারণ
                </div>
                <p className="text-sm text-emerald-950/90 leading-relaxed">{active.correct}</p>
              </div>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-5 border-t border-slate-200/80">
            <div className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
              <Sparkles className="w-4 h-4 text-[#D97706] shrink-0" />
              <span>{active.aiNote}</span>
            </div>
            <Link
              href="/studio"
              className="inline-flex items-center gap-1.5 text-sm font-bold text-[#064E3B] hover:underline shrink-0"
            >
              স্টুডিওতে অনুশীলন করুন <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}