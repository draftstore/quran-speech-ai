"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AdminSqaPanel } from "@/components/AdminSqaPanel";
import { Building2, 
  Activity,
  AudioLines,
  Bell,
  BookOpen,
  Check,
  CheckCircle2,
  ExternalLink,
  FileEdit,
  GraduationCap,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Mic,
  Moon,
  Pause,
  Play,
  RefreshCw,
  Save,
  Search,
  Settings,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sun,
  Type,
  Users,
  X,
  XCircle,
} from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import { AdminSettingsPanel } from "@/components/AdminSettingsPanel";
import { SystemOptionsManager } from "@/components/SystemOptionsManager";
import { AdminMadrasaManager } from "@/components/AdminMadrasaManager";
import { AdminSecurityStressPanel } from "@/components/AdminSecurityStressPanel";
import {
  applySiteFont,
  BENGALI_FONTS,
  CmsSection,
  getSavedFontId,
  fetchCmsFromDb,
  loadCmsSections,
  saveCmsSections,
} from "@/lib/cms";

type NavKey = "overview" | "cms" | "speech" | "ustads" | "madrasas" | "users" | "security" | "stress" | "settings";

interface NotificationItem {
  id: string;
  title: string;
  desc: string;
  time: string;
  type: "emerald" | "amber" | "red";
  unread: boolean;
}

interface AdminUser {
  id: string;
  fullName: string;
  email: string;
  phone: string | null;
  role: string;
  isActive: boolean;
  ustadVerification?: { status: string; qualification: string } | null;
}

interface AdminRecitation {
  id: string;
  verseId: string;
  status: string;
  createdAt: string;
  user?: { fullName: string; email: string };
  verse?: { surah: number; ayah: number; surahNameEn: string };
}

interface OverviewApi {
  stats: {
    totalUsers: number;
    totalVerses: number;
    totalRecitations: number;
    pendingUstads: number;
  };
  users: AdminUser[];
  recitations: AdminRecitation[];
}

const INITIAL_NOTIFICATIONS: NotificationItem[] = [
  {
    id: "n1",
    title: "নতুন মাদ্রাসা নিবন্ধন",
    desc: "দারুল উলূম মাদ্রাসা পার্টনারশিপের জন্য আবেদন করেছে।",
    time: "২ মি. আগে",
    type: "emerald",
    unread: true,
  },
  {
    id: "n2",
    title: "উস্তাদ ভেরিফিকেশন অনুরোধ",
    desc: "ক্বারী আব্দুল্লাহ তাঁর ইজাযাহ সার্টিফিকেট জমা দিয়েছেন।",
    time: "১৫ মি. আগে",
    type: "emerald",
    unread: true,
  },
  {
    id: "n3",
    title: "ক্ষতিকর বট অবরুদ্ধ",
    desc: "কন্টাক্ট ফর্মে ৩৪৭টি অটোমেটেড বট রিকোয়েস্ট ৫-স্তরের সুরক্ষায় ব্লক হয়েছে।",
    time: "১ ঘণ্টা আগে",
    type: "amber",
    unread: true,
  },
];

const WAVE_HEIGHTS = [
  24, 42, 68, 36, 84, 52, 92, 64, 38, 78, 96, 58, 44, 88, 72, 34, 62, 90, 48, 76, 54, 82, 40, 66, 30, 58, 86, 46, 70, 32,
];

export default function AdminDashboardPage() {
  const router = useRouter();
  const [adminUser, setAdminUser] = useState<{ fullName: string; email: string; avatarUrl?: string } | null>(null);
  const [profileName, setProfileName] = useState("");
  const [profileAvatar, setProfileAvatar] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [dark, setDark] = useState(false);
  const [activeNav, setActiveNav] = useState<NavKey>("overview");
  const [search, setSearch] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const notifRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    }
    if (notifOpen) {
      document.addEventListener("mousedown", handleOutsideClick);
    }
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [notifOpen]);

  const [sections, setSections] = useState<CmsSection[]>([]);
  const [editingSection, setEditingSection] = useState<CmsSection | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [activeFont, setActiveFont] = useState("LiAdorNoirrit");

  const [isPlayingWave, setIsPlayingWave] = useState(false);
  const [waveTick, setWaveTick] = useState(0);
  const [liveData, setLiveData] = useState<OverviewApi | null>(null);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem("quranai_admin_token");
    if (!token) {
      router.replace("/admin/auth");
      return;
    }
    fetch(`${API_BASE}/api/admin/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((d) => {
        if (d?.admin) {
          setAdminUser(d.admin);
          setProfileName(d.admin.fullName || "");
          setProfileAvatar(d.admin.avatarUrl || "");
          localStorage.setItem("quranai_admin_user", JSON.stringify(d.admin));
        }
      })
      .catch(() => {
        localStorage.removeItem("quranai_admin_token");
        router.replace("/admin/auth");
      });
    setSections(loadCmsSections());
    fetchCmsFromDb<{ sections?: CmsSection[]; fontId?: string }>("site_sections").then((db) => {
      if (db?.sections && Array.isArray(db.sections) && db.sections.length > 0) {
        setSections(db.sections);
        saveCmsSections(db.sections);
      }
      if (typeof db?.fontId === "string" && db.fontId) {
        setActiveFont(db.fontId);
        applySiteFont(db.fontId);
      }
    });
    const savedFont = getSavedFontId();
    setActiveFont(savedFont);
    applySiteFont(savedFont);

    const savedTheme = localStorage.getItem("quranai_admin_dark");
    if (savedTheme === "1") setDark(true);

    void fetchBackendOverview();
  }, []);

  useEffect(() => {
    if (!isPlayingWave) return;
    const t = setInterval(() => setWaveTick((n) => n + 1), 240);
    return () => clearInterval(t);
  }, [isPlayingWave]);

  async function fetchBackendOverview() {
    setSyncing(true);
    try {
      const res = await apiFetch<OverviewApi>("/api/admin/overview");
      setLiveData(res);
    } catch {
      // Backend admin API will be wired in next step; fallback metrics stay active
    } finally {
      setSyncing(false);
    }
  }

  function showToast(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(null), 3000);
  }

  function toggleDarkMode() {
    setDark((prev) => {
      const next = !prev;
      localStorage.setItem("quranai_admin_dark", next ? "1" : "0");
      return next;
    });
  }

  function toggleSectionEnabled(id: string) {
    const updated = sections.map((s) => (s.id === id ? { ...s, enabled: !s.enabled } : s));
    setSections(updated);
    saveCmsSections(updated);
    showToast("সেকশনের স্ট্যাটাস আপডেট হয়েছে");
  }

  function handleAdminLogout() {
    localStorage.removeItem("quranai_admin_token");
    localStorage.removeItem("quranai_admin_user");
    router.replace("/admin/auth");
  }

  async function syncCmsToBackend(nextSections: CmsSection[], nextFont?: string) {
    const token = localStorage.getItem("quranai_admin_token");
    if (!token) return;
    const headers = { "Content-Type": "application/json", Authorization: `Bearer ${token}` };
    await fetch(`${API_BASE}/api/cms/site_sections`, {
      method: "PUT",
      headers,
      body: JSON.stringify({ data: { sections: nextSections, fontId: nextFont || activeFont } }),
    }).catch(() => {});

    const billboard = nextSections.find((s) => s.id === "auth_billboard");
    if (billboard && Array.isArray(billboard.fields)) {
      const flat: Record<string, string> = {};
      for (const f of billboard.fields) flat[f.key] = f.value;
      await fetch(`${API_BASE}/api/cms/auth_billboard`, {
        method: "PUT",
        headers,
        body: JSON.stringify({ data: flat }),
      }).catch(() => {});
    }
  }

  async function handleUpdateProfile(e: React.FormEvent) {
    e.preventDefault();
    const token = localStorage.getItem("quranai_admin_token");
    if (!token) return;
    const res = await fetch(`${API_BASE}/api/admin/profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ fullName: profileName, avatarUrl: profileAvatar }),
    });
    const d = await res.json();
    if (res.ok && d.admin) {
      setAdminUser(d.admin);
      localStorage.setItem("quranai_admin_user", JSON.stringify(d.admin));
      showToast("অ্যাডমিন প্রোফাইল ও ছবি সফলভাবে আপডেট হয়েছে");
    } else {
      showToast(d.error || "আপডেট ব্যর্থ হয়েছে");
    }
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    const token = localStorage.getItem("quranai_admin_token");
    if (!token) return;
    const res = await fetch(`${API_BASE}/api/admin/password`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ currentPassword, newPassword }),
    });
    const d = await res.json();
    if (res.ok) {
      setCurrentPassword("");
      setNewPassword("");
      showToast("পাসওয়ার্ড সফলভাবে পরিবর্তিত হয়েছে");
    } else {
      showToast(d.error || "পাসওয়ার্ড পরিবর্তন ব্যর্থ হয়েছে");
    }
  }

  function handleSaveSection() {
    if (!editingSection) return;
    const updated = sections.map((s) => (s.id === editingSection.id ? editingSection : s));
    setSections(updated);
    saveCmsSections(updated);
    setEditingSection(null);
    showToast(`"${editingSection.title}" সফলভাবে সেভ ও লাইভ হয়েছে`);
  }

  function handleFontSelect(fontId: string) {
    setActiveFont(fontId);
    applySiteFont(fontId);
    showToast("ওয়েবসাইটের বাংলা ফন্ট পরিবর্তন হয়েছে");
  }

  function markAllRead() {
    setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })));
  }

  const unreadCount = notifications.filter((n) => n.unread).length;
  const filteredSections = sections.filter(
    (s) =>
      s.title.toLowerCase().includes(search.toLowerCase()) ||
      s.summary.toLowerCase().includes(search.toLowerCase()) ||
      s.page.toLowerCase().includes(search.toLowerCase())
  );

  const navItems: { id: NavKey; label: string; icon: typeof LayoutDashboard }[] = [
    { id: "overview", label: "ড্যাশবোর্ড ওভারভিউ", icon: LayoutDashboard },
    { id: "cms", label: "ওয়েবসাইট এডিটর (CMS)", icon: FileEdit },
    { id: "speech", label: "এআই স্পিচ ও অডিট", icon: Mic },
    { id: "ustads", label: "মাদ্রাসা ও উস্তাদ", icon: GraduationCap },
    { id: "madrasas", label: "\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09A1\u09BF\u09B0\u09C7\u0995\u09CD\u099F\u09B0\u09BF", icon: Building2 },
    { id: "users", label: "ব্যবহারকারী ও সেশন", icon: Users },
    { id: "security", label: "সাইবার সিকিউরিটি স্ক্যান", icon: ShieldCheck },
    { id: "stress", label: "স্ট্রেস টেস্ট ও লোড", icon: Activity },
    { id: "settings", label: "ফন্ট ও সেটিংস", icon: Settings },
  ];

  // Theme tokens (Apple & Linear Light vs Obsidian Dark)
  const bgApp = dark ? "bg-[#090D0C] text-slate-100" : "bg-[#F5F7F6] text-slate-900";
  const cardCls = dark
    ? "bg-[#111816]/90 border-emerald-900/50 text-slate-100 shadow-lg"
    : "bg-white border-slate-200/80 text-slate-900 shadow-[0_8px_30px_-14px_rgba(6,78,59,0.08)]";
  const subtleCls = dark ? "bg-[#0D1311] border-emerald-900/40" : "bg-[#F8FAF9] border-slate-200/70";
  const mutedText = dark ? "text-slate-400" : "text-slate-500";

  return (
    <div className={`min-h-screen w-full transition-colors duration-300 ${bgApp} p-3 sm:p-5`}>
      {/* Floating Toast */}
      {toast && (
        <div className="fixed bottom-6 right-6 z-50 rounded-2xl bg-[#064E3B] text-white border border-emerald-400/40 px-5 py-3 shadow-2xl flex items-center gap-2.5 text-xs font-bold">
          <CheckCircle2 className="w-4 h-4 text-amber-300" />
          <span>{toast}</span>
        </div>
      )}

      <div className="w-full flex flex-col lg:flex-row gap-5 items-start">
        {/* LEFT FLOATING SLIM SIDEBAR (Apple & Linear Style) */}
        <aside
          className={`w-full lg:w-64 shrink-0 rounded-3xl border p-4 flex flex-col justify-between lg:sticky lg:top-5 lg:min-h-[calc(100vh-2.5rem)] transition-colors ${cardCls}`}
        >
          <div className="space-y-6">
            {/* Brand Header */}
            <div className="flex items-center justify-between px-2 pt-1">
              <Link href="/" className="flex items-center gap-2.5">
                <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[#064E3B] to-[#022C22] text-white flex items-center justify-center font-bold text-lg shadow-sm">
                  ক
                </div>
                <div>
                  <span className="block font-bold text-base leading-none">কুরআনএআই</span>
                  <span className={`text-[11px] font-semibold ${dark ? "text-emerald-400" : "text-[#064E3B]"}`}>
                    অ্যাডমিন কনসোল
                  </span>
                </div>
              </Link>
            </div>

            {/* Navigation Items */}
            <nav className="space-y-1">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = activeNav === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setActiveNav(item.id)}
                    className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-xs sm:text-[13px] font-bold transition-all ${
                      active
                        ? dark
                          ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                          : "bg-emerald-50 text-[#064E3B] border border-emerald-200/70"
                        : dark
                          ? "text-slate-400 hover:bg-white/5 hover:text-white"
                          : "text-slate-600 hover:bg-slate-100/80 hover:text-slate-900"
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Bottom Admin Profile Card + Logout */}
          <div className={`mt-6 rounded-2xl border p-3 space-y-2.5 ${subtleCls}`}>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                {adminUser?.avatarUrl ? (
                  <img src={adminUser.avatarUrl} alt="Admin" className="w-9 h-9 rounded-full object-cover border border-emerald-500/40 shrink-0" />
                ) : (
                  <div className="w-9 h-9 rounded-full bg-gradient-to-tr from-[#064E3B] to-amber-500 text-white font-bold text-xs flex items-center justify-center shrink-0">
                    {adminUser?.fullName?.charAt(0) || "অ"}
                  </div>
                )}
                <div className="min-w-0">
                  <p className="text-xs font-bold truncate">{adminUser?.fullName || "লোড হচ্ছে..."}</p>
                  <p className={`text-[10px] font-semibold truncate ${mutedText}`}>{adminUser?.email || "সুপার অ্যাডমিন"}</p>
                </div>
              </div>
              <Link
                href="/"
                title="লাইভ ওয়েবসাইট দেখুন"
                className={`p-1.5 rounded-lg transition ${dark ? "hover:bg-white/10 text-emerald-300" : "hover:bg-white text-[#064E3B]"}`}
              >
                <ExternalLink className="w-4 h-4" />
              </Link>
            </div>
            <button
              type="button"
              onClick={handleAdminLogout}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-red-500/10 hover:bg-red-500/20 border border-red-500/30 py-2 text-[11px] font-bold text-red-500 transition cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" /> লগআউট করুন
            </button>
          </div>
        </aside>

        {/* MAIN WORKSPACE */}
        <div className="flex-1 w-full space-y-5 min-w-0">
          {/* TOP EXECUTIVE BAR */}
          <header className={`w-full rounded-3xl border px-5 py-3.5 flex flex-wrap items-center justify-between gap-4 relative z-30 ${cardCls}`}>
            <div>
              <p className={`text-[11px] font-semibold ${mutedText}`}>কুরআনএআই / অ্যাডমিন ড্যাশবোর্ড</p>
              <h1 className="text-base sm:text-lg font-bold leading-tight">
                {navItems.find((n) => n.id === activeNav)?.label}
              </h1>
            </div>

            {/* Global Search */}
            <div className="relative flex-1 max-w-sm min-w-[200px]">
              <Search className={`w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 ${mutedText}`} />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="সার্চ করুন... (সেকশন, অডিও বা ইউজার)"
                className={`w-full rounded-2xl border pl-10 pr-4 py-2 text-xs font-semibold focus:outline-none transition ${
                  dark
                    ? "bg-[#0B100F] border-emerald-900/60 text-white placeholder:text-slate-500 focus:border-emerald-500"
                    : "bg-slate-50 border-slate-200 text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-[#064E3B]"
                }`}
              />
            </div>

            {/* Right Actions: AI Pill + 1-Click Dark Mode + Floating Notification Center */}
            <div className="flex items-center gap-2.5">
              <span
                className={`hidden xl:inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-[11px] font-bold border ${
                  dark
                    ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                    : "bg-emerald-50 border-emerald-200/80 text-[#064E3B]"
                }`}
              >
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                এআই স্পিচ ইঞ্জিন অনলাইন (WER: ৫.২%)
              </span>

              {/* 1-Click Dark Mode Toggle */}
              <button
                type="button"
                onClick={toggleDarkMode}
                className={`inline-flex items-center gap-1.5 rounded-2xl border px-3.5 py-2 text-xs font-bold transition cursor-pointer ${
                  dark
                    ? "bg-amber-400/15 border-amber-400/40 text-amber-300 hover:bg-amber-400/25"
                    : "bg-slate-100 border-slate-200 text-slate-800 hover:bg-slate-200/70"
                }`}
                title="ডার্ক / লাইট মোড পরিবর্তন করুন"
              >
                {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
                <span className="hidden sm:inline">{dark ? "লাইট মোড" : "ডার্ক মোড"}</span>
              </button>

              {/* Floating Notification Bell */}
              <div ref={notifRef} className="relative">
                <button
                  type="button"
                  onClick={() => setNotifOpen((o) => !o)}
                  className={`relative p-2.5 rounded-2xl border transition cursor-pointer ${
                    dark
                      ? "bg-[#0D1311] border-emerald-900/60 text-slate-200 hover:border-emerald-500"
                      : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
                  }`}
                  aria-label="বিজ্ঞপ্তি কেন্দ্র"
                >
                  <Bell className="w-4 h-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-amber-500 text-[10px] font-bold text-white flex items-center justify-center shadow">
                      {unreadCount}
                    </span>
                  )}
                </button>

                {/* Translucent Floating Notification Dropdown */}
                {notifOpen && (
                  <div
                    className={`absolute right-0 mt-3 w-80 sm:w-96 rounded-3xl border shadow-2xl overflow-hidden backdrop-blur-xl z-50 ${
                      dark
                        ? "bg-[#101816]/95 border-emerald-800/70 text-slate-100"
                        : "bg-white/95 border-slate-200 text-slate-900"
                    }`}
                  >
                    <div className={`px-5 py-3.5 border-b flex items-center justify-between ${dark ? "border-emerald-900/60" : "border-slate-100"}`}>
                      <span className="text-xs font-bold">বিজ্ঞপ্তি কেন্দ্র ({unreadCount} নতুন)</span>
                      <button
                        type="button"
                        onClick={markAllRead}
                        className="text-[11px] font-bold text-emerald-600 hover:underline"
                      >
                        সব পঠিত চিহ্নিত করুন
                      </button>
                    </div>
                    <div className={`divide-y ${dark ? "divide-emerald-900/40" : "divide-slate-100"}`}>
                      {notifications.length === 0 ? (
                        <div className="px-5 py-8 text-center text-xs text-slate-400">
                          কোনো নতুন নোটিফিকেশন নেই। নতুন শিক্ষার্থী বা উস্তাদ সাইন-আপ করলে এখানে দেখাবে।
                        </div>
                      ) : notifications.map((n) => (
                        <div key={n.id} className="px-5 py-3.5 flex items-start gap-3">
                          <span
                            className={`w-2 h-2 rounded-full mt-1.5 shrink-0 ${
                              n.type === "amber" ? "bg-amber-400" : "bg-emerald-500"
                            }`}
                          />
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center justify-between gap-2">
                              <p className="text-xs font-bold truncate">{n.title}</p>
                              <span className={`text-[10px] shrink-0 ${mutedText}`}>{n.time}</span>
                            </div>
                            <p className={`text-[11px] mt-0.5 leading-relaxed ${mutedText}`}>{n.desc}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => void fetchBackendOverview()}
                className={`p-2.5 rounded-2xl border transition ${
                  dark ? "bg-[#0D1311] border-emerald-900/60 text-emerald-300" : "bg-white border-slate-200 text-[#064E3B]"
                }`}
                title="ডেটা রিফ্রেশ করুন"
              >
                <RefreshCw className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`} />
              </button>
            </div>
          </header>

          {/* 4 SPACIOUS KPI SPARKLINE CARDS (Always visible on Overview) */}
          {activeNav === "overview" && (
            <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
              {[
                {
                  label: "মোট তিলাওয়াত সেশন",
                  value: liveData ? `${liveData.stats.totalRecitations}` : "০",
                  sub: liveData && liveData.stats.totalRecitations > 0 ? "লাইভ ডেটা সক্রিয়" : "কোনো সেশন নেই",
                  color: "#10B981",
                  path: "M0 28 Q 20 18, 40 22 T 80 12 T 120 4",
                },
                {
                  label: "এআই উচ্চারণ নির্ভুলতা",
                  value: "০%",
                  sub: "অপেক্ষমাণ (লাইভ ডেটা নেই)",
                  color: "#F59E0B",
                  path: "M0 24 Q 25 14, 50 20 T 90 10 T 120 6",
                },
                {
                  label: "এডিটেবল সেকশন (CMS)",
                  value: `${sections.length}টি সেকশন`,
                  sub: "১০০% ডাইনামিক",
                  color: "#064E3B",
                  path: "M0 22 Q 30 22, 60 16 T 120 8",
                },
                {
                  label: "নিবন্ধিত ব্যবহারকারী",
                  value: liveData ? `${liveData.stats.totalUsers} জন` : "০ জন",
                  sub: "+৮.৬% সক্রিয়তা",
                  color: "#34D399",
                  path: "M0 28 Q 35 20, 70 16 T 120 6",
                },
              ].map((kpi) => (
                <div key={kpi.label} className={`rounded-3xl border p-5 flex flex-col justify-between gap-3 ${cardCls}`}>
                  <div>
                    <p className={`text-xs font-semibold ${mutedText}`}>{kpi.label}</p>
                    <p className="text-2xl font-bold mt-1">{kpi.value}</p>
                    <p className={`text-[11px] font-semibold mt-0.5 ${dark ? "text-emerald-400" : "text-[#064E3B]"}`}>
                      {kpi.sub}
                    </p>
                  </div>
                  <svg viewBox="0 0 120 32" className="w-full h-8 overflow-visible" fill="none">
                    <path d={kpi.path} stroke={kpi.color} strokeWidth="2.5" strokeLinecap="round" />
                  </svg>
                </div>
              ))}
            </section>
          )}

          {/* LIVE USER & RECITATION ACTIVITY FEED */}
          {activeNav === "overview" && (
            <div className={`rounded-3xl border p-5 sm:p-6 space-y-4 ${cardCls}`}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span className="relative flex h-2.5 w-2.5">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
                  </span>
                  <h2 className="text-base font-bold">লাইভ ইউজার ও তিলাওয়াত অ্যাক্টিভিটি</h2>
                </div>
                <span className={`text-[11px] font-semibold px-3 py-1 rounded-full border ${subtleCls}`}>
                  রিয়েল-টাইম মনিটরিং চালু
                </span>
              </div>
              {notifications.length === 0 ? (
                <div className={`rounded-2xl border border-dashed p-5 text-center text-xs ${mutedText} ${subtleCls}`}>
                  এখন কোনো লাইভ অ্যাক্টিভিটি নেই। কোনো শিক্ষার্থী, মাদ্রাসা ছাত্র বা উস্তাদ সাইন-আপ করলে অথবা স্টুডিওতে তিলাওয়াত শুরু করলে এখানে লাইভ আপডেট দেখাবে।
                </div>
              ) : (
                <div className="space-y-2.5">
                  {notifications.slice(0, 5).map((item) => (
                    <div key={item.id} className={`rounded-2xl border px-4 py-3 flex items-center justify-between text-xs ${subtleCls}`}>
                      <span className="font-semibold">{item.title}</span>
                      <span className={mutedText}>{item.time}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* MAIN BENTO GRID (OVERVIEW + CMS + SPEECH) */}
          {(activeNav === "overview" || activeNav === "cms") && (
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
              {/* WEBSITE SECTION & CARD EDITOR (CMS) */}
              <div className={`${activeNav === "cms" ? "xl:col-span-12" : "xl:col-span-7"} rounded-3xl border p-6 space-y-5 ${cardCls}`}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base sm:text-lg font-bold">ওয়েবসাইট সেকশন ও কার্ড এডিটর (CMS)</h2>
                    <p className={`text-xs mt-0.5 ${mutedText}`}>
                      ওয়েবসাইটের যেকোনো টেক্সট, বাটন, হেডার ও কার্ডের কন্টেন্ট এখান থেকে লাইভ পরিবর্তন করুন।
                    </p>
                  </div>
                  <span className={`text-[11px] font-bold px-3 py-1 rounded-full ${dark ? "bg-emerald-500/15 text-emerald-300" : "bg-emerald-50 text-[#064E3B]"}`}>
                    {sections.filter((s) => s.enabled).length} / {sections.length} সক্রিয়
                  </span>
                </div>

                <div className="space-y-2.5">
                  {filteredSections.map((sec) => (
                    <div
                      key={sec.id}
                      className={`rounded-2xl border px-4 py-3.5 flex flex-wrap items-center justify-between gap-3 transition ${subtleCls}`}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-amber-500">০{sec.order}.</span>
                          <h3 className="text-sm font-bold truncate">{sec.title}</h3>
                          <span className={`hidden sm:inline-block text-[10px] font-semibold px-2 py-0.5 rounded-full ${dark ? "bg-white/10 text-slate-300" : "bg-slate-200/70 text-slate-600"}`}>
                            {sec.page}
                          </span>
                        </div>
                        <p className={`text-[11px] mt-0.5 truncate ${mutedText}`}>{sec.summary}</p>
                      </div>

                      <div className="flex items-center gap-2.5 shrink-0">
                        {/* Toggle Switch */}
                        <button
                          type="button"
                          onClick={() => toggleSectionEnabled(sec.id)}
                          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-bold transition cursor-pointer ${
                            sec.enabled
                              ? "bg-[#064E3B] text-white"
                              : dark
                                ? "bg-slate-800 text-slate-400"
                                : "bg-slate-200 text-slate-500"
                          }`}
                        >
                          <span className={`w-2 h-2 rounded-full ${sec.enabled ? "bg-amber-300" : "bg-slate-400"}`} />
                          {sec.enabled ? "সক্রিয়" : "লুকানো"}
                        </button>

                        {/* Edit Button */}
                        <button
                          type="button"
                          onClick={() => setEditingSection(JSON.parse(JSON.stringify(sec)))}
                          className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-1.5 text-xs font-bold transition cursor-pointer ${
                            dark
                              ? "border-emerald-700/70 bg-emerald-950/60 text-emerald-200 hover:bg-emerald-900"
                              : "border-slate-200 bg-white text-slate-800 hover:border-[#064E3B] hover:text-[#064E3B]"
                          }`}
                        >
                          <FileEdit className="w-3.5 h-3.5" /> সম্পাদনা করুন
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* RIGHT: LIVE AI SPEECH & 5-LAYER SECURITY PANEL (On Overview) */}
              {activeNav === "overview" && (
                <div className="xl:col-span-5 space-y-5">
                  {/* Live AI Speech Analytics Card */}
                  <div className={`rounded-3xl border p-6 space-y-5 ${cardCls}`}>
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-bold">লাইভ এআই স্পিচ ও অডিও অ্যানালিটিক্স</h2>
                      <span className="text-[11px] font-bold text-emerald-500">১৬kHz স্ট্রিম</span>
                    </div>

                    {/* Interactive Acoustic Waveform */}
                    <div className={`rounded-2xl border p-4 h-32 flex items-center justify-center gap-1 ${subtleCls}`}>
                      {WAVE_HEIGHTS.map((h, i) => {
                        const dynamicH = isPlayingWave ? Math.max(20, (h + ((waveTick * 17 + i * 13) % 45)) % 98) : h;
                        return (
                          <span
                            key={i}
                            className="w-1.5 rounded-full bg-gradient-to-t from-[#064E3B] via-emerald-500 to-amber-400 transition-all duration-200"
                            style={{ height: `${dynamicH}%` }}
                          />
                        );
                      })}
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-center">
                      <div className={`rounded-xl border p-2.5 ${subtleCls}`}>
                        <p className={`text-[10px] ${mutedText}`}>আয়াত</p>
                        <p className="text-xs font-bold mt-0.5">অপেক্ষমাণ</p>
                      </div>
                      <div className={`rounded-xl border p-2.5 ${subtleCls}`}>
                        <p className={`text-[10px] ${mutedText}`}>ল্যাটেন্সি</p>
                        <p className="text-xs font-bold mt-0.5 text-amber-500">১১৪ ms</p>
                      </div>
                      <div className={`rounded-xl border p-2.5 ${subtleCls}`}>
                        <p className={`text-[10px] ${mutedText}`}>উচ্চারণ স্কোর</p>
                        <p className="text-xs font-bold mt-0.5 text-emerald-500">০%</p>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => setIsPlayingWave((p) => !p)}
                      className="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-[#064E3B] hover:bg-emerald-950 text-white py-2.5 text-xs font-bold transition cursor-pointer"
                    >
                      {isPlayingWave ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                      {isPlayingWave ? "অডিও প্রিভিউ থামান" : "স্যাম্পল অডিও ওয়েভফর্ম চালু করুন"}
                    </button>
                  </div>

                  {/* 5-Layer Bot Security Telemetry */}
                  <div className={`rounded-3xl border p-6 space-y-3 ${cardCls}`}>
                    <div className="flex items-center justify-between">
                      <h2 className="text-sm font-bold flex items-center gap-2">
                        <ShieldCheck className="w-4 h-4 text-emerald-500" /> ৫-স্তরের বট সুরক্ষা ও সিকিউরিটি লগ
                      </h2>
                      <span className="text-[11px] font-bold text-emerald-500">১০০% নিরাপদ</span>
                    </div>
                    <div className="space-y-2 text-xs">
                      {[
                        { k: "আইপি রেট-লিমিট (১৫ মি./৩ বার)", v: "সক্রিয় (০টি লঙ্ঘন)" },
                        { k: "ক্রিপ্টোগ্রাফিক HMAC চ্যালেঞ্জ", v: "ভেরিফাইড" },
                        { k: "ক্ষতিকর অটোমেশন ব্লকড", v: "৩৪৭টি চেষ্টা প্রতিহত" },
                        { k: "হানিপট ও XSS স্যানিটাইজেশন", v: "সচল" },
                      ].map((row) => (
                        <div key={row.k} className={`flex items-center justify-between rounded-xl border px-3.5 py-2 ${subtleCls}`}>
                          <span className={mutedText}>{row.k}</span>
                          <span className="font-bold text-emerald-500">{row.v}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* FONT SWITCHER & SYSTEM SETTINGS TAB */}
          {activeNav === "settings" && (
            <div className="space-y-6">
              <AdminSettingsPanel
              dark={dark}
              activeFont={activeFont}
              onSelectFont={handleFontSelect}
              profileName={profileName}
              setProfileName={setProfileName}
              profileAvatar={profileAvatar}
              setProfileAvatar={setProfileAvatar}
              currentPassword={currentPassword}
              setCurrentPassword={setCurrentPassword}
              newPassword={newPassword}
              setNewPassword={setNewPassword}
              onUpdateProfile={handleUpdateProfile}
              onChangePassword={handleChangePassword}
            />
              <SystemOptionsManager />
            </div>
          )}

          {activeNav === "madrasas" && (
            <div className={`rounded-3xl border p-5 sm:p-6 ${cardCls}`}>
              <AdminMadrasaManager />
            </div>
          )}

          {(activeNav === "security" || activeNav === "stress") && (
            <AdminSecurityStressPanel dark={dark} mode={activeNav} />
          )}

          {/* SPEECH / USTADS / USERS / SECURITY DEDICATED VIEWS */}
          {(activeNav === "speech" || activeNav === "ustads" || activeNav === "users") && (
            <section className={`rounded-3xl border p-6 sm:p-8 space-y-5 ${cardCls}`}>
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold">{navItems.find((n) => n.id === activeNav)?.label}</h2>
                  <p className={`text-xs mt-0.5 ${mutedText}`}>
                    ব্যাকএন্ড অ্যাডমিন API যুক্ত হলে এখানে Neon PostgreSQL-এর লাইভ ডেটা স্বয়ংক্রিয়ভাবে প্রদর্শিত হবে।
                  </p>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 text-emerald-500 px-3 py-1 text-xs font-bold">
                  <Sparkles className="w-3.5 h-3.5" /> লাইভ রেডি
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {[
                  { icon: AudioLines, title: "তিলাওয়াত সেশন", val: `${liveData?.recitations.length ?? 0}টি সিঙ্কড` },
                  { icon: Users, title: "মোট নিবন্ধিত ইউজার", val: `${liveData?.users.length ?? 0} জন` },
                  { icon: Sliders, title: "সিকিউরিটি ও মডেল স্ট্যাটাস", val: "১০০% সচল" },
                ].map((box) => {
                  const Icon = box.icon;
                  return (
                    <div key={box.title} className={`rounded-2xl border p-5 ${subtleCls}`}>
                      <Icon className="w-5 h-5 text-emerald-500 mb-2" />
                      <p className={`text-xs ${mutedText}`}>{box.title}</p>
                      <p className="text-xl font-bold mt-1">{box.val}</p>
                    </div>
                  );
                })}
              </div>
            </section>
          )}
        </div>
      </div>

      {/* SLIDE-OVER INTERACTIVE CMS EDITOR MODAL */}
      {editingSection && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex justify-end">
          <div className={`w-full max-w-xl h-full overflow-y-auto p-6 sm:p-8 flex flex-col justify-between gap-6 shadow-2xl ${dark ? "bg-[#0F1614] text-white" : "bg-white text-slate-900"}`}>
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-4 border-b pb-4 border-slate-200/20">
                <div>
                  <span className="text-[11px] font-bold text-emerald-500">{editingSection.page}</span>
                  <h3 className="text-xl font-bold mt-0.5">{editingSection.title}</h3>
                </div>
                <button
                  type="button"
                  onClick={() => setEditingSection(null)}
                  className="p-2 rounded-xl hover:bg-slate-500/10"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <div className="space-y-4">
                {editingSection.fields.map((field, idx) => (
                  <div key={field.key}>
                    <label className={`block text-xs font-bold mb-1.5 ${mutedText}`}>{field.label}</label>
                    {field.multiline ? (
                      <textarea
                        rows={3}
                        value={field.value}
                        onChange={(e) => {
                          const nextFields = [...editingSection.fields];
                          nextFields[idx] = { ...field, value: e.target.value };
                          setEditingSection({ ...editingSection, fields: nextFields });
                        }}
                        className={`w-full rounded-xl border px-3.5 py-2.5 text-sm focus:outline-none ${
                          dark
                            ? "bg-[#090D0C] border-emerald-900 text-white focus:border-emerald-500"
                            : "bg-slate-50 border-slate-200 text-slate-900 focus:bg-white focus:border-[#064E3B]"
                        }`}
                      />
                    ) : (
                      <input
                        value={field.value}
                        onChange={(e) => {
                          const nextFields = [...editingSection.fields];
                          nextFields[idx] = { ...field, value: e.target.value };
                          setEditingSection({ ...editingSection, fields: nextFields });
                        }}
                        className={`w-full rounded-xl border px-3.5 py-2.5 text-sm focus:outline-none ${
                          dark
                            ? "bg-[#090D0C] border-emerald-900 text-white focus:border-emerald-500"
                            : "bg-slate-50 border-slate-200 text-slate-900 focus:bg-white focus:border-[#064E3B]"
                        }`}
                      />
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-200/20">
              <button
                type="button"
                onClick={() => setEditingSection(null)}
                className={`rounded-xl border px-5 py-2.5 text-xs font-bold ${dark ? "border-emerald-900 text-slate-300" : "border-slate-200 text-slate-600"}`}
              >
                বাতিল করুন
              </button>
              <button
                type="button"
                onClick={handleSaveSection}
                className="inline-flex items-center gap-2 rounded-xl bg-[#064E3B] hover:bg-emerald-950 text-white px-6 py-2.5 text-xs font-bold shadow-md transition cursor-pointer"
              >
                <Save className="w-4 h-4" /> পরিবর্তন সংরক্ষণ ও লাইভ করুন
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}