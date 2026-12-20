"use client";

import { useEffect, useRef, useState } from "react";
import { Building2, Check, ChevronDown, ChevronLeft, ChevronRight, Globe, Loader2, MapPin, Phone, Plus, Search, X } from "lucide-react";
import { API_BASE } from "@/lib/api";

export interface MadrasaItem {
  id: string;
  code: string;
  teacherInviteCode?: string;
  eiin?: string | null;
  name: string;
  division?: string | null;
  district: string;
  upazilaThana?: string | null;
  eduLevel?: string | null;
  type: string;
}

interface Props {
  codeValue: string;
  onSelect: (code: string, name: string) => void;
  placeholder?: string;
  mode?: "student" | "teacher";
}

export function MadrasaCombobox({
  codeValue,
  onSelect,
  placeholder = "\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE\u09B0 \u09A8\u09BE\u09AE \u09AC\u09BE EIIN \u09B2\u09BF\u0996\u09C7 \u0996\u09C1\u0981\u099C\u09C1\u09A8...",
  mode = "student",
}: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [list, setList] = useState<MadrasaItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [selectedName, setSelectedName] = useState("");
  const [loading, setLoading] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  // Popup 1: 3-Column Directory
  const [dirOpen, setDirOpen] = useState(false);
  const [divisions, setDivisions] = useState<string[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [upazilas, setUpazilas] = useState<string[]>([]);
  const [selDiv, setSelDiv] = useState("");
  const [selDist, setSelDist] = useState("");
  const [selUpz, setSelUpz] = useState("");
  const [dirSearch, setDirSearch] = useState("");
  const [dirPage, setDirPage] = useState(1);
  const [dirTotalPages, setDirTotalPages] = useState(1);
  const [dirTotal, setDirTotal] = useState(0);
  const [dirItems, setDirItems] = useState<MadrasaItem[]>([]);
  const [dirLoading, setDirLoading] = useState(false);

  // Popup 2: Add Own Madrasa (Pending Verification)
  const [addOpen, setAddOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newDistrict, setNewDistrict] = useState("");
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [pendingNotice, setPendingNotice] = useState(false);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  // Dropdown fetch (5 initial, 15 when searching)
  useEffect(() => {
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const limit = query.trim() ? 15 : 5;
        const url = `${API_BASE}/api/madrasas?limit=${limit}${query.trim() ? `&q=${encodeURIComponent(query.trim())}` : ""}`;
        const res = await fetch(url);
        const data = await res.json();
        if (res.ok && Array.isArray(data.madrasas)) {
          setList(data.madrasas);
          setTotalCount(data.total || data.madrasas.length);
        }
      } catch {
        // Ignore network errors
      } finally {
        setLoading(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  // Directory locations fetch
  useEffect(() => {
    if (!dirOpen) return;
    (async () => {
      try {
        const params = new URLSearchParams();
        if (selDiv) params.set("division", selDiv);
        if (selDist) params.set("district", selDist);
        const res = await fetch(`${API_BASE}/api/madrasas/locations?${params.toString()}`);
        const data = await res.json();
        if (res.ok) {
          setDivisions(data.divisions || []);
          setDistricts(data.districts || []);
          setUpazilas(data.upazilas || []);
        }
      } catch {
        // Ignore
      }
    })();
  }, [dirOpen, selDiv, selDist]);

  // Directory list fetch
  useEffect(() => {
    if (!dirOpen) return;
    const timer = setTimeout(async () => {
      setDirLoading(true);
      try {
        const params = new URLSearchParams({ page: String(dirPage), limit: "18" });
        if (selDiv) params.set("division", selDiv);
        if (selDist) params.set("district", selDist);
        if (selUpz) params.set("upazila", selUpz);
        if (dirSearch.trim()) params.set("q", dirSearch.trim());
        const res = await fetch(`${API_BASE}/api/madrasas?${params.toString()}`);
        const data = await res.json();
        if (res.ok) {
          setDirItems(data.madrasas || []);
          setDirTotal(data.total || 0);
          setDirTotalPages(data.totalPages || 1);
        }
      } catch {
        // Ignore
      } finally {
        setDirLoading(false);
      }
    }, 200);
    return () => clearTimeout(timer);
  }, [dirOpen, selDiv, selDist, selUpz, dirSearch, dirPage]);

  function pickMadrasa(m: MadrasaItem) {
    const code = mode === "teacher" && m.teacherInviteCode ? m.teacherInviteCode : m.code;
    setSelectedName(m.name);
    onSelect(code, m.name);
    setPendingNotice(false);
    setOpen(false);
    setDirOpen(false);
  }

  async function handleAddSubmit(e: React.FormEvent) {
    e.preventDefault();
    setAddError(null);
    setAdding(true);
    try {
      const res = await fetch(`${API_BASE}/api/madrasas`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: newName.trim(),
          officialPhone: newPhone.trim(),
          district: newDistrict.trim() || undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to add madrasa");
      const m: MadrasaItem = data.madrasa;
      const code = mode === "teacher" && m.teacherInviteCode ? m.teacherInviteCode : m.code;
      setSelectedName(m.name);
      onSelect(code, m.name);
      setPendingNotice(Boolean(data.pendingVerification));
      setAddOpen(false);
      setNewName("");
      setNewPhone("");
      setNewDistrict("");
    } catch (err) {
      setAddError(err instanceof Error ? err.message : "Error saving madrasa");
    } finally {
      setAdding(false);
    }
  }

  return (
    <div ref={wrapRef} className="relative">
      {/* Trigger Button */}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-left text-sm hover:border-[#064E3B] focus:border-[#064E3B] focus:outline-none transition cursor-pointer"
      >
        <span className="flex items-center gap-2 truncate">
          <Building2 className="w-4 h-4 text-slate-400 shrink-0" />
          <span className={selectedName || codeValue ? "text-slate-900 font-medium truncate" : "text-slate-400 truncate"}>
            {selectedName || (codeValue ? codeValue : placeholder)}
          </span>
        </span>
        <ChevronDown className={`w-4 h-4 text-slate-400 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {pendingNotice && (
        <p className="mt-1.5 text-[11px] font-medium text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
          {"\u2713 \u0986\u09AA\u09A8\u09BE\u09B0 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AF\u09CB\u0997 \u09B9\u09DF\u09C7\u099B\u09C7\u0964 \u0985\u09CD\u09AF\u09BE\u09A1\u09AE\u09BF\u09A8 \u09AB\u09CB\u09A8\u09C7 \u09AF\u09BE\u099A\u09BE\u0987 \u0995\u09B0\u09C7 \u09A4\u09BE\u09B2\u09BF\u0995\u09BE\u09DF \u09AA\u09CD\u09B0\u0995\u09BE\u09B6 \u0995\u09B0\u09AC\u09C7\u09A8\u0964"}
        </p>
      )}

      {/* Dropdown Panel */}
      {open && (
        <div className="absolute z-40 mt-1.5 w-full rounded-2xl border border-emerald-100 bg-white shadow-xl overflow-hidden">
          <div className="p-2.5 border-b border-slate-100">
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={"\u09A8\u09BE\u09AE, \u099C\u09C7\u09B2\u09BE \u09AC\u09BE EIIN \u09B2\u09BF\u0996\u09C7 \u0996\u09C1\u0981\u099C\u09C1\u09A8..."}
                className="w-full rounded-xl border border-slate-200 pl-9 pr-3 py-2 text-xs focus:border-[#064E3B] focus:outline-none"
                autoFocus
              />
            </div>
          </div>

          <div className="max-h-56 overflow-y-auto divide-y divide-slate-50">
            {loading ? (
              <div className="py-6 flex items-center justify-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-[#064E3B]" />
                {"\u0996\u09CB\u0981\u099C\u09BE \u09B9\u099A\u09CD\u099B\u09C7..."}
              </div>
            ) : list.length === 0 ? (
              <div className="py-5 px-4 text-center text-xs text-slate-500">
                {"\u0995\u09CB\u09A8\u09CB \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AA\u09BE\u0993\u09DF\u09BE \u09AF\u09BE\u09DF\u09A8\u09BF\u0964"}
              </div>
            ) : (
              list.map((m) => {
                const isSel = codeValue === m.code || codeValue === m.teacherInviteCode;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => pickMadrasa(m)}
                    className={`w-full px-3.5 py-2.5 text-left flex items-center justify-between gap-2 hover:bg-emerald-50/70 transition cursor-pointer ${
                      isSel ? "bg-emerald-50" : ""
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-800 truncate">{m.name}</p>
                      <p className="text-[11px] text-slate-500 truncate">
                        {[m.upazilaThana, m.district].filter(Boolean).join(", ")} {m.eiin ? `\u2022 EIIN: ${m.eiin}` : ""}
                      </p>
                    </div>
                    {isSel && <Check className="w-4 h-4 text-[#064E3B] shrink-0" />}
                  </button>
                );
              })
            )}
          </div>

          {/* Bottom 2 Separate Action Buttons */}
          <div className="p-2.5 bg-slate-50 border-t border-slate-100 flex flex-col gap-1.5">
            <button
              type="button"
              onClick={() => { setOpen(false); setDirOpen(true); }}
              className="w-full flex items-center justify-center gap-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-[#064E3B] py-2 px-3 text-xs font-bold transition cursor-pointer"
            >
              <Globe className="w-3.5 h-3.5" />
              {"\u0986\u09AA\u09A8\u09BE\u09B0 \u0986\u0993\u09A4\u09BE\u09A7\u09C0\u09A8 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09A6\u09C7\u0996\u09C1\u09A8"} ({totalCount.toLocaleString()}+)
            </button>
            <button
              type="button"
              onClick={() => { setOpen(false); setNewName(query.trim()); setAddOpen(true); }}
              className="w-full flex items-center justify-center gap-1.5 rounded-xl border border-dashed border-emerald-400 hover:bg-white text-emerald-800 py-1.5 px-3 text-xs font-semibold transition cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              {"\u0986\u09AE\u09BE\u09B0 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AF\u09CB\u0997 \u0995\u09B0\u09C1\u09A8"}
            </button>
          </div>
        </div>
      )}

      {/* POPUP 1: 3-Column Madrasa Directory */}
      {dirOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-3 sm:p-5">
          <div className="w-full max-w-4xl max-h-[90vh] flex flex-col rounded-2xl bg-white shadow-2xl border border-emerald-100 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between bg-emerald-50/50">
              <div>
                <h3 className="text-sm sm:text-base font-bold text-slate-900 flex items-center gap-2">
                  <MapPin className="w-4 h-4 text-[#064E3B]" />
                  {"\u09AC\u09BE\u0982\u09B2\u09BE\u09A6\u09C7\u09B6 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09A1\u09BF\u09B0\u09C7\u0995\u09CD\u099F\u09B0\u09BF"}
                </h3>
                <p className="text-[11px] text-slate-500">
                  {"\u09AC\u09BF\u09AD\u09BE\u0997, \u099C\u09C7\u09B2\u09BE \u0993 \u0989\u09AA\u099C\u09C7\u09B2\u09BE \u09A8\u09BF\u09B0\u09CD\u09AC\u09BE\u099A\u09A8 \u0995\u09B0\u09C7 \u0986\u09AA\u09A8\u09BE\u09B0 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u0996\u09C1\u0981\u099C\u09C7 \u09A8\u09BF\u09A8"} ({dirTotal.toLocaleString()})
                </p>
              </div>
              <button type="button" onClick={() => setDirOpen(false)} className="text-slate-400 hover:text-slate-700 cursor-pointer p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* 3-Column Filters + Search */}
            <div className="p-4 border-b border-slate-100 space-y-3 bg-white">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <select
                  value={selDiv}
                  onChange={(e) => { setSelDiv(e.target.value); setSelDist(""); setSelUpz(""); setDirPage(1); }}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium focus:border-[#064E3B] focus:outline-none"
                >
                  <option value="">{"\u09E7. \u09B8\u09AC \u09AC\u09BF\u09AD\u09BE\u0997 (Division)"}</option>
                  {divisions.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>

                <select
                  value={selDist}
                  disabled={!selDiv}
                  onChange={(e) => { setSelDist(e.target.value); setSelUpz(""); setDirPage(1); }}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium disabled:bg-slate-50 disabled:text-slate-400 focus:border-[#064E3B] focus:outline-none"
                >
                  <option value="">{"\u09E8. \u09B8\u09AC \u099C\u09C7\u09B2\u09BE (District)"}</option>
                  {districts.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>

                <select
                  value={selUpz}
                  disabled={!selDist}
                  onChange={(e) => { setSelUpz(e.target.value); setDirPage(1); }}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium disabled:bg-slate-50 disabled:text-slate-400 focus:border-[#064E3B] focus:outline-none"
                >
                  <option value="">{"\u09E9. \u09B8\u09AC \u0989\u09AA\u099C\u09C7\u09B2\u09BE / \u09A5\u09BE\u09A8\u09BE"}</option>
                  {upazilas.map((u) => <option key={u} value={u}>{u}</option>)}
                </select>
              </div>

              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={dirSearch}
                  onChange={(e) => { setDirSearch(e.target.value); setDirPage(1); }}
                  placeholder={"\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE\u09B0 \u09A8\u09BE\u09AE \u09AC\u09BE EIIN \u09B2\u09BF\u0996\u09C7 \u09AB\u09BF\u09B2\u09CD\u099F\u09BE\u09B0 \u0995\u09B0\u09C1\u09A8..."}
                  className="w-full rounded-xl border border-slate-200 pl-9 pr-3 py-2 text-xs focus:border-[#064E3B] focus:outline-none"
                />
              </div>
            </div>

            {/* 3-Column Results Grid */}
            <div className="flex-1 overflow-y-auto p-4">
              {dirLoading ? (
                <div className="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
                  <Loader2 className="w-5 h-5 animate-spin text-[#064E3B]" />
                  {"\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09B2\u09CB\u09A1 \u09B9\u099A\u09CD\u099B\u09C7..."}
                </div>
              ) : dirItems.length === 0 ? (
                <div className="py-10 text-center space-y-2">
                  <p className="text-xs text-slate-500">{"\u098F\u0987 \u09AB\u09BF\u09B2\u09CD\u099F\u09BE\u09B0\u09C7 \u0995\u09CB\u09A8\u09CB \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AA\u09BE\u0993\u09DF\u09BE \u09AF\u09BE\u09DF\u09A8\u09BF\u0964"}</p>
                  <button
                    type="button"
                    onClick={() => { setDirOpen(false); setAddOpen(true); }}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#064E3B] text-white px-4 py-2 text-xs font-semibold cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    {"\u0986\u09AE\u09BE\u09B0 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AF\u09CB\u0997 \u0995\u09B0\u09C1\u09A8"}
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                  {dirItems.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => pickMadrasa(m)}
                      className="rounded-xl border border-slate-200 hover:border-emerald-500 hover:bg-emerald-50/60 p-3 text-left transition cursor-pointer flex flex-col justify-between gap-1.5"
                    >
                      <p className="text-xs font-bold text-slate-800 line-clamp-2">{m.name}</p>
                      <div className="flex items-center justify-between text-[10px] text-slate-500">
                        <span className="truncate">{[m.upazilaThana, m.district].filter(Boolean).join(", ")}</span>
                        {m.eiin && <span className="shrink-0 font-mono bg-slate-100 px-1.5 py-0.5 rounded">{m.eiin}</span>}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Pagination Footer */}
            <div className="px-4 py-3 border-t border-slate-100 bg-slate-50 flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={() => { setDirOpen(false); setAddOpen(true); }}
                className="inline-flex items-center gap-1 font-semibold text-[#064E3B] hover:underline cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                {"\u09A4\u09BE\u09B2\u09BF\u0995\u09BE\u09DF \u09A8\u09C7\u0987? \u09A8\u09A4\u09C1\u09A8 \u09AF\u09CB\u0997 \u0995\u09B0\u09C1\u09A8"}
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={dirPage <= 1}
                  onClick={() => setDirPage((p) => Math.max(1, p - 1))}
                  className="p-1.5 rounded-lg border border-slate-200 bg-white disabled:opacity-40 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <span className="font-semibold text-slate-700">{dirPage} / {dirTotalPages}</span>
                <button
                  type="button"
                  disabled={dirPage >= dirTotalPages}
                  onClick={() => setDirPage((p) => Math.min(dirTotalPages, p + 1))}
                  className="p-1.5 rounded-lg border border-slate-200 bg-white disabled:opacity-40 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* POPUP 2: Add Own Madrasa (Pending Admin Verification) */}
      {addOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-2xl border border-emerald-100 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Plus className="w-5 h-5 text-[#064E3B]" />
                <h3 className="text-sm font-bold text-slate-900">{"\u0986\u09AE\u09BE\u09B0 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AF\u09CB\u0997 \u0995\u09B0\u09C1\u09A8"}</h3>
              </div>
              <button type="button" onClick={() => setAddOpen(false)} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-slate-600 leading-relaxed">
              {"\u0986\u09AA\u09A8\u09BE\u09B0 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE\u09B0 \u09A8\u09BE\u09AE \u098F\u09AC\u0982 \u09AA\u09CD\u09B0\u09BF\u09A8\u09CD\u09B8\u09BF\u09AA\u09BE\u09B2 \u09AC\u09BE \u09B9\u09C1\u099C\u09C1\u09B0\u09C7\u09B0 \u09AE\u09CB\u09AC\u09BE\u0987\u09B2 \u09A8\u09AE\u09CD\u09AC\u09B0 \u09A6\u09BF\u09A8\u0964 \u0985\u09CD\u09AF\u09BE\u09A1\u09AE\u09BF\u09A8 \u09AF\u09BE\u099A\u09BE\u0987 \u0995\u09B0\u09C7 \u09A4\u09BE\u09B2\u09BF\u0995\u09BE\u09DF \u09AF\u09C1\u0995\u09CD\u09A4 \u0995\u09B0\u09C7 \u09A6\u09C7\u09AC\u09C7\u09A8\u0964"}
            </p>

            {addError && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700 font-medium">
                {addError}
              </div>
            )}

            <form onSubmit={handleAddSubmit} className="space-y-3">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  {"\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE\u09B0 \u09AA\u09C2\u09B0\u09CD\u09A3 \u09A8\u09BE\u09AE *"}
                </label>
                <input
                  type="text"
                  required
                  minLength={3}
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder={"\u09AF\u09C7\u09AE\u09A8: \u099C\u09BE\u09AE\u09BF\u09DF\u09BE \u0987\u09B8\u09B2\u09BE\u09AE\u09BF\u09DF\u09BE \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE"}
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  {"\u09AA\u09CD\u09B0\u09BF\u09A8\u09CD\u09B8\u09BF\u09AA\u09BE\u09B2 \u09AC\u09BE \u09B9\u09C1\u099C\u09C1\u09B0\u09C7\u09B0 \u09AE\u09CB\u09AC\u09BE\u0987\u09B2 \u09A8\u09AE\u09CD\u09AC\u09B0 *"}
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="tel"
                    required
                    minLength={10}
                    value={newPhone}
                    onChange={(e) => setNewPhone(e.target.value)}
                    placeholder="01XXXXXXXXX"
                    className="w-full rounded-xl border border-slate-200 pl-10 pr-3.5 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  {"\u099C\u09C7\u09B2\u09BE (\u0990\u099A\u09CD\u099B\u09BF\u0995)"}
                </label>
                <input
                  type="text"
                  value={newDistrict}
                  onChange={(e) => setNewDistrict(e.target.value)}
                  placeholder={"\u09AF\u09C7\u09AE\u09A8: \u09A2\u09BE\u0995\u09BE"}
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-[#064E3B] focus:outline-none"
                />
              </div>

              <div className="flex gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setAddOpen(false)}
                  className="flex-1 rounded-xl border border-slate-200 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
                >
                  {"\u09AC\u09BE\u09A4\u09BF\u09B2"}
                </button>
                <button
                  type="submit"
                  disabled={adding}
                  className="flex-1 rounded-xl bg-[#064E3B] hover:bg-emerald-900 text-white py-2.5 text-xs font-bold transition disabled:opacity-60 cursor-pointer"
                >
                  {adding ? "\u09B8\u0982\u09B0\u0995\u09CD\u09B7\u09A3 \u09B9\u099A\u09CD\u099B\u09C7..." : "\u09B8\u09BE\u09AC\u09AE\u09BF\u099F \u0995\u09B0\u09C1\u09A8"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}