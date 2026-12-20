"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  GraduationCap,
  HeartHandshake,
  Mic,
  Radio,
  Scale,
  ShieldCheck,
  Sparkles,
  Target,
  User,
} from "lucide-react";
import { LiveHeroDashboard } from "@/components/LiveHeroDashboard";
import { TajweedLabSection } from "@/components/TajweedLabSection";
import { apiFetch } from "@/lib/api";

const PIPELINE_STEPS = [
  {
    badge: "ধাপ ০১",
    title: "হ্যান্ডস-ফ্রি স্টুডিও রেকর্ডিং",
    desc: "মাইক্রোফোনে একবার ট্যাপ করে স্বাভাবিকভাবে তিলাওয়াত শুরু করুন। কোনো ম্যানুয়াল সাবমিট বাটন বা বাড়তি ঝামেলা নেই — সম্পূর্ণ মনোযোগ থাকবে শুধু কুরআনে।",
    metric: "উচ্চমানের ১৬ কিলোহার্টজ+ স্টুডিও অডিও",
    icon: Mic,
  },
  {
    badge: "ধাপ ০২",
    title: "প্রতি ৫ সেকেন্ডে অটো-সিঙ্ক",
    desc: "আপনার তিলাওয়াত প্রতি ৫ সেকেন্ড পরপর ব্যাকগ্রাউন্ডে নিরাপদে আমাদের ক্লাউড ডেটাবেজে সংরক্ষিত হয়। ইন্টারনেট ধীর হলেও কোনো অডিও হারায় না।",
    metric: "শূন্য ডেটা লস গ্যারান্টি",
    icon: Radio,
  },
  {
    badge: "ধাপ ০৩",
    title: "এআই তাজউইদ ও উস্তাদ যাচাইকরণ",
    desc: "আধুনিক স্পিচ মডেল ও অভিজ্ঞ হাফেজ-ক্বারীদের সমন্বয়ে তৈরি আমাদের সিস্টেম আপনার মাখরাজ, গুন্নাহ ও তাজউইদ নিখুঁতভাবে মূল্যায়নের জন্য প্রস্তুত।",
    metric: "এআই + অভিজ্ঞ উস্তাদ সমর্থিত",
    icon: Cpu,
  },
];

const PURPOSE_TABS = [
  {
    id: "dunya",
    label: "দুনিয়ার সুন্দর জীবন",
    icon: HeartHandshake,
    heading: "মানসিক প্রশান্তি, শৃঙ্খলা ও বরকতময় জীবনের পূর্ণাঙ্গ পথনির্দেশ",
    quote: "জেনে রেখো, আল্লাহর স্মরণেই অন্তরসমূহ প্রশান্তি লাভ করে। (সূরা আর-রা'দ ১৩:২৮)",
    points: [
      "ব্যস্ত ও দুশ্চিন্তাগ্রস্ত আধুনিক জীবনে কুরআন তিলাওয়াত মনে গভীর প্রশান্তি (সাকীনাহ) এনে দেয়।",
      "প্রতিদিন মাত্র ৫–১০ মিনিট তিলাওয়াত আপনার পরিবার, পড়াশোনা ও কর্মজীবনে শৃঙ্খলা ও বরকত বাড়ায়।",
      "সঠিক জীবনদর্শন ও নৈতিক চরিত্র গঠনে কুরআনের চেয়ে বড় কোনো শিক্ষক পৃথিবীতে নেই।",
    ],
  },
  {
    id: "akhirah",
    label: "আখিরাতের মহাপুরস্কার",
    icon: Scale,
    heading: "কিয়ামতের কঠিন দিনে আপনার সুপারিশকারী ও মর্যাদা বৃদ্ধির মাধ্যম",
    quote: "তোমরা কুরআন পাঠ করো, কারণ কিয়ামতের দিন এটি তার পাঠকারীদের জন্য সুপারিশকারী হয়ে উপস্থিত হবে। (সহীহ মুসলিম)",
    points: [
      "কুরআনের প্রতিটি অক্ষর তিলাওয়াতে ১০টি করে নেকি — আর কষ্ট করে শিখতে গেলে রয়েছে দ্বিগুণ সওয়াব।",
      "কিয়ামতের দিন কুরআন পাঠকারীকে বলা হবে: 'পড়তে থাকো এবং জান্নাতের উচ্চস্তরে আরোহণ করতে থাকো।' ",
      "কবরের অন্ধকারে আলো এবং হাশরের মাঠে আপনার পক্ষে শক্তিশালী সাক্ষী হয়ে দাঁড়াবে এই কুরআন।",
    ],
  },
  {
    id: "neglect",
    label: "কুরআন না শেখার পরিণতি",
    icon: AlertTriangle,
    heading: "কুরআনকে পরিত্যাগ করার ভয়াবহ ক্ষতি থেকে নিজেকে বাঁচান",
    quote: "আর রাসূল (সা.) বলবেন, হে আমার প্রতিপালক! নিশ্চয়ই আমার সম্প্রদায় এই কুরআনকে পরিত্যাজ্য গণ্য করেছিল। (সূরা আল-ফুরকান ২৫:৩০)",
    points: [
      "কুরআন না শেখা ও তিলাওয়াত থেকে দূরে থাকা অন্তরকে কঠিন করে দেয় এবং জীবনের দিকভ্রষ্টতা বাড়ায়।",
      "আখিরাতে কুরআন হয় আপনার পক্ষে দলিল হবে, নতুবা আপনার বিপক্ষে দলিল হয়ে দাঁড়াবে।",
      "শুরু করার জন্য আপনাকে এখনই পারফেক্ট হতে হবে না — আজই সূরা ফাতিহা ও আম্মাপারা দিয়ে শুরু করলেই এই গাফিলতি থেকে মুক্তি মিলবে।",
    ],
  },
];

const ROADMAP_ITEMS = [
  {
    step: "০১",
    title: "অ্যাকাউন্ট খুলুন (৩০ সেকেন্ডে)",
    desc: "ব্যক্তিগত শিক্ষার্থী, মাদ্রাসা ছাত্র অথবা উস্তাদ হিসেবে সহজ ফর্ম পূরণ করে যুক্ত হোন।",
  },
  {
    step: "০২",
    title: "সূরা নির্বাচন ও হ্যান্ডস-ফ্রি পাঠ",
    desc: "সূরা ফাতিহা বা আম্মাপারার ৩৭টি সূরা থেকে যেকোনো সূরা বেছে নিয়ে মাইকে তিলাওয়াত করুন।",
  },
  {
    step: "০৩",
    title: "বাংলা উচ্চারণ ও অর্থ বুঝুন",
    desc: "প্রতিটি আয়াতের সাথে বিশুদ্ধ উসমানী আরবি, বাংলা উচ্চারণ এবং সহজ বঙ্গানুবাদ দেখুন।",
  },
  {
    step: "০৪",
    title: "নিয়মিত অগ্রগতি ও বিশুদ্ধতা অর্জন",
    desc: "আপনার সব তিলাওয়াত অটো-সেভ থাকবে, যাতে প্রতিদিন একটু একটু করে শুদ্ধতা বাড়াতে পারেন।",
  },
];

const SAMPLE_VERSES = [
  {
    surah: 1,
    name: "সূরা আল-ফাতিহা",
    ayahLabel: "সূরা ১ • আয়াত ১",
    translit: "বিসমিল্লাহির রাহমানির রাহীম",
    meaning: "পরম করুণাময় ও অসীম দয়ালু আল্লাহর নামে শুরু করছি।",
  },
  {
    surah: 78,
    name: "সূরা আন-নাবা",
    ayahLabel: "সূরা ৭৮ • আয়াত ১",
    translit: "'আম্মা ইয়াতাসাআলূন",
    meaning: "তারা পরস্পর কোন বিষয়ে জিজ্ঞাসাবাদ করছে?",
  },
  {
    surah: 103,
    name: "সূরা আল-আসর",
    ayahLabel: "সূরা ১০৩ • আয়াত ১",
    translit: "ওয়াল 'আসর",
    meaning: "সময়ের শপথ! নিশ্চয়ই মানুষ ক্ষতির মধ্যে নিমজ্জিত।",
  },
  {
    surah: 112,
    name: "সূরা আল-ইখলাস",
    ayahLabel: "সূরা ১১২ • আয়াত ১",
    translit: "ক্বুল হুওয়াল্লাহু আহাদ",
    meaning: "বলুন, তিনিই আল্লাহ, এক ও অদ্বিতীয়।",
  },
];

const FAQS = [
  {
    q: "প্রতিটি আয়াত পড়ার পর কি আলাদা করে সাবমিট বাটনে ক্লিক করতে হবে?",
    a: "না। কুরআনএআই সম্পূর্ণ হ্যান্ডস-ফ্রি। একবার মাইক্রোফোন চালু করলেই প্রতি ৫ সেকেন্ড পরপর আপনার তিলাওয়াত ব্যাকগ্রাউন্ডে অটো-সিঙ্ক হয়ে যাবে।",
  },
  {
    q: "কারা এই প্ল্যাটফর্মটি ব্যবহার করতে পারবেন?",
    a: "স্কুল-কলেজ ও বিশ্ববিদ্যালয়ের শিক্ষার্থী, চাকরিজীবী, গৃহিণী, প্রবীণ শিক্ষার্থী, মাদ্রাসার ছাত্র এবং অভিজ্ঞ হাফেজ ও উস্তাদ — সবার জন্যই আলাদা ব্যবস্থা রয়েছে।",
  },
  {
    q: "আমি কি আগে থেকে রেকর্ড করা অডিও ফাইল আপলোড করতে পারব?",
    a: "হ্যাঁ। তিলাওয়াত স্টুডিওর 'অডিও ফাইল আপলোড' ট্যাবে গিয়ে সর্বোচ্চ ৫০ মেগাবাইট পর্যন্ত যেকোনো .mp3 বা .wav ফাইল আপলোড করতে পারবেন।",
  },
  {
    q: "আমার তথ্য ও তিলাওয়াতের অডিও কি নিরাপদ থাকবে?",
    a: "শতভাগ নিরাপদ। আপনার অ্যাকাউন্ট, ফোন নাম্বার এবং অডিও রেকর্ড এনক্রিপ্টেড ক্লাউড ডেটাবেজে সুরক্ষিত থাকে।",
  },
];

export default function HomePage() {
  const [purposeTab, setPurposeTab] = useState("dunya");
  const [sampleIdx, setSampleIdx] = useState(0);
  const [dailyMinutes, setDailyMinutes] = useState(10);
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [liveArabic, setLiveArabic] = useState<Record<number, string>>({});

  useEffect(() => {
    [1, 78, 103, 112].forEach((s) => {
      apiFetch<{ verses: { textUthmani: string }[] }>(`/api/verses/surah/${s}`)
        .then((d) => {
          if (d.verses?.[0]?.textUthmani) {
            setLiveArabic((prev) => ({ ...prev, [s]: d.verses[0].textUthmani }));
          }
        })
        .catch(() => {});
    });
  }, []);

  const currentPurpose = PURPOSE_TABS.find((t) => t.id === purposeTab) || PURPOSE_TABS[0];
  const currentSample = SAMPLE_VERSES[sampleIdx];
  const monthlyAyahs = dailyMinutes * 2 * 30;
  const yearlyHours = Math.round((dailyMinutes * 365) / 60);

  return (
    <div className="min-h-screen bg-[#FAFAF8] text-slate-900 flex flex-col">
      
      <main className="flex-1">
        {/* ১. হিরো সেকশন (ফুল-উইডথ) */}
        <section className="w-full border-b border-slate-200/70 bg-gradient-to-b from-white via-[#FAFAF8] to-[#EEF5F0]">
          <div className="w-full px-6 sm:px-10 lg:px-16 py-10 lg:py-14 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            <div className="lg:col-span-6 space-y-6 text-left">
              <div className="inline-flex items-center gap-2 rounded-full bg-emerald-50 border border-emerald-200/80 px-4 py-1.5 text-xs font-semibold text-[#064E3B]">
                <Sparkles className="w-3.5 h-3.5 text-[#D97706]" />
                কৃত্রিম বুদ্ধিমত্তা নির্ভর শুদ্ধ কুরআন তিলাওয়াত ও তাজউইদ প্ল্যাটফর্ম
              </div>

              <h1 className="text-3xl sm:text-4xl lg:text-[44px] font-bold tracking-tight text-slate-900 leading-[1.22]">
                হ্যান্ডস-ফ্রি তিলাওয়াত করুন। <br />
                <span className="text-[#064E3B]">শুদ্ধ হোক প্রতিটি আয়াত।</span>
              </h1>

              <p className="text-base sm:text-lg text-slate-600 max-w-2xl leading-relaxed">
                সাধারণ শিক্ষার্থী, মাদ্রাসা ছাত্র এবং অভিজ্ঞ উস্তাদদের জন্য তৈরি এক অনন্য তিলাওয়াত স্টুডিও।
                কোনো সাবমিট বাটন ছাড়াই নির্বিঘ্নে তিলাওয়াত করুন এবং প্রতিদিন কুরআনের সাথে আপনার সম্পর্ক দৃঢ় করুন।
              </p>

              <div className="flex flex-wrap items-center gap-4 pt-2">
                <Link
                  href="/studio"
                  className="inline-flex items-center gap-2.5 rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white px-7 py-4 text-sm font-semibold shadow-md transition"
                >
                  <Mic className="w-4 h-4" /> এখনই তিলাওয়াত শুরু করুন <ArrowRight className="w-4 h-4" />
                </Link>
                <Link
                  href="/auth"
                  className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 px-7 py-4 text-sm font-semibold transition"
                >
                  বিনামূল্যে অ্যাকাউন্ট খুলুন
                </Link>
              </div>

              <div className="flex flex-wrap items-center gap-6 pt-3 text-xs font-semibold text-slate-600">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700" /> ৩৮টি সূরা ও ৫৭১টি আয়াত প্রস্তুত
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700" /> প্রতি ৫ সেকেন্ডে অটো-সিঙ্ক
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700" /> ১০০% বিনামূল্যে শুরু
                </span>
              </div>
            </div>

            <div className="lg:col-span-6 flex justify-center">
              <LiveHeroDashboard />
            </div>
          </div>
        </section>

        {/* ২. আমাদের সিস্টেম কীভাবে কাজ করে (ফুল-উইডথ + হোভার কালার চেঞ্জ) */}
        <section className="w-full px-6 sm:px-10 lg:px-16 py-20">
          <div className="text-left max-w-3xl mb-12">
            <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
              আধুনিক ও সহজ প্রযুক্তি
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              কুরআনএআই কীভাবে কাজ করে
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              প্রতিটি ধাপের ওপর মাউস রাখুন (হোভার করুন) এবং দেখুন কীভাবে সহজ অভিজ্ঞতার সাথে আধুনিক মেশিন লার্নিং অডিও সিস্টেম কাজ করে।
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {PIPELINE_STEPS.map((step) => {
              const Icon = step.icon;
              return (
                <div
                  key={step.badge}
                  className="group rounded-2xl p-8 border border-slate-200/90 bg-white text-slate-900 transition-all duration-300 hover:bg-[#064E3B] hover:text-white hover:border-[#064E3B] hover:shadow-2xl hover:-translate-y-1.5 cursor-pointer"
                >
                  <div className="flex items-center justify-between mb-6">
                    <span className="text-xs font-bold px-3.5 py-1.5 rounded-full bg-emerald-50 text-[#064E3B] group-hover:bg-white/15 group-hover:text-emerald-100 transition-colors">
                      {step.badge}
                    </span>
                    <Icon className="w-6 h-6 text-[#064E3B] group-hover:text-[#FBBF24] transition-colors" />
                  </div>
                  <h3 className="text-xl font-bold mb-3">{step.title}</h3>
                  <p className="text-sm leading-relaxed mb-6 text-slate-600 group-hover:text-emerald-100/90 transition-colors">
                    {step.desc}
                  </p>
                  <div className="text-xs font-semibold pt-4 border-t border-slate-100 text-emerald-800 group-hover:border-white/15 group-hover:text-[#FDE68A] transition-colors">
                    {step.metric}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* ৩. কুরআন শেখা কেন দুনিয়া ও আখিরাত বদলে দেয় (ফুল-উইডথ + বাম পাশে হেডিং, মাঝখানে কনটেন্ট) */}
        <section className="w-full bg-white border-y border-slate-200/80 py-20 px-6 sm:px-10 lg:px-16">
          <div className="text-left max-w-3xl mb-12">
            <span className="text-xs font-bold uppercase tracking-widest text-[#D97706]">
              প্রযুক্তির চেয়েও বড় উদ্দেশ্য
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              কুরআন শেখা কেন দুনিয়া ও আখিরাত বদলে দেয়
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              জানুন কীভাবে আল্লাহর কিতাব আপনার দুনিয়ার জীবনকে সুন্দর করে, আখিরাতে আপনার ঢাল হয়ে দাঁড়ায় এবং কুরআন না শেখার পরিণতি কী হতে পারে।
            </p>
          </div>

          <div className="flex flex-wrap justify-center gap-3 mb-10">
            {PURPOSE_TABS.map((t) => {
              const Icon = t.icon;
              const active = purposeTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setPurposeTab(t.id)}
                  className={`inline-flex items-center gap-2 px-6 py-3.5 rounded-xl text-sm font-semibold transition ${
                    active
                      ? "bg-[#064E3B] text-white shadow-md"
                      : "bg-slate-100 text-slate-700 hover:bg-emerald-50 hover:text-[#064E3B]"
                  }`}
                >
                  <Icon className="w-4 h-4" /> {t.label}
                </button>
              );
            })}
          </div>

          <div className="w-full rounded-3xl border border-slate-200/90 bg-[#FAFAF8] p-8 sm:p-12 shadow-sm">
            <h3 className="text-2xl font-bold text-slate-900 mb-5">{currentPurpose.heading}</h3>
            <blockquote className="rounded-2xl bg-emerald-950 text-emerald-50 p-6 text-sm sm:text-base italic border-l-4 border-[#F59E0B] mb-7">
              &ldquo;{currentPurpose.quote}&rdquo;
            </blockquote>
            <ul className="space-y-4">
              {currentPurpose.points.map((pt) => (
                <li key={pt} className="flex items-start gap-3 text-sm sm:text-base text-slate-700">
                  <CheckCircle2 className="w-5 h-5 text-[#064E3B] shrink-0 mt-0.5" />
                  <span>{pt}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* ৪. ইন্টারঅ্যাক্টিভ দৈনিক অভ্যাস ক্যালকুলেটর (মানুষকে কুরআন শিখতে আগ্রহী করার সেকশন) */}
        <section className="w-full px-6 sm:px-10 lg:px-16 py-20">
          <div className="text-left max-w-3xl mb-12">
            <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
              ছোট্ট অভ্যাস, বিশাল পরিবর্তন
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              প্রতিদিন মাত্র কয়েক মিনিটেই বদলে দিন আপনার বছর
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              নিচের স্লাইডারটি ঘুরিয়ে দেখুন — প্রতিদিন মাত্র ৫ থেকে ৩০ মিনিট কুরআন তিলাওয়াত করলে এক মাস ও এক বছরে আপনার কতটা অগ্রগতি হবে।
            </p>
          </div>

          <div className="w-full rounded-3xl bg-white border border-slate-200/90 p-8 sm:p-10 shadow-sm space-y-8">
            <div className="space-y-3">
              <div className="flex items-center justify-between text-sm font-bold text-slate-800">
                <span className="inline-flex items-center gap-2">
                  <Clock className="w-4 h-4 text-[#064E3B]" /> দৈনিক সময় নির্বাচন করুন
                </span>
                <span className="text-xl text-[#064E3B]">{dailyMinutes} মিনিট / দিন</span>
              </div>
              <input
                type="range"
                min={5}
                max={30}
                step={5}
                value={dailyMinutes}
                onChange={(e) => setDailyMinutes(Number(e.target.value))}
                className="w-full accent-[#064E3B] cursor-pointer"
              />
              <div className="flex justify-between text-xs text-slate-400 font-semibold">
                <span>৫ মিনিট</span>
                <span>১০ মিনিট</span>
                <span>১৫ মিনিট</span>
                <span>২০ মিনিট</span>
                <span>২৫ মিনিট</span>
                <span>৩০ মিনিট</span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-5 text-center">
              <div className="rounded-2xl bg-[#FAFAF8] border border-slate-200/80 p-6">
                <p className="text-3xl font-bold text-[#064E3B]">~{monthlyAyahs}টি</p>
                <p className="text-xs font-semibold text-slate-600 mt-1">আয়াত অনুশীলন (প্রতি মাসে)</p>
              </div>
              <div className="rounded-2xl bg-[#FAFAF8] border border-slate-200/80 p-6">
                <p className="text-3xl font-bold text-[#064E3B]">{yearlyHours} ঘণ্টা+</p>
                <p className="text-xs font-semibold text-slate-600 mt-1">কুরআনের সান্নিধ্য (প্রতি বছরে)</p>
              </div>
              <div className="rounded-2xl bg-emerald-50 border border-emerald-200/70 p-6">
                <p className="text-3xl font-bold text-[#D97706]">অগণিত</p>
                <p className="text-xs font-semibold text-emerald-900 mt-1">নেকি ও মানসিক প্রশান্তি</p>
              </div>
            </div>
          </div>
        </section>

        {/* ৫. ইন্টারঅ্যাক্টিভ লাইভ সূরা প্রিভিউ */}
        <section className="w-full bg-white border-y border-slate-200/80 py-20 px-6 sm:px-10 lg:px-16">
          <div className="text-left max-w-3xl mb-12">
            <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
              সরাসরি অভিজ্ঞতা নিন
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              ইন্টারঅ্যাক্টিভ সূরা প্রিভিউ
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              যেকোনো সূরা বেছে নিয়ে উসমানী আরবি, বাংলা উচ্চারণ ও অর্থ দেখুন — তারপর সরাসরি স্টুডিওতে তিলাওয়াত শুরু করুন।
            </p>
          </div>

          <div className="w-full space-y-6">
            <div className="flex flex-wrap justify-center gap-3">
              {SAMPLE_VERSES.map((v, idx) => (
                <button
                  key={v.surah}
                  type="button"
                  onClick={() => setSampleIdx(idx)}
                  className={`px-5 py-3 rounded-xl text-sm font-semibold border transition ${
                    sampleIdx === idx
                      ? "bg-[#064E3B] text-white border-[#064E3B] shadow-sm"
                      : "bg-[#FAFAF8] text-slate-700 border-slate-200 hover:border-emerald-700/50"
                  }`}
                >
                  {v.name}
                </button>
              ))}
            </div>

            <div className="rounded-3xl bg-[#FAFAF8] border p-8 sm:p-10 shadow-sm space-y-5 bg-gradient-to-br from-[#ECFDF5] via-[#F4FBF7] to-[#D1FAE5]/80 border-emerald-200/80 shadow-[0_20px_50px_-24px_rgba(6,78,59,0.14)]">
              <div className="flex items-center justify-between text-xs font-semibold text-emerald-800">
                <span className="px-3 py-1 rounded-full bg-emerald-100/70">{currentSample.ayahLabel}</span>
                <span>উসমানী হরফ</span>
              </div>
              <p dir="rtl" className="text-3xl sm:text-5xl font-serif leading-loose text-right text-slate-900">
                {liveArabic[currentSample.surah] || "আয়াত লোড হচ্ছে..."}
              </p>
              <div className="space-y-2 border-t border-slate-200/80 pt-5">
                <p className="text-base font-bold text-slate-800">{currentSample.translit}</p>
                <p className="text-sm text-slate-600">{currentSample.meaning}</p>
              </div>
              <div className="pt-2">
                <Link
                  href="/studio"
                  className="inline-flex items-center gap-2 text-sm font-bold text-[#064E3B] hover:underline"
                >
                  {currentSample.name} স্টুডিওতে তিলাওয়াত করুন <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* ৬. কুরআন শেখার ৪ ধাপের রোডম্যাপ */}
        <section className="w-full px-6 sm:px-10 lg:px-16 py-20">
          <div className="text-left max-w-3xl mb-12">
            <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
              সহজ যাত্রা
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              কীভাবে আপনার কুরআন শেখার যাত্রা শুরু করবেন
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              কোনো জটিলতা নেই — মাত্র ৪টি সহজ ধাপে আজই শুরু করুন আপনার নিয়মিত তিলাওয়াত অনুশীলন।
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {ROADMAP_ITEMS.map((item) => (
              <div
                key={item.step}
                className="rounded-2xl bg-gradient-to-br from-[#064E3B] via-[#054434] to-[#022C22] text-white border border-emerald-700/50 p-7 shadow-md hover:shadow-2xl hover:-translate-y-1 transition-all duration-300"
              >
                <div className="w-11 h-11 rounded-xl bg-white/15 text-amber-300 border border-white/15 font-bold text-lg flex items-center justify-center mb-5">
                  {item.step}
                </div>
                <h3 className="text-base font-bold text-white mb-2">{item.title}</h3>
                <p className="text-sm text-emerald-100/85 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </section>

        <TajweedLabSection />

        {/* ৭. সবার জন্য উন্মুক্ত (৩টি ভূমিকা) */}
        <section className="w-full bg-white border-y border-slate-200/80 py-20 px-6 sm:px-10 lg:px-16">
          <div className="text-left max-w-3xl mb-12">
            <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
              সবার জন্য সমন্বিত প্ল্যাটফর্ম
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              শিক্ষার্থী, মাদ্রাসা ও অভিজ্ঞ উস্তাদদের মিলনস্থল
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              আপনি যে স্তরেই থাকুন না কেন — কুরআনএআই আপনার প্রয়োজন অনুযায়ী সাজানো।
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {[
              {
                icon: User,
                title: "ব্যক্তিগত শিক্ষার্থী",
                desc: "বাসায় বা অফিসে বসে হ্যান্ডস-ফ্রি তিলাওয়াত অনুশীলন করুন, বাংলা উচ্চারণ দেখুন এবং নিজের অগ্রগতি ধরে রাখুন।",
              },
              {
                icon: BookOpen,
                title: "মাদ্রাসা শিক্ষার্থী",
                desc: "মাদ্রাসার কোড ব্যবহার করে যুক্ত হোন, পূর্ণ সূরা রেকর্ড করে জমা দিন এবং হিফজ ও নাজেরা চর্চা নিয়মিত রাখুন।",
              },
              {
                icon: GraduationCap,
                title: "অভিজ্ঞ উস্তাদ ও হাফেজ",
                desc: "শুদ্ধ তিলাওয়াতের রেফারেন্স অডিও যুক্ত করে আমাদের এআই মডেলকে সমৃদ্ধ করুন এবং শিক্ষার্থীদের পড়া যাচাই করুন।",
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.title}
                  className="rounded-2xl bg-gradient-to-br from-[#064E3B] via-[#054434] to-[#022C22] text-white border border-emerald-700/50 p-8 shadow-md hover:shadow-2xl hover:-translate-y-1 transition-all duration-300"
                >
                  <div className="w-12 h-12 rounded-xl bg-white/15 text-amber-300 border border-white/15 flex items-center justify-center mb-5">
                    <Icon className="w-6 h-6" />
                  </div>
                  <h3 className="text-lg font-bold text-white mb-2">{item.title}</h3>
                  <p className="text-sm text-emerald-100/85 leading-relaxed">{item.desc}</p>
                </div>
              );
            })}
          </div>
        </section>

        {/* ৮. সচরাচর জিজ্ঞাসিত প্রশ্ন (FAQ) */}
        <section className="w-full px-6 sm:px-10 lg:px-16 py-20">
          <div className="text-left max-w-3xl mb-10">
            <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
              আপনার প্রশ্নের উত্তর
            </span>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
              সচরাচর জিজ্ঞাসিত প্রশ্নোত্তর
            </h2>
            <p className="text-slate-600 mt-3 text-base">
              কুরআনএআই ব্যবহার সম্পর্কে সবচেয়ে সাধারণ প্রশ্নগুলোর সহজ উত্তর এখানে দেওয়া হলো।
            </p>
          </div>

          <div className="w-full space-y-3">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={item.q} className="rounded-2xl bg-white border border-slate-200/90 overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full px-6 py-5 flex items-center justify-between text-left font-bold text-slate-900 text-sm sm:text-base"
                  >
                    <span>{item.q}</span>
                    <ChevronDown
                      className={`w-5 h-5 text-slate-500 shrink-0 transition-transform ${
                        isOpen ? "rotate-180 text-[#064E3B]" : ""
                      }`}
                    />
                  </button>
                  {isOpen && (
                    <div className="px-6 pb-5 text-sm text-slate-600 leading-relaxed border-t border-slate-100 pt-3">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* শেষ আহ্বান (CTA) */}
        <section className="w-full px-6 sm:px-10 lg:px-16 pb-20">
          <div className="rounded-3xl bg-[#064E3B] text-white p-10 sm:p-14 text-center space-y-6 shadow-xl">
            <Target className="w-10 h-10 text-[#FBBF24] mx-auto" />
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight">
              আজই শুরু করুন আপনার দৈনিক কুরআন তিলাওয়াতের অভ্যাস
            </h2>
            <p className="text-emerald-100 max-w-2xl mx-auto text-sm sm:text-base">
              প্রতিদিন মাত্র ৫ মিনিটের মনোযোগী তিলাওয়াত আপনার জীবন ও আখিরাতকে আলোকিত করতে পারে।
            </p>
            <div className="flex flex-wrap justify-center gap-4 pt-2">
              <Link
                href="/studio"
                className="inline-flex items-center gap-2 rounded-xl bg-white text-[#064E3B] hover:bg-emerald-50 px-7 py-3.5 text-sm font-bold transition"
              >
                <Mic className="w-4 h-4" /> তিলাওয়াত স্টুডিও খুলুন
              </Link>
              <Link
                href="/contact"
                className="inline-flex items-center gap-2 rounded-xl border border-emerald-400/50 text-white hover:bg-white/10 px-7 py-3.5 text-sm font-semibold transition"
              >
                মাদ্রাসা পার্টনারশিপ করুন
              </Link>
            </div>
          </div>
        </section>
      </main>

      
    </div>
  );
}