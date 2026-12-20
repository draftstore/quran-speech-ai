export interface CmsField {
  key: string;
  label: string;
  value: string;
  multiline?: boolean;
}

export interface CmsSection {
  id: string;
  order: number;
  title: string;
  page: "হোম পেজ" | "তিলাওয়াত স্টুডিও" | "যোগাযোগ ও ফুটার" | "লগইন ও সাইন-আপ";
  summary: string;
  enabled: boolean;
  fields: CmsField[];
}

export const BENGALI_FONTS = [
  {
    id: "LiAdorNoirrit",
    name: "লি আদর নৈঋত (Li Ador Noirrit)",
    cssValue: "'LiAdorNoirrit', sans-serif",
    badge: "প্রিমিয়াম ডিফল্ট",
  },
  {
    id: "HindSiliguri",
    name: "হিন্দ শিলিগুড়ি (Hind Siliguri)",
    cssValue: "'Hind Siliguri', sans-serif",
    badge: "মডার্ন ক্লিন",
  },
  {
    id: "NotoSansBengali",
    name: "নোটো স্যান্স বাংলা (Noto Sans Bengali)",
    cssValue: "'Noto Sans Bengali', sans-serif",
    badge: "গুগল স্ট্যান্ডার্ড",
  },
];

export const DEFAULT_CMS_SECTIONS: CmsSection[] = [
  {
    id: "hero",
    order: 1,
    title: "হিরো সেকশন ও মূল বাটন",
    page: "হোম পেজ",
    summary: "ব্যাজ, প্রধান শিরোনাম, বিবরণ এবং দুটি CTA বাটন",
    enabled: true,
    fields: [
      { key: "badge", label: "উপরের ব্যাজ টেক্সট", value: "কৃত্রিম বুদ্ধিমত্তা নির্ভর শুদ্ধ কুরআন তিলাওয়াত ও তাজউইদ প্ল্যাটফর্ম" },
      { key: "headline1", label: "শিরোনাম (১ম লাইন)", value: "হ্যান্ডস-ফ্রি তিলাওয়াত করুন।" },
      { key: "headline2", label: "শিরোনাম (২য় লাইন - হাইলাইট)", value: "শুদ্ধ হোক প্রতিটি আয়াত।" },
      { key: "description", label: "হিরো বিবরণ", value: "সাধারণ শিক্ষার্থী, মাদ্রাসা ছাত্র এবং অভিজ্ঞ উস্তাদদের জন্য তৈরি এক অনন্য তিলাওয়াত স্টুডিও।", multiline: true },
      { key: "primaryCta", label: "প্রাইমারি বাটন টেক্সট", value: "এখনই তিলাওয়াত শুরু করুন" },
      { key: "secondaryCta", label: "সেকেন্ডারি বাটন টেক্সট", value: "বিনামূল্যে অ্যাকাউন্ট খুলুন" },
    ],
  },
  {
    id: "pipeline",
    order: 2,
    title: "কুরআনএআই কীভাবে কাজ করে",
    page: "হোম পেজ",
    summary: "৩ ধাপের অডিও ও এআই পাইপলাইন কার্ডসমূহ",
    enabled: true,
    fields: [
      { key: "heading", label: "সেকশন শিরোনাম", value: "কুরআনএআই কীভাবে কাজ করে" },
      { key: "step1Title", label: "ধাপ ০১ শিরোনাম", value: "হ্যান্ডস-ফ্রি স্টুডিও রেকর্ডিং" },
      { key: "step2Title", label: "ধাপ ০২ শিরোনাম", value: "প্রতি ৫ সেকেন্ডে অটো-সিঙ্ক" },
      { key: "step3Title", label: "ধাপ ০৩ শিরোনাম", value: "এআই তাজউইদ ও উস্তাদ যাচাইকরণ" },
    ],
  },
  {
    id: "purpose",
    order: 3,
    title: "দুনিয়া ও আখিরাতে কুরআনের গুরুত্ব",
    page: "হোম পেজ",
    summary: "৩টি ইন্টারঅ্যাক্টিভ ট্যাব, উদ্ধৃতি ও পয়েন্টসমূহ",
    enabled: true,
    fields: [
      { key: "heading", label: "সেকশন শিরোনাম", value: "কুরআন শেখা কেন দুনিয়া ও আখিরাত বদলে দেয়" },
      { key: "tab1", label: "ট্যাব ১ লেবেল", value: "দুনিয়ার সুন্দর জীবন" },
      { key: "tab2", label: "ট্যাব ২ লেবেল", value: "আখিরাতের মহাপুরস্কার" },
      { key: "tab3", label: "ট্যাব ৩ লেবেল", value: "কুরআন না শেখার পরিণতি" },
    ],
  },
  {
    id: "tajweed_lab",
    order: 4,
    title: "ইন্টারঅ্যাক্টিভ তাজউইদ ও মাখরাজ ল্যাব",
    page: "হোম পেজ",
    summary: "মাখরাজ, গুন্নাহ, মাদ্দ ও ক্বলক্বলাহ তুলনা কার্ড",
    enabled: true,
    fields: [
      { key: "heading", label: "সেকশন শিরোনাম", value: "সাধারণ ভুলগুলো চিনুন, শুদ্ধ তাজউইদ আয়ত্ত করুন" },
      { key: "subtext", label: "বিবরণ", value: "প্রতিটি তাজউইদের নিয়মে ক্লিক করে দেখুন সাধারণত কোথায় ভুল হয় এবং আমাদের এআই কীভাবে শনাক্ত করে।", multiline: true },
    ],
  },
  {
    id: "studio_console",
    order: 5,
    title: "তিলাওয়াত স্টুডিও ও মাইক্রোফোন প্যানেল",
    page: "তিলাওয়াত স্টুডিও",
    summary: "রেকর্ড/আপলোড ট্যাব, অটো-সিঙ্ক ব্যানার ও কন্ট্রোল টেক্সট",
    enabled: true,
    fields: [
      { key: "micTab", label: "মাইক ট্যাব টেক্সট", value: "পূর্ণ সূরা রেকর্ড (মাইক)" },
      { key: "uploadTab", label: "আপলোড ট্যাব টেক্সট", value: "অডিও ফাইল আপলোড (.mp3 / .wav)" },
      { key: "handsFreeNote", label: "হ্যান্ডস-ফ্রি ব্যানার", value: "হ্যান্ডস-ফ্রি মোড: তিলাওয়াতের সাথে সাথেই প্রতি ৫ সেকেন্ডে অটো-সাবমিট হয়।" },
      { key: "studioBadge", label: "স্টুডিও ক্লিয়ার ব্যাজ", value: "স্টুডিও ক্লিয়ার" },
    ],
  },
  {
    id: "studio_metrics",
    order: 6,
    title: "৪টি মূল মানদণ্ড ও চেকলিস্ট কার্ড",
    page: "তিলাওয়াত স্টুডিও",
    summary: "মাখরাজ, গুন্নাহ, স্পষ্টতা, ছন্দ ও ৩ ধাপের প্রস্তুতি",
    enabled: true,
    fields: [
      { key: "heading", label: "সেকশন শিরোনাম", value: "আপনার তিলাওয়াতের ৪টি মূল মানদণ্ড" },
      { key: "checklistHeading", label: "চেকলিস্ট শিরোনাম", value: "তিলাওয়াত শুরুর আগে দ্রুত চেকলিস্ট" },
      { key: "adabHeading", label: "আদব সেকশন শিরোনাম", value: "কুরআন তিলাওয়াতের ৪টি গুরুত্বপূর্ণ আদব" },
    ],
  },
  {
    id: "waqf_guide",
    order: 7,
    title: "কুরআনে ওয়াকফ (থামার চিহ্ন) সহায়িকা",
    page: "তিলাওয়াত স্টুডিও",
    summary: "৬টি ওয়াকফ চিহ্ন, নাম ও হোভার ব্যাখ্যা",
    enabled: true,
    fields: [
      { key: "heading", label: "সেকশন শিরোনাম", value: "কুরআনে থামার চিহ্ন (ওয়াকফ) চিনে নিন" },
      { key: "subtext", label: "বিবরণ", value: "যেকোনো আরবি চিহ্নের ওপর মাউস রাখুন (হোভার করুন) এবং জেনে নিন সেখানে থামবেন নাকি মিলিয়ে পড়বেন।", multiline: true },
    ],
  },
  {
    id: "contact_footer",
    order: 8,
    title: "যোগাযোগ, প্রশ্নোত্তর ও ফুটার লিংক",
    page: "যোগাযোগ ও ফুটার",
    summary: "ইমেইল, ঠিকানা, নিউজলেটার ও কপিরাইট টেক্সট",
    enabled: true,
    fields: [
      { key: "supportEmail", label: "সাপোর্ট ইমেইল", value: "support@quranai.app" },
      { key: "location", label: "প্রধান কার্যালয়", value: "ঢাকা, বাংলাদেশ (বিশ্বব্যাপী উন্মুক্ত)" },
      { key: "footerAbout", label: "ফুটার পরিচিতি", value: "আধুনিক এআই প্রযুক্তি ও অভিজ্ঞ উস্তাদদের সমন্বয়ে তৈরি হ্যান্ডস-ফ্রি কুরআন তিলাওয়াত স্টুডিও।", multiline: true },
      { key: "copyright", label: "কপিরাইট টেক্সট", value: "কুরআনএআই। সর্বস্বত্ব সংরক্ষিত।" },
    ],
  },
  {
    id: "auth_billboard",
    order: 9,
    title: "অথেন্টিকেশন 3D বিলবোর্ড স্লাইডার",
    page: "লগইন ও সাইন-আপ",
    summary: "লগইন/সাইন-আপ পেজের বাম পাশের ৩টি 3D স্লাইডের ব্যাজ, শিরোনাম ও বিবরণ",
    enabled: true,
    fields: [
      { key: "slide1Badge", label: "স্লাইড ১ — ব্যাজ", value: "লাইভ এআই তাজউইদ" },
      { key: "slide1Title", label: "স্লাইড ১ — শিরোনাম", value: "প্রতিটি হরফ ও মাখরাজের রিয়েল-টাইম বিশ্লেষণ" },
      { key: "slide1Subtitle", label: "স্লাইড ১ — বিবরণ", value: "তিলাওয়াত করলেই এআই সাথে সাথে ভুল ধরিয়ে দিয়ে শুদ্ধ উচ্চারণ শেখাবে।", multiline: true },
      { key: "slide2Badge", label: "স্লাইড ২ — ব্যাজ", value: "স্মার্ট মুসহাফ স্ক্যানার" },
      { key: "slide2Title", label: "স্লাইড ২ — শিরোনাম", value: "মাদ্দ, গুন্নাহ ও ক্বলক্বলাহ নিখুঁতভাবে চিহ্নিত" },
      { key: "slide2Subtitle", label: "স্লাইড ২ — বিবরণ", value: "আয়াতের প্রতিটি শব্দের ওপর ভিজ্যুয়াল গাইড ও তাৎক্ষণিক শ্বাস নেওয়ার নির্দেশনা।", multiline: true },
      { key: "slide3Badge", label: "স্লাইড ৩ — ব্যাজ", value: "উস্তাদ ও মাদ্রাসা কানেক্ট" },
      { key: "slide3Title", label: "স্লাইড ৩ — শিরোনাম", value: "অভিজ্ঞ উস্তাদদের সরাসরি মূল্যায়ন ও অগ্রগতি" },
      { key: "slide3Subtitle", label: "স্লাইড ৩ — বিবরণ", value: "সাধারণ শিক্ষার্থী, মাদ্রাসা ও উস্তাদ—সবার জন্য একীভূত আধুনিক প্ল্যাটফর্ম।", multiline: true },
      { key: "footerNote", label: "নিচের কপিরাইট নোট", value: "কুরআনএআই • নিরাপদ ও যাচাইকৃত প্ল্যাটফর্ম" },
    ],
  },
];
const CMS_STORAGE_KEY = "quranai_cms_sections_v1";
const FONT_STORAGE_KEY = "quranai_active_font_v1";

export function loadCmsSections(): CmsSection[] {
  if (typeof window === "undefined") return DEFAULT_CMS_SECTIONS;
  try {
    const raw = localStorage.getItem(CMS_STORAGE_KEY);
    if (!raw) return DEFAULT_CMS_SECTIONS;
    const saved = JSON.parse(raw) as CmsSection[]; const ids = new Set(saved.map((s) => s.id)); const miss = DEFAULT_CMS_SECTIONS.filter((d) => !ids.has(d.id)); return miss.length ? [...saved, ...miss] : saved;
  } catch {
    return DEFAULT_CMS_SECTIONS;
  }
}

export function saveCmsSections(sections: CmsSection[]) {
  if (typeof window === "undefined") return;
  localStorage.setItem(CMS_STORAGE_KEY, JSON.stringify(sections)); window.dispatchEvent(new Event("quranai-cms-updated"));
}

export function applySiteFont(fontId: string) {
  if (typeof window === "undefined") return;
  const found = BENGALI_FONTS.find((f) => f.id === fontId) || BENGALI_FONTS[0];
  document.documentElement.style.setProperty("--font-app-bn", found.cssValue);
  localStorage.setItem(FONT_STORAGE_KEY, found.id);
}

export function getSavedFontId(): string {
  if (typeof window === "undefined") return "LiAdorNoirrit";
  return localStorage.getItem(FONT_STORAGE_KEY) || "LiAdorNoirrit";
}
import { API_BASE } from "@/lib/api";

export async function fetchCmsFromDb<T = unknown>(key: string): Promise<T | null> {
  try {
    const res = await fetch(`${API_BASE}/api/cms/${encodeURIComponent(key)}`, { cache: "no-store" });
    if (!res.ok) return null;
    const json = await res.json();
    return (json?.data as T) ?? null;
  } catch {
    return null;
  }
}

export async function saveCmsToDb(key: string, data: unknown): Promise<boolean> {
  try {
    const token = typeof window !== "undefined" ? (localStorage.getItem("quranai_admin_token") || localStorage.getItem("token")) : null;
    const res = await fetch(`${API_BASE}/api/cms/${encodeURIComponent(key)}`, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ data }),
    });
    return res.ok;
  } catch {
    return false;
  }
}