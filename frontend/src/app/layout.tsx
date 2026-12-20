import type { Metadata } from "next";
import { CmsHydrator } from "@/components/CmsHydrator";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import "./globals.css";

export const metadata: Metadata = {
  title: "কুরআনএআই — হ্যান্ডস-ফ্রি কুরআন তিলাওয়াত ও তাজউইদ স্টুডিও",
  description: "আধুনিক এআই প্রযুক্তিতে শুদ্ধ কুরআন তিলাওয়াত শিখুন ও প্রতিদিন অভ্যাস গড়ে তুলুন।",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="bn" suppressHydrationWarning>
      <body className="antialiased bg-[#FAFAF8] text-slate-900 min-h-screen flex flex-col">
        <CmsHydrator />
        <Navbar />
        <div className="flex-1 flex flex-col">{children}</div>
        <Footer />
      </body>
    </html>
  );
}