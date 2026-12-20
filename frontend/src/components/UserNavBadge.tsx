"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

export function UserNavBadge() {
  const [user, setUser] = useState<{ name: string; avatar: string } | null>(null);

  useEffect(() => {
    function sync() {
      const token = localStorage.getItem("quranai_user_token");
      if (!token) {
        setUser(null);
        return;
      }
      const name = localStorage.getItem("quranai_user_name") || localStorage.getItem("quranai_user_email")?.split("@")[0] || "প্রোফাইল";
      const avatar = localStorage.getItem("quranai_user_avatar") || "";
      setUser({ name, avatar });
    }
    sync();
    window.addEventListener("quranai-auth-changed", sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("quranai-auth-changed", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  if (!user) {
    return (
      <Link
        href="/auth"
        className="rounded-full bg-[#064E3B] hover:bg-emerald-950 text-white px-6 py-2.5 text-sm tracking-wide font-bold shadow-sm transition"
      >
        শুরু করুন →
      </Link>
    );
  }

  return (
    <Link
      href="/profile"
      className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50/80 hover:bg-emerald-100 pl-1.5 pr-3.5 py-1 transition"
      title="প্রোফাইল এডিট করুন"
    >
      <span className="w-7 h-7 rounded-full bg-[#064E3B] text-white text-xs font-bold flex items-center justify-center overflow-hidden">
        {user.avatar ? (
          <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
        ) : (
          user.name[0].toUpperCase()
        )}
      </span>
      <span className="text-xs font-bold text-[#064E3B] max-w-[110px] truncate">{user.name}</span>
    </Link>
  );
}