"use client";

import { useEffect, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  GraduationCap,
  Lock,
  Mail,
  MapPin,
  Phone,
  RefreshCw,
  Send,
  ShieldCheck,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function ContactPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [topic, setTopic] = useState("মাদ্রাসা পার্টনারশিপ");
  const [message, setMessage] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState(""); // Invisible Honeypot

  const [challengeQuestion, setChallengeQuestion] = useState("লোড হচ্ছে...");
  const [challengeToken, setChallengeToken] = useState("");
  const [challengeAnswer, setChallengeAnswer] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [referenceId, setReferenceId] = useState<string | null>(null);

  async function loadChallenge() {
    try {
      const res = await apiFetch<{ question: string; token: string }>("/api/contact/challenge");
      setChallengeQuestion(res.question);
      setChallengeToken(res.token);
      setChallengeAnswer("");
    } catch {
      setChallengeQuestion("সার্ভার সংযোগ পাওয়া যায়নি");
    }
  }

  useEffect(() => {
    void loadChallenge();
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<{ ok: boolean; referenceId: string }>("/api/contact", {
        method: "POST",
        body: JSON.stringify({
          name,
          email,
          phone,
          topic,
          message,
          websiteUrl,
          challengeToken,
          challengeAnswer,
        }),
      });
      setReferenceId(res.referenceId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "বার্তা পাঠানো যায়নি। আবার চেষ্টা করুন।");
      void loadChallenge();
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex-1 w-full bg-[#FAFAF8] text-slate-900 px-6 sm:px-10 lg:px-16 py-14">
      <div className="text-left max-w-3xl mb-12">
        <span className="text-xs font-bold uppercase tracking-widest text-[#064E3B]">
          আমাদের সাথে যুক্ত হোন
        </span>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 mt-2">
          কুরআনএআই টিমের সাথে যোগাযোগ করুন
        </h1>
        <p className="text-slate-600 mt-3 text-base">
          মাদ্রাসা পার্টনারশিপ, অভিজ্ঞ উস্তাদ (টায়ার-১) হিসেবে নিবন্ধন অথবা যেকোনো কারিগরি সহায়তার জন্য আমাদের বার্তা পাঠান।
        </p>
      </div>

      <div className="w-full grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        <div className="lg:col-span-5 space-y-4">
          {[
            {
              icon: BookOpen,
              title: "মাদ্রাসা পার্টনারশিপ",
              desc: "আপনার মাদ্রাসার জন্য আলাদা কোড, ছাত্রদের অগ্রগতি ট্র্যাকিং ও দলগত অনবোর্ডিং সুবিধা নিন।",
            },
            {
              icon: GraduationCap,
              title: "অভিজ্ঞ উস্তাদ অনবোর্ডিং",
              desc: "হাফেজ ও ক্বারীগণ আমাদের এআই তাজউইদ মডেলের জন্য বিশুদ্ধ রেফারেন্স অডিও যুক্ত করতে পারবেন।",
            },
            {
              icon: Mail,
              title: "সরাসরি ইমেইল",
              desc: "support@quranai.app",
            },
            {
              icon: MapPin,
              title: "প্রধান কার্যালয়",
              desc: "ঢাকা, বাংলাদেশ (সারা বিশ্বের শিক্ষার্থীদের জন্য উন্মুক্ত)",
            },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="rounded-2xl bg-gradient-to-br from-[#064E3B] via-[#054434] to-[#022C22] text-white border border-emerald-700/50 p-6 flex gap-4 shadow-md hover:shadow-xl hover:-translate-y-0.5 transition-all duration-300"
              >
                <div className="w-11 h-11 rounded-xl bg-white/15 border border-white/15 text-amber-300 flex items-center justify-center shrink-0">
                  <Icon className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-white">{item.title}</h3>
                  <p className="text-xs sm:text-sm text-emerald-100/85 mt-1 leading-relaxed">{item.desc}</p>
                </div>
              </div>
            );
          })}
        </div>

        <div className="lg:col-span-7">
          <div className="rounded-3xl bg-white border border-slate-200/90 shadow-sm p-7 sm:p-10">
            {referenceId ? (
              <div className="text-center py-12 space-y-4">
                <div className="w-16 h-16 rounded-full bg-emerald-50 text-[#064E3B] flex items-center justify-center mx-auto">
                  <CheckCircle2 className="w-9 h-9" />
                </div>
                <h2 className="text-2xl font-bold text-slate-900">আপনার বার্তা নিরাপদে গৃহীত হয়েছে</h2>
                <p className="text-sm text-slate-600 max-w-md mx-auto">
                  জাযাকাল্লাহু খাইরান, {name}। আমাদের টিম আগামী ২৪ ঘণ্টার মধ্যে {email} ঠিকানায় আপনার সাথে যোগাযোগ করবে।
                </p>
                <div className="inline-block rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2 text-xs font-bold text-[#064E3B]">
                  রেফারেন্স আইডি: {referenceId}
                </div>
                <div>
                  <button
                    type="button"
                    onClick={() => {
                      setReferenceId(null);
                      setName("");
                      setEmail("");
                      setPhone("");
                      setMessage("");
                      void loadChallenge();
                    }}
                    className="rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white px-6 py-3 text-sm font-bold transition"
                  >
                    আরেকটি বার্তা পাঠান
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-5">
                {/* Invisible Honeypot Field (Humans never see or fill this) */}
                <div className="hidden" aria-hidden="true">
                  <input
                    tabIndex={-1}
                    autoComplete="off"
                    value={websiteUrl}
                    onChange={(e) => setWebsiteUrl(e.target.value)}
                    placeholder="Leave empty"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-bold text-slate-600 mb-1.5">আপনার পূর্ণ নাম</label>
                    <input
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="যেমন: ওমর ফারুক"
                      className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-[#064E3B] focus:ring-4 focus:ring-emerald-900/5 transition"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-600 mb-1.5">মোবাইল নাম্বার</label>
                    <div className="relative">
                      <Phone className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        required
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="+880 1XXX-XXXXXX"
                        className="w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-[#064E3B] focus:ring-4 focus:ring-emerald-900/5 transition"
                      />
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-bold text-slate-600 mb-1.5">ইমেইল ঠিকানা</label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="omar@example.com"
                      className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-[#064E3B] focus:ring-4 focus:ring-emerald-900/5 transition"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-600 mb-1.5">যোগাযোগের বিষয়</label>
                    <select
                      value={topic}
                      onChange={(e) => setTopic(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm font-semibold text-slate-800 focus:outline-none focus:border-[#064E3B]"
                    >
                      <option>মাদ্রাসা পার্টনারশিপ</option>
                      <option>অভিজ্ঞ উস্তাদ (টায়ার-১) আবেদন</option>
                      <option>কারিগরি সহায়তা</option>
                      <option>সাধারণ জিজ্ঞাসা</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1.5">আপনার বার্তা</label>
                  <textarea
                    required
                    rows={4}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder="আপনার মাদ্রাসা, শেখার লক্ষ্য বা যেকোনো জিজ্ঞাসা বিস্তারিত লিখুন (কমপক্ষে ১০ অক্ষর)..."
                    className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:border-[#064E3B] focus:ring-4 focus:ring-emerald-900/5 transition"
                  />
                </div>

                {/* Cryptographic Human Verification Box */}
                <div className="rounded-2xl bg-emerald-50/60 border border-emerald-200/80 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <Lock className="w-4 h-4 text-[#064E3B] shrink-0" />
                    <span className="text-xs font-bold text-emerald-950">
                      বট-সুরক্ষা যাচাইকরণ: <span className="text-sm text-[#064E3B] ml-1">{challengeQuestion}</span>
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      required
                      type="number"
                      value={challengeAnswer}
                      onChange={(e) => setChallengeAnswer(e.target.value)}
                      placeholder="উত্তর লিখুন"
                      className="w-28 rounded-xl border border-emerald-300 bg-white px-3 py-2 text-sm font-bold text-slate-900 focus:outline-none focus:border-[#064E3B]"
                    />
                    <button
                      type="button"
                      onClick={() => void loadChallenge()}
                      className="p-2 rounded-xl border border-emerald-200 bg-white text-[#064E3B] hover:bg-emerald-50"
                      title="নতুন প্রশ্ন"
                    >
                      <RefreshCw className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {error && (
                  <div className="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-xs font-bold text-red-700">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#064E3B] to-[#043D2E] hover:from-emerald-950 hover:to-[#022C22] text-white font-bold py-3.5 text-sm shadow-md transition disabled:opacity-60"
                >
                  <Send className="w-4 h-4" /> {loading ? "যাচাই ও প্রেরণ হচ্ছে..." : "বার্তা পাঠান"}
                </button>

                <div className="flex items-center justify-center gap-1.5 text-[11px] font-semibold text-slate-400">
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-700" />
                  ৫-স্তরের এন্টারপ্রাইজ বট-সুরক্ষা ও রেট-লিমিটিং সক্রিয়
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}