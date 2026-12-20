"use client";
import { UserNavBadge } from "@/components/UserNavBadge";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRight, LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { clearAuth, getStoredUser } from "@/lib/api";

export function Navbar() {
  const pathname = usePathname();
  const [user, setUser] = useState<{ fullName: string; role: string } | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setUser(getStoredUser());
    setMobileOpen(false);
  }, [pathname]);

  const links = [
        { href: "/studio", label: "তিলাওয়াত স্টুডিও" },
    { href: "/contact", label: "যোগাযোগ" },
  ];

  if (pathname?.startsWith("/admin")) return null;

  return (
    <header className="sticky top-0 z-50 bg-white/90 backdrop-blur-lg border-b border-slate-200/80">
      <div className="w-full px-6 sm:px-10 lg:px-16 h-20 flex items-center justify-between gap-6">
        <Link href="/" className="flex items-center gap-3 group shrink-0">
          <div className="w-10 h-10 rounded-xl bg-[#064E3B] group-hover:bg-emerald-950 text-white flex items-center justify-center font-bold text-lg shadow-sm transition">
            ক
          </div>
          <div className="flex flex-col">
            <span className="font-bold text-xl tracking-tight text-slate-900 leading-none">
              কুরআনএআই
            </span>
            <span className="text-[11px] font-semibold text-emerald-800 mt-0.5">
              শুদ্ধ তিলাওয়াত ও তাজউইদ
            </span>
          </div>
        </Link>

        <nav className="hidden md:flex items-center gap-2">
          {links.map((l) => {
            const active = pathname === l.href;
            if (pathname?.startsWith("/admin")) return null;

  return (
              <Link
                key={l.href}
                href={l.href}
                className={`px-4 py-2.5 rounded-xl text-[15px] font-semibold transition ${
                  active
                    ? "bg-emerald-50 text-[#064E3B]"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-100/80"
                }`}
              >
                {l.label === "অ্যাডমিন" ? (
                  <span className="inline-flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4" /> অ্যাডমিন
                  </span>
                ) : (
                  l.label
                )}
              </Link>
            );
          })}
        </nav>

        <div className="hidden md:flex items-center gap-3 shrink-0">
          {user ? (
            <>
              <span className="text-sm font-semibold text-slate-700">{user.fullName}</span>
              <button
                type="button"
                onClick={() => {
                  clearAuth();
                  setUser(null);
                }}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 transition"
              >
                <LogOut className="w-4 h-4" /> লগ আউট
              </button>
            </>
          ) : (
            <>
              <UserNavBadge />
</>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          className="md:hidden p-2 rounded-xl border border-slate-200 text-slate-700"
          aria-label="মেনু"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-slate-200 bg-white px-6 py-4 space-y-2">
          {links.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`block px-4 py-2.5 rounded-xl text-sm font-semibold ${
                pathname === l.href ? "bg-emerald-50 text-[#064E3B]" : "text-slate-700"
              }`}
            >
              {l.label}
            </Link>
          ))}
          <div className="pt-2 border-t border-slate-100">
            <UserNavBadge />
          </div>
        </div>
      )}
    </header>
  );
}