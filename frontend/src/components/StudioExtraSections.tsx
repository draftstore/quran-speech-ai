"use client";

import { useState } from "react";
import {
  Award,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Headphones,
  Heart,
  Mic,
  ShieldCheck,
  Sliders,
  Sparkles,
  Target,
  Volume2,
} from "lucide-react";

const WAQF_SIGNS = [
  { sign: "مـ", name: "ওয়াকফে লাযিম", rule: "এখানে অবশ্যই থামতে হবে; না থামলে অর্থ বদলে যাওয়ার আশঙ্কা থাকে।" },
  { sign: "لا", name: "লা-তাক্বিফ", rule: "এখানে থামা উচিত নয়; পরবর্তী শব্দের সাথে মিলিয়ে পড়ুন।" },
  { sign: "ج", name: "ওয়াকফে জায়িয", rule: "এখানে থামা এবং না থামা—উভয়ই সমানভাবে বৈধ।" },
  { sign: "ط", name: "ওয়াকফে মুত্বলাক্ব", rule: "এখানে থামা উত্তম, কারণ বাক্যের অর্থ পূর্ণ হয়েছে।" },
  { sign: "قلى", name: "আল-ওয়াকফু আওলা", rule: "এখানে থেমে পড়া উত্তম, তবে মিলিয়ে পড়াও জায়েজ।" },
  { sign: "صلى", name: "আল-ওয়াসলু আওলা", rule: "এখানে না থেমে মিলিয়ে পড়া উত্তম, তবে থামাও জায়েজ।" },
];

const STUDIO_FAQS = [
  {
    q: "মাইক্রোফোন কাজ না করলে কী করব?",
    a: "ব্রাউজারের অ্যাড্রেস বারের বাম পাশে থাকা লক বা মাইক আইকনে ক্লিক করে Microphone Permission 'Allow' করে দিন এবং পেজটি রিফ্রেশ করুন।",
  },
  {
    q: "রেকর্ডিংয়ের সময় ইন্টারনেট চলে গেলে কি অডিও হারিয়ে যাবে?",
    a: "না। প্রতি ৫ সেকেন্ড পরপর অডিও চাংক ব্যাকগ্রাউন্ডে সেভ হয়, তাই পূর্ববর্তী সব অংশ নিরাপদে সংরক্ষিত থাকে।",
  },
  {
    q: "কোন ধরনের অডিও ফাইল আপলোড করা যাবে?",
    a: "সর্বোচ্চ ৫০ মেগাবাইট পর্যন্ত .mp3, .wav, .m4a অথবা .webm ফরম্যাটের পরিষ্কার অডিও আপলোড করতে পারবেন।",
  },
];

export function StudioExtraSections() {
  const [activeWaqf, setActiveWaqf] = useState(0);
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [checkedTips, setCheckedTips] = useState<number[]>([0]);

  function toggleTip(idx: number) {
    setCheckedTips((prev) => (prev.includes(idx) ? prev.filter((i) => i !== idx) : [...prev, idx]));
  }

  return (
    <div className="w-full space-y-16 pt-12 pb-20">
      {/* ১. লাইভ তাজউইদ বিশ্লেষণ মেট্রিক্স (Primary Gradient Cards) */}
      <section className="w-full">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
            এআই বিশ্লেষণ ওভারভিউ
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            আপনার তিলাওয়াতের ৪টি মূল মানদণ্ড
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            আমাদের অডিও ইঞ্জিন প্রতিটি রেকর্ডিংয়ে নিচের চারটি দিক বিশ্লেষণ করে আপনাকে নির্ভুল ফিডব্যাক দেয়।
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {[
            { title: "মাখরাজ বিশুদ্ধতা", val: "৯৬%", sub: "হরফের সঠিক উচ্চারণস্থল", icon: Mic },
            { title: "গুন্নাহ ও মাদ্দ", val: "৯৩%", sub: "নাসিক্য ধ্বনি ও টানের পরিমাপ", icon: Volume2 },
            { title: "অডিও স্পষ্টতা", val: "স্টুডিও ক্লিয়ার", sub: "নয়েজ-মুক্ত ১৬ কিলোহার্টজ ইনপুট", icon: Headphones },
            { title: "ধারাবাহিক ছন্দ", val: "সুবিন্যস্ত", sub: "ওয়াকফ ও বিরতির সঠিকতা", icon: Sliders },
          ].map((m) => {
            const Icon = m.icon;
            return (
              <div
                key={m.title}
                className="rounded-2xl bg-gradient-to-br from-[#064E3B] via-[#054434] to-[#022C22] text-white border border-emerald-700/50 p-6 shadow-md hover:shadow-2xl hover:-translate-y-1 transition-all duration-300"
              >
                <div className="w-11 h-11 rounded-xl bg-white/15 text-amber-300 border border-white/15 flex items-center justify-center mb-4">
                  <Icon className="w-5 h-5" />
                </div>
                <p className="text-xs font-semibold text-emerald-200/90">{m.title}</p>
                <p className="text-2xl font-bold text-white mt-1">{m.val}</p>
                <p className="text-xs text-emerald-100/80 mt-1.5">{m.sub}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* ২. ইন্টারঅ্যাক্টিভ ওয়াকফ (থামার চিহ্ন) গাইড (Hover-to-Green) */}
      <section className="w-full rounded-3xl bg-white border border-slate-200/80 p-8 sm:p-10 shadow-sm">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#D97706]">
            তাৎক্ষণিক তিলাওয়াত সহায়িকা
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            কুরআনে থামার চিহ্ন (ওয়াকফ) চিনে নিন
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            যেকোনো আরবি চিহ্নের ওপর মাউস রাখুন (হোভার করুন) এবং জেনে নিন তিলাওয়াতের সময় সেখানে থামবেন নাকি মিলিয়ে পড়বেন।
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-6">
          {WAQF_SIGNS.map((w, idx) => (
            <button
              key={w.name}
              type="button"
              onMouseEnter={() => setActiveWaqf(idx)}
              onFocus={() => setActiveWaqf(idx)}
              onClick={() => setActiveWaqf(idx)}
              className="group rounded-2xl py-4 px-3 border border-slate-200/90 bg-[#FAFAF8] text-slate-800 text-center transition-all duration-300 hover:bg-gradient-to-br hover:from-[#064E3B] hover:via-[#054434] hover:to-[#022C22] hover:text-white hover:border-[#064E3B] hover:shadow-lg hover:-translate-y-1 cursor-pointer"
            >
              <span className="block text-2xl font-serif font-bold mb-1 group-hover:text-amber-300 transition-colors">
                {w.sign}
              </span>
              <span className="text-xs font-semibold">{w.name}</span>
            </button>
          ))}
        </div>

        <div className="rounded-2xl bg-gradient-to-r from-[#064E3B] via-[#054434] to-[#022C22] text-white border border-emerald-700/50 p-5 flex items-center gap-4 shadow-sm">
          <div className="w-12 h-12 rounded-xl bg-white/15 border border-white/15 text-amber-300 font-serif text-2xl font-bold flex items-center justify-center shrink-0">
            {WAQF_SIGNS[activeWaqf].sign}
          </div>
          <div>
            <h3 className="text-base font-bold text-white">{WAQF_SIGNS[activeWaqf].name}</h3>
            <p className="text-sm text-emerald-100/90 mt-0.5">{WAQF_SIGNS[activeWaqf].rule}</p>
          </div>
        </div>
      </section>

      {/* ৩. রেকর্ডিংয়ের আগে ৩টি প্রস্তুতি চেকলিস্ট (Primary Gradient Cards) */}
      <section className="w-full">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
            নিখুঁত অডিওর জন্য
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            তিলাওয়াত শুরুর আগে দ্রুত চেকলিস্ট
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            সবচেয়ে পরিষ্কার রেকর্ডিং ও নির্ভুল এআই বিশ্লেষণের জন্য নিচের ধাপগুলো নিশ্চিত করে টিক দিন।
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {[
            { title: "নীরব পরিবেশ নির্বাচন", desc: "ফ্যান বা বাইরের কোলাহল কমিয়ে শান্ত ঘরে বসুন যাতে কণ্ঠ স্পষ্ট ধরা পড়ে।" },
            { title: "মাইক্রোফোনের সঠিক দূরত্ব", desc: "মুখ থেকে ৬–৮ ইঞ্চি দূরে মাইক্রোফোন বা মোবাইল রাখুন, খুব কাছে নেবেন না।" },
            { title: "ধীর ও স্পষ্ট তিলাওয়াত", desc: "তাড়াহুড়ো না করে প্রতিটি হরফ ও ওয়াকফ স্পষ্ট করে স্বাভাবিক গতিতে পড়ুন।" },
          ].map((tip, idx) => {
            const done = checkedTips.includes(idx);
            return (
              <button
                key={tip.title}
                type="button"
                onClick={() => toggleTip(idx)}
                className={`text-left rounded-2xl p-6 bg-gradient-to-br from-[#064E3B] via-[#054434] to-[#022C22] text-white border transition-all duration-300 shadow-md hover:shadow-2xl hover:-translate-y-1 cursor-pointer ${
                  done ? "border-amber-400/80 ring-2 ring-amber-400/30" : "border-emerald-700/50"
                }`}
              >
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-white/15 text-amber-300 border border-white/15">
                    ধাপ ০{idx + 1}
                  </span>
                  <CheckCircle2 className={`w-5 h-5 transition-colors ${done ? "text-amber-300" : "text-emerald-300/40"}`} />
                </div>
                <h3 className="text-base font-bold text-white mb-1.5">{tip.title}</h3>
                <p className="text-sm leading-relaxed text-emerald-100/85">
                  {tip.desc}
                </p>
              </button>
            );
          })}
        </div>
      </section>

      {/* ৪. সূরা অগ্রগতি ট্র্যাকার */}
      <section className="w-full rounded-3xl bg-white border border-slate-200/80 p-8 sm:p-10 shadow-sm">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
            আপনার লক্ষ্য ও অগ্রগতি
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            জনপ্রিয় সূরা অনুশীলন রোডম্যাপ
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            নামাজে নিয়মিত পঠিত সূরাগুলো দিয়ে শুরু করুন এবং ধাপে ধাপে পুরো আম্মাপারা সম্পন্ন করুন।
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
          {[
            { name: "সূরা আল-ফাতিহা", ayahs: "৭ আয়াত", level: "প্রাথমিক (আবশ্যিক)", pct: 100 },
            { name: "সূরা আল-ইখলাস – নাস", ayahs: "শেষ ৩ সূরা", level: "সহজ অনুশীলন", pct: 75 },
            { name: "সূরা আন-নাবা", ayahs: "৪০ আয়াত", level: "আম্মাপারা শুরু", pct: 35 },
            { name: "সম্পূর্ণ আম্মাপারা", ayahs: "৩৭ সূরা • ৫৬৪ আয়াত", level: "দীর্ঘমেয়াদী লক্ষ্য", pct: 15 },
          ].map((item) => (
            <div key={item.name} className="rounded-2xl bg-[#FAFAF8] border border-slate-200/80 p-5 space-y-3 hover:border-[#064E3B]/50 transition">
              <div className="flex items-center justify-between">
                <BookOpen className="w-5 h-5 text-[#064E3B]" />
                <span className="text-xs font-bold text-[#064E3B]">{item.pct}%</span>
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">{item.name}</h3>
                <p className="text-xs text-slate-500 mt-0.5">{item.ayahs} • {item.level}</p>
              </div>
              <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                <div className="h-full rounded-full bg-[#064E3B]" style={{ width: `${item.pct}%` }} />
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ৫. তিলাওয়াতের আদব ও সুন্নাহ */}
      <section className="w-full">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#D97706]">
            আধ্যাত্মিক প্রস্তুতি
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            কুরআন তিলাওয়াতের ৪টি গুরুত্বপূর্ণ আদব
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            কুরআন শুধু পাঠের বিষয় নয়, এটি আল্লাহর কালাম—তাই আদব বজায় রেখে তিলাওয়াত করলে বরকত বহুগুণ বাড়ে।
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {[
            { title: "পবিত্রতা ও ওযু", desc: "সম্ভব হলে ওযু অবস্থায় কিবলামুখী হয়ে প্রশান্ত মনে তিলাওয়াত করুন।" },
            { title: "আউযুবিল্লাহ ও বিসমিল্লাহ", desc: "তিলাওয়াত শুরুর আগে শয়তানের ওয়াসওয়াসা থেকে আশ্রয় চেয়ে শুরু করুন।" },
            { title: "অর্থের প্রতি মনোযোগ", desc: "প্রতিটি আয়াতের নিচে থাকা বাংলা অনুবাদ পড়ে আল্লাহর বাণী অনুধাবন করুন।" },
            { title: "সুললিত ও ধীর কণ্ঠ", desc: "তাড়াহুড়ো না করে সুন্দর সুরে ও বিনয়ের সাথে তিলাওয়াত করার চেষ্টা করুন।" },
          ].map((a) => (
            <div
              key={a.title}
              className="rounded-2xl bg-gradient-to-br from-[#064E3B] via-[#054434] to-[#022C22] text-white p-6 border border-emerald-700/50 shadow-md hover:shadow-2xl hover:-translate-y-1 transition-all duration-300"
            >
              <Heart className="w-5 h-5 text-amber-300 mb-3" />
              <h3 className="text-base font-bold mb-1.5">{a.title}</h3>
              <p className="text-sm text-emerald-100/85 leading-relaxed">{a.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ৬. সাপ্তাহিক তিলাওয়াত ব্যাজ ও চ্যালেঞ্জ */}
      <section className="w-full rounded-3xl bg-white border border-slate-200/80 p-8 sm:p-10 shadow-sm">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
            অনুপ্রেরণা ও ধারাবাহিকতা
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            সাপ্তাহিক চ্যালেঞ্জ ও অর্জনসমূহ
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            নিয়মিত অনুশীলনের মাধ্যমে ব্যাজ অর্জন করুন এবং নিজের তিলাওয়াতের ধারাবাহিকতা ধরে রাখুন।
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {[
            { icon: Target, title: "৭ দিনের ধারাবাহিকতা", desc: "টানা ৭ দিন অন্তত ৫ মিনিট করে তিলাওয়াত সিঙ্ক করুন।", badge: "সক্রিয় চ্যালেঞ্জ" },
            { icon: Award, title: "সূরা ফাতিহা মাস্টার", desc: "সূরা ফাতিহার ৭টি আয়াত ৯৫%+ স্পষ্টতায় রেকর্ড করুন।", badge: "স্বর্ণ ব্যাজ" },
            { icon: Sparkles, title: "আম্মাপারা অভিযাত্রী", desc: "আম্মাপারার প্রথম ১০টি সূরা সফলভাবে সম্পন্ন করুন।", badge: "পরবর্তী লক্ষ্য" },
          ].map((c) => {
            const Icon = c.icon;
            return (
              <div key={c.title} className="rounded-2xl bg-[#FAFAF8] border border-slate-200/80 p-6 flex flex-col justify-between gap-4 hover:border-[#064E3B]/50 transition">
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className="w-10 h-10 rounded-xl bg-emerald-100/80 text-[#064E3B] flex items-center justify-center">
                      <Icon className="w-5 h-5" />
                    </div>
                    <span className="text-[11px] font-bold px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                      {c.badge}
                    </span>
                  </div>
                  <h3 className="text-base font-bold text-slate-900">{c.title}</h3>
                  <p className="text-sm text-slate-600 mt-1">{c.desc}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* ৭. স্টুডিও প্রশ্নোত্তর */}
      <section className="w-full">
        <div className="text-left max-w-3xl mb-8">
          <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
            সাহায্য ও সমাধান
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mt-1.5">
            স্টুডিও ব্যবহার সম্পর্কে সাধারণ প্রশ্ন
          </h2>
          <p className="text-sm sm:text-base text-slate-600 mt-2">
            মাইক্রোফোন, অটো-সিঙ্ক বা ফাইল আপলোড সংক্রান্ত যেকোনো সমস্যার তাৎক্ষণিক সমাধান।
          </p>
        </div>

        <div className="w-full space-y-3">
          {STUDIO_FAQS.map((item, idx) => {
            const isOpen = openFaq === idx;
            return (
              <div key={item.q} className="rounded-2xl bg-white border border-slate-200/90 overflow-hidden">
                <button
                  type="button"
                  onClick={() => setOpenFaq(isOpen ? null : idx)}
                  className="w-full px-6 py-4 flex items-center justify-between text-left font-bold text-slate-900 text-sm sm:text-base"
                >
                  <span>{item.q}</span>
                  <ChevronDown className={`w-5 h-5 text-slate-500 transition-transform ${isOpen ? "rotate-180 text-[#064E3B]" : ""}`} />
                </button>
                {isOpen && (
                  <div className="px-6 pb-4 text-sm text-slate-600 border-t border-slate-100 pt-3">
                    {item.a}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* নিরাপত্তা ব্যাজ */}
      <div className="rounded-2xl bg-emerald-50/70 border border-emerald-200/80 px-6 py-4 flex flex-wrap items-center justify-between gap-3 text-xs font-semibold text-emerald-950">
        <span className="inline-flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-[#064E3B]" />
          আপনার প্রতিটি তিলাওয়াত এনক্রিপ্টেড অবস্থায় নিরাপদে সংরক্ষিত হয়।
        </span>
        <span>কুরআনএআই স্টুডিও v2.0</span>
      </div>
    </div>
  );
}