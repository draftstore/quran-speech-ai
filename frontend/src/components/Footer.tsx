"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRight, CheckCircle2, Mail, MapPin, Mic, ShieldCheck } from "lucide-react";

export function Footer() {
  const pathname = usePathname();
  if (pathname?.startsWith("/admin")) return null;
  const [subEmail, setSubEmail] = useState("");
  const [subscribed, setSubscribed] = useState(false);
  const [year, setYear] = useState("");
  useEffect(() => {
    setYear(new Intl.NumberFormat("bn-BD", { useGrouping: false }).format(new Date().getFullYear()));
  }, []);

  function handleSubscribe(e: React.FormEvent) {
    e.preventDefault();
    if (!subEmail.trim()) return;
    setSubscribed(true);
    setSubEmail("");
  }

  return (
    <footer className="w-full bg-gradient-to-b from-[#043D2E] to-[#022C22] text-emerald-100 border-t border-emerald-800/70">
      <div className="w-full px-6 sm:px-10 lg:px-16 py-14 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-12 gap-10">
        {/* Brand & Mission */}
        <div className="lg:col-span-4 space-y-4">
          <Link href="/" className="inline-flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-white text-[#064E3B] flex items-center justify-center font-bold text-lg shadow-sm">
              ক
            </div>
            <div>
              <span className="block font-bold text-xl text-white leading-none">কুরআনএআই</span>
              <span className="text-[11px] font-semibold text-amber-300">শুদ্ধ তিলাওয়াত ও তাজউইদ</span>
            </div>
          </Link>
          <p className="text-sm text-emerald-100/80 leading-relaxed max-w-sm">
            আধুনিক এআই প্রযুক্তি ও অভিজ্ঞ উস্তাদদের সমন্বয়ে তৈরি হ্যান্ডস-ফ্রি কুরআন তিলাওয়াত স্টুডিও। প্রতিদিন মাত্র ৫ মিনিটেই শুদ্ধ হোক প্রতিটি আয়াত।
          </p>
          <div className="inline-flex items-center gap-2 rounded-full bg-emerald-950/70 border border-emerald-700/60 px-3.5 py-1.5 text-xs font-semibold text-emerald-200">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            সকল সিস্টেম ও অটো-সিঙ্ক সচল
          </div>
        </div>

        {/* Quick Navigation */}
        <div className="lg:col-span-2 space-y-3">
          <h3 className="text-sm font-bold text-white">দ্রুত লিংক</h3>
          <ul className="space-y-2.5 text-sm text-emerald-100/80">
            <li><Link href="/" className="hover:text-amber-300 transition">হোম পেজ</Link></li>
            <li><Link href="/studio" className="hover:text-amber-300 transition">তিলাওয়াত স্টুডিও</Link></li>
            <li><Link href="/contact" className="hover:text-amber-300 transition">যোগাযোগ</Link></li>
            <li><Link href="/auth" className="hover:text-amber-300 transition">লগইন / অ্যাকাউন্ট খুলুন</Link></li>
          </ul>
        </div>

        {/* Contact Info */}
        <div className="lg:col-span-3 space-y-3">
          <h3 className="text-sm font-bold text-white">যোগাযোগ ও সহায়তা</h3>
          <ul className="space-y-3 text-sm text-emerald-100/80">
            <li className="flex items-start gap-2.5">
              <Mail className="w-4 h-4 text-amber-300 shrink-0 mt-0.5" />
              <span>support@quranai.app</span>
            </li>
            <li className="flex items-start gap-2.5">
              <MapPin className="w-4 h-4 text-amber-300 shrink-0 mt-0.5" />
              <span>ঢাকা, বাংলাদেশ (বিশ্বব্যাপী উন্মুক্ত)</span>
            </li>
            <li className="pt-1">
              <Link
                href="/studio"
                className="inline-flex items-center gap-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 px-4 py-2 text-xs font-bold text-white transition"
              >
                <Mic className="w-3.5 h-3.5 text-amber-300" /> এখনই তিলাওয়াত শুরু করুন
              </Link>
            </li>
          </ul>
        </div>

        {/* Interactive Newsletter / Updates */}
        <div className="lg:col-span-3 space-y-3">
          <h3 className="text-sm font-bold text-white">দৈনিক কুরআন রিমাইন্ডার</h3>
          <p className="text-xs text-emerald-100/80 leading-relaxed">
            নতুন তাজউইদ গাইড ও ফিচার আপডেট পেতে আপনার ইমেইল যুক্ত করুন।
          </p>
          {subscribed ? (
            <div className="rounded-xl bg-emerald-900/70 border border-emerald-700 px-4 py-3 flex items-center gap-2 text-xs font-bold text-amber-300">
              <CheckCircle2 className="w-4 h-4 shrink-0" /> ধন্যবাদ! আপনি সফলভাবে যুক্ত হয়েছেন।
            </div>
          ) : (
            <form onSubmit={handleSubscribe} className="flex gap-2">
              <input
                type="email"
                required
                value={subEmail}
                onChange={(e) => setSubEmail(e.target.value)}
                placeholder="আপনার ইমেইল"
                className="w-full rounded-xl bg-emerald-950/70 border border-emerald-700/70 px-3.5 py-2.5 text-xs text-white placeholder:text-emerald-300/60 focus:outline-none focus:border-amber-400"
              />
              <button
                type="submit"
                className="shrink-0 rounded-xl bg-amber-400 hover:bg-amber-300 text-emerald-950 px-3.5 py-2.5 text-xs font-bold transition"
                aria-label="সাবস্ক্রাইব"
              >
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}
        </div>
      </div>

      {/* Bottom Legal & Security Bar */}
      <div className="w-full px-6 sm:px-10 lg:px-16 py-5 border-t border-emerald-800/60 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-emerald-200/80">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <ShieldCheck className="w-4 h-4 text-amber-300" />
          এনক্রিপ্টেড ও বট-সুরক্ষিত প্ল্যাটফর্ম
        </span>
        <span>&copy; {year} কুরআনএআই। সর্বস্বত্ব সংরক্ষিত।</span>
      </div>
    </footer>
  );
}