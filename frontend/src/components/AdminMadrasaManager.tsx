"use client";

import { useCallback, useEffect, useState } from "react";
import { Building2, CheckCircle2, ChevronLeft, ChevronRight, Edit3, Loader2, Phone, Plus, Search, Trash2, X } from "lucide-react";
import { API_BASE } from "@/lib/api";

interface AdminMadrasa {
  id: string;
  name: string;
  eiin: string | null;
  code: string;
  division: string | null;
  district: string | null;
  upazilaThana: string | null;
  eduLevel: string | null;
  officialPhone: string | null;
  email: string | null;
  management: string | null;
  mpo: string | null;
  studType: string | null;
  isVerified: boolean;
}

const EMPTY_FORM = {
  name: "",
  eiin: "",
  division: "",
  district: "",
  upazilaThana: "",
  eduLevel: "Dakhil",
  officialPhone: "",
  email: "",
  management: "PRIVATE",
  mpo: "YES",
  studType: "CO-EDUCATION JOINT",
  isVerified: true,
};

export function AdminMadrasaManager() {
  const [items, setItems] = useState<AdminMadrasa[]>([]);
  const [total, setTotal] = useState(0);
  const [pendingCount, setPendingCount] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "false" | "true">("all");
  const [loading, setLoading] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), limit: "15", verified: filter });
      if (q.trim()) params.set("q", q.trim());
      const res = await fetch(`${API_BASE}/api/madrasas/admin/list?${params.toString()}`);
      const data = await res.json();
      if (res.ok) {
        setItems(data.madrasas || []);
        setTotal(data.total || 0);
        setPendingCount(data.pendingCount || 0);
        setTotalPages(data.totalPages || 1);
      }
    } finally {
      setLoading(false);
    }
  }, [page, filter, q]);

  useEffect(() => {
    const t = setTimeout(loadData, 200);
    return () => clearTimeout(t);
  }, [loadData]);

  function openCreate() {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setMsg(null);
    setModalOpen(true);
  }

  function openEdit(m: AdminMadrasa) {
    setEditingId(m.id);
    setForm({
      name: m.name || "",
      eiin: m.eiin || "",
      division: m.division || "",
      district: m.district || "",
      upazilaThana: m.upazilaThana || "",
      eduLevel: m.eduLevel || "",
      officialPhone: m.officialPhone || "",
      email: m.email || "",
      management: m.management || "",
      mpo: m.mpo || "",
      studType: m.studType || "",
      isVerified: m.isVerified,
    });
    setMsg(null);
    setModalOpen(true);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const url = editingId ? `${API_BASE}/api/madrasas/admin/${editingId}` : `${API_BASE}/api/madrasas/admin`;
      const method = editingId ? "PATCH" : "POST";
      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Save failed");
      setModalOpen(false);
      loadData();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Error saving");
    } finally {
      setSaving(false);
    }
  }

  async function handleQuickApprove(id: string) {
    await fetch(`${API_BASE}/api/madrasas/admin/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ isVerified: true }),
    });
    loadData();
  }

  async function handleDelete(id: string, name: string) {
    if (!confirm(`Delete "${name}"?`)) return;
    await fetch(`${API_BASE}/api/madrasas/admin/${id}`, { method: "DELETE" });
    loadData();
  }

  return (
    <div className="space-y-4">
      {/* Header + Add Button */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Building2 className="w-5 h-5 text-[#064E3B]" />
            {"\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AE\u09CD\u09AF\u09BE\u09A8\u09C7\u099C\u09AE\u09C7\u09A8\u09CD\u099F \u0993 \u09AD\u09C7\u09B0\u09BF\u09AB\u09BF\u0995\u09C7\u09B6\u09A8"} ({total.toLocaleString()})
          </h2>
          <p className="text-xs text-slate-500">
            {"\u09AA\u09C7\u09A8\u09CD\u09A1\u09BF\u0982 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AF\u09BE\u099A\u09BE\u0987 \u0995\u09B0\u09C1\u09A8 \u098F\u09AC\u0982 \u09E7\u09E7\u099F\u09BF \u0995\u09B2\u09BE\u09AE\u09C7\u09B0 \u09AF\u09C7\u0995\u09CB\u09A8\u09CB \u09A4\u09A5\u09CD\u09AF \u0986\u09AA\u09A1\u09C7\u099F \u0995\u09B0\u09C1\u09A8\u0964"}
          </p>
        </div>
        <button
          type="button"
          onClick={openCreate}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#064E3B] hover:bg-emerald-900 text-white px-4 py-2.5 text-xs font-bold shadow-sm transition cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          {"\u09A8\u09A4\u09C1\u09A8 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AF\u09CB\u0997 \u0995\u09B0\u09C1\u09A8"}
        </button>
      </div>

      {/* Filters + Search */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 text-xs font-semibold">
          <button
            type="button"
            onClick={() => { setFilter("all"); setPage(1); }}
            className={`px-3 py-1.5 rounded-lg cursor-pointer ${filter === "all" ? "bg-[#064E3B] text-white" : "text-slate-600"}`}
          >
            {"\u09B8\u09AC"}
          </button>
          <button
            type="button"
            onClick={() => { setFilter("false"); setPage(1); }}
            className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 cursor-pointer ${filter === "false" ? "bg-amber-600 text-white" : "text-amber-700"}`}
          >
            {"\u09AA\u09C7\u09A8\u09CD\u09A1\u09BF\u0982"}
            {pendingCount > 0 && (
              <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-amber-100 text-amber-800 font-bold">{pendingCount}</span>
            )}
          </button>
          <button
            type="button"
            onClick={() => { setFilter("true"); setPage(1); }}
            className={`px-3 py-1.5 rounded-lg cursor-pointer ${filter === "true" ? "bg-emerald-700 text-white" : "text-slate-600"}`}
          >
            {"\u09AD\u09C7\u09B0\u09BF\u09AB\u09BE\u09DF\u09C7\u09A1"}
          </button>
        </div>

        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1); }}
            placeholder={"\u09A8\u09BE\u09AE, EIIN, \u09AB\u09CB\u09A8 \u09AC\u09BE \u099C\u09C7\u09B2\u09BE \u09B2\u09BF\u0996\u09C7 \u0996\u09C1\u0981\u099C\u09C1\u09A8..."}
            className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 py-2 text-xs focus:border-[#064E3B] focus:outline-none"
          />
        </div>
      </div>

      {/* Table */}
      <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
            <tr>
              <th className="px-4 py-3 font-bold">{"\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE\u09B0 \u09A8\u09BE\u09AE"}</th>
              <th className="px-3 py-3 font-bold">EIIN</th>
              <th className="px-3 py-3 font-bold">{"\u098F\u09B2\u09BE\u0995\u09BE"}</th>
              <th className="px-3 py-3 font-bold">{"\u09AB\u09CB\u09A8"}</th>
              <th className="px-3 py-3 font-bold">{"\u09B8\u09CD\u099F\u09CD\u09AF\u09BE\u099F\u09BE\u09B8"}</th>
              <th className="px-4 py-3 font-bold text-right">{"\u0985\u09CD\u09AF\u09BE\u0995\u09B6\u09A8"}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={6} className="py-10 text-center text-slate-500">
                  <Loader2 className="w-5 h-5 animate-spin inline mr-2 text-[#064E3B]" />
                  Loading...
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-10 text-center text-slate-500">
                  {"\u0995\u09CB\u09A8\u09CB \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09AA\u09BE\u0993\u09DF\u09BE \u09AF\u09BE\u09DF\u09A8\u09BF\u0964"}
                </td>
              </tr>
            ) : (
              items.map((m) => (
                <tr key={m.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-semibold text-slate-900 max-w-xs truncate">{m.name}</td>
                  <td className="px-3 py-3 font-mono text-slate-600">{m.eiin || "-"}</td>
                  <td className="px-3 py-3 text-slate-600">{[m.upazilaThana, m.district].filter(Boolean).join(", ") || "-"}</td>
                  <td className="px-3 py-3 font-mono text-slate-700">
                    {m.officialPhone ? (
                      <a href={`tel:${m.officialPhone}`} className="inline-flex items-center gap-1 text-[#064E3B] hover:underline">
                        <Phone className="w-3 h-3" /> {m.officialPhone}
                      </a>
                    ) : "-"}
                  </td>
                  <td className="px-3 py-3">
                    {m.isVerified ? (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold">Verified</span>
                    ) : (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 font-semibold">Pending</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-1.5">
                    {!m.isVerified && (
                      <button
                        type="button"
                        onClick={() => handleQuickApprove(m.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-2.5 py-1 text-[11px] font-bold cursor-pointer"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => openEdit(m)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-700 px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                    >
                      <Edit3 className="w-3.5 h-3.5" /> Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(m.id, m.name)}
                      className="inline-flex items-center rounded-lg border border-rose-200 hover:bg-rose-50 text-rose-600 p-1 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>

        {/* Pagination */}
        <div className="px-4 py-3 border-t border-slate-100 bg-slate-50 flex items-center justify-between text-xs">
          <span className="text-slate-500">Page {page} of {totalPages}</span>
          <div className="flex items-center gap-2">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="p-1.5 rounded-lg border bg-white disabled:opacity-40 cursor-pointer">
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button type="button" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="p-1.5 rounded-lg border bg-white disabled:opacity-40 cursor-pointer">
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Create / Edit 11-Field Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-4">
          <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-white p-5 shadow-2xl border border-emerald-100 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">
                {editingId ? "Edit Madrasa (All 11 Fields)" : "Add New Madrasa (All 11 Fields)"}
              </h3>
              <button type="button" onClick={() => setModalOpen(false)} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            {msg && <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">{msg}</div>}

            <form onSubmit={handleSave} className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="sm:col-span-2">
                <label className="block font-bold text-slate-700 mb-1">NAME *</label>
                <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">EIIN</label>
                <input value={form.eiin} onChange={(e) => setForm({ ...form, eiin: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">MOBILE</label>
                <input value={form.officialPhone} onChange={(e) => setForm({ ...form, officialPhone: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">DIVISION</label>
                <input value={form.division} onChange={(e) => setForm({ ...form, division: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">DISTRICT</label>
                <input value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">UPAZILA / THANA</label>
                <input value={form.upazilaThana} onChange={(e) => setForm({ ...form, upazilaThana: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">EDU_LEVEL</label>
                <input value={form.eduLevel} onChange={(e) => setForm({ ...form, eduLevel: e.target.value })} placeholder="Dakhil / Alim / Fazil / Kamil" className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">EMAIL</label>
                <input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">MANAGEMENT</label>
                <input value={form.management} onChange={(e) => setForm({ ...form, management: e.target.value })} placeholder="PRIVATE / PUBLIC" className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">MPO</label>
                <input value={form.mpo} onChange={(e) => setForm({ ...form, mpo: e.target.value })} placeholder="YES / NO" className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">STUD_TYPE</label>
                <input value={form.studType} onChange={(e) => setForm({ ...form, studType: e.target.value })} placeholder="BOYS / GIRLS / CO-EDUCATION JOINT" className="w-full rounded-xl border border-slate-200 px-3 py-2" />
              </div>
              <div className="sm:col-span-2 flex items-center gap-2 pt-1">
                <input id="isVerifiedChk" type="checkbox" checked={form.isVerified} onChange={(e) => setForm({ ...form, isVerified: e.target.checked })} />
                <label htmlFor="isVerifiedChk" className="font-bold text-slate-700">Verified (Publicly visible in signup directory)</label>
              </div>

              <div className="sm:col-span-2 flex justify-end gap-2 pt-2 border-t border-slate-100">
                <button type="button" onClick={() => setModalOpen(false)} className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-600 cursor-pointer">Cancel</button>
                <button type="submit" disabled={saving} className="rounded-xl bg-[#064E3B] hover:bg-emerald-900 text-white px-5 py-2 font-bold cursor-pointer disabled:opacity-60">
                  {saving ? "Saving..." : "Save Madrasa"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}