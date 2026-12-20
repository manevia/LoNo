import { useCallback, useEffect, useState } from "react";
import { api, errorText } from "@/lib/api";
import { toast } from "sonner";
import { Globe2, ShieldCheck, Radio, Plus, ChevronLeft, ChevronRight } from "lucide-react";

const root = "/admin/partnerships";
const modes = ["external_link", "authorized_embed", "licensed_retransmission", "channel_carriage", "content_licensing", "co_production", "advertising", "app_distribution", "simulcast"];
const stages = ["prospect", "negotiation", "review", "approved", "revoked"];
const transitions = { prospect: ["negotiation", "revoked"], negotiation: ["review", "revoked"], review: ["negotiation", "approved", "revoked"], approved: ["revoked"], revoked: [] };
const stageLabel = { prospect: "Prospect", negotiation: "Negotiation", review: "In review", approved: "Approved scope", revoked: "Revoked" };
const display = (s) => s.replaceAll("_", " ");
const input = "w-full rounded-lg bg-[#191919] border border-white/15 px-3 py-2 text-sm";
const btn = "rounded-lg border border-white/15 px-3 py-2 text-sm hover:bg-white/10 disabled:opacity-40";
const panel = "rounded-2xl border border-white/10 bg-[#121212] p-4 md:p-5";
const initial = { partner: "", title: "", mode: "channel_carriage", direction: "outgoing", asset_kind: "station", asset_ref: "", territories: "", rights_start: "", rights_end: "", agreement_ref: "", rights_holder: "", official_url: "", delivery: "none", technical_requirements: "", commercial_terms: "", notes: "", rights_verified: false, technical_reviewed: false, commercial_reviewed: false, revision: 0 };

function DealForm({ row, onClose, onSaved }) {
  const [form, setForm] = useState(() => row ? { ...Object.fromEntries(Object.keys(initial).map(k => [k, row[k] ?? initial[k]])), territories: row.territories.join(", ") } : initial);
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }));
  const field = (k, label, type = "text", required = false) => <label className="space-y-1 block"><span className="text-xs text-gray-300">{label}</span><input className={input} type={type} value={form[k]} required={required} onChange={e => set(k, e.target.value)} /></label>;
  const select = (k, label, values) => <label className="space-y-1 block"><span className="text-xs text-gray-300">{label}</span><select className={input} value={form[k]} onChange={e => set(k, e.target.value)}>{values.map(v => <option key={v} value={v}>{display(v)}</option>)}</select></label>;
  const area = (k, label) => <label className="block space-y-1"><span className="text-xs text-gray-300">{label}</span><textarea className={input} rows={2} value={form[k]} maxLength={2000} onChange={e => set(k, e.target.value)} /></label>;
  const save = async e => {
    e.preventDefault(); setBusy(true);
    const data = { ...form, territories: form.territories.split(/[ ,]+/).filter(Boolean), rights_start: form.rights_start || null, rights_end: form.rights_end || null };
    try {
      if (row) await api.put(root + "/" + row.id, data); else await api.post(root, data);
      toast.success("Partnership saved"); onSaved();
    } catch (err) { toast.error(errorText(err)); } finally { setBusy(false); }
  };
  return <form className={panel + " space-y-4"} onSubmit={save}>
    <div className="flex items-center justify-between"><h3 className="font-semibold">{row ? "Edit scope" : "Register a partnership prospect"}</h3><button type="button" onClick={onClose} className={btn}>Cancel</button></div>
    <div className="grid sm:grid-cols-2 gap-3">
      {field("partner", "Partner / broadcaster", "text", true)}{field("title", "Proposal or agreement title", "text", true)}
      {select("mode", "Partnership model", modes)}{select("direction", "Distribution direction", ["outgoing", "incoming", "mutual"])}
      {select("asset_kind", "Asset type", ["station", "content", "external", "service"])}{field("asset_ref", "LoNo station/content ID or partner asset reference", "text", true)}
      {field("territories", "Territories (two-letter codes, e.g. LR, GH)")}{select("delivery", "Proposed delivery method", ["none", "link", "embed", "HLS", "SRT", "RTMP", "satellite", "IPTV", "OTT", "file", "other"])}
      {field("rights_start", "Rights start", "date")}{field("rights_end", "Rights end (inclusive)", "date")}
      {field("rights_holder", "Rights holder")}{field("agreement_ref", "Written permission / contract reference")}
      {field("official_url", "Official public information URL (HTTPS)", "url")}
    </div>
    {area("technical_requirements", "Signal, encoding, EPG, security and delivery requirements")}
    {area("commercial_terms", "Commercial terms, sponsorship, carriage fees and revenue share")}
    {area("notes", "Negotiation notes and next steps")}
    <p className="text-xs text-gray-400">Do not enter credentials, signed playback URLs, personal data or confidential contract contents. Record references and approved summaries only.</p>
    <div className="flex flex-wrap gap-4 text-sm">{[["rights_verified", "Written rights verified"], ["technical_reviewed", "Technical review completed"], ["commercial_reviewed", "Commercial review completed"]].map(([k, label]) => <label key={k} className="flex items-center gap-2"><input type="checkbox" checked={form[k]} onChange={e => set(k, e.target.checked)} />{label}</label>)}</div>
    <button className="rounded-lg bg-[#FFB000] text-black px-4 py-2 font-semibold text-sm disabled:opacity-40" disabled={busy}>{busy ? "Saving…" : "Save scope"}</button>
  </form>;
}

export default function DistributionHub() {
  const [data, setData] = useState(null);
  const [offset, setOffset] = useState(0);
  const [edit, setEdit] = useState(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [decision, setDecision] = useState(null);
  const [reason, setReason] = useState("");
  const [guide, setGuide] = useState(null);
  const load = useCallback(async () => {
    try { const r = await api.get(root, { params: { offset } }); setData(r.data); setError(""); }
    catch (e) { setError(errorText(e)); }
  }, [offset]);
  useEffect(() => { load(); }, [load]);
  const applyDecision = async e => {
    e.preventDefault(); setBusy(true);
    try { await api.post(root + "/" + decision.row.id + "/decision", { stage: decision.stage, revision: decision.row.revision, reason }); toast.success("Decision recorded"); setDecision(null); setGuide(null); await load(); }
    catch (err) { toast.error(errorText(err)); } finally { setBusy(false); }
  };
  const preview = async (row, territory) => {
    try { const r = await api.get(root + "/" + row.id + "/guide-preview", { params: { territory } }); setGuide(r.data); }
    catch (err) { toast.error(errorText(err)); }
  };
  return <div className="space-y-5" data-testid="distribution-hub">
    <div className="flex flex-wrap justify-between items-start gap-3">
      <div><div className="flex gap-2 items-center text-[#FFB000]"><Globe2 size={20} /><span className="text-sm">Global Distribution</span></div><h2 className="text-2xl font-semibold mt-1">Media Partnerships Hub</h2><p className="text-sm text-gray-400 mt-2">Manage broadcaster proposals, rights, technical reviews and commercial arrangements.</p></div>
      <button className={btn + " flex items-center gap-2"} onClick={() => { setEdit(null); setOpen(true); }}><Plus size={16} /> New prospect</button>
    </div>
    <div className="rounded-xl border border-[#FFB000]/25 bg-[#FFB000]/5 p-3 flex items-start gap-2 text-sm text-gray-300"><ShieldCheck className="shrink-0 text-[#FFB000]" size={19} /> Approval records an internal reviewed scope only. No feed is connected or published by this hub.</div>
    {error && <div role="alert" className="text-red-300">{error} <button className={btn} onClick={load}>Retry</button></div>}
    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">{stages.map(s => <div className={panel} key={s}><div className="text-xs text-gray-400">{stageLabel[s]}</div><div className="text-2xl font-semibold">{data?.counts[s] ?? "–"}</div></div>)}</div>
    {open && <DealForm key={edit?.id || "new"} row={edit} onClose={() => setOpen(false)} onSaved={() => { setOpen(false); load(); }} />}
    {decision && <form className={panel + " space-y-3"} onSubmit={applyDecision}><h3 className="font-semibold">{stageLabel[decision.stage]}: {decision.row.title}</h3><label className="block text-sm">Decision reason<textarea className={input + " mt-1"} value={reason} minLength={3} maxLength={500} required onChange={e => setReason(e.target.value)} /></label><div className="flex gap-2"><button className={btn} disabled={busy}>Record decision</button><button type="button" className={btn} onClick={() => setDecision(null)}>Cancel</button></div></form>}
    {guide && <section className={panel + " space-y-3"}><div className="flex justify-between"><h3 className="font-semibold flex items-center gap-2"><Radio size={17} /> Programme guide preview: {guide.station} ({guide.territory})</h3><button className={btn} onClick={() => setGuide(null)}>Close</button></div><p className="text-xs text-gray-400">Internal schedule preview, not a transmission feed.</p>{guide.programmes.length ? guide.programmes.map((p, i) => <div key={i} className="border-t border-white/10 pt-2 text-sm">{p.title}<div className="text-gray-400 text-xs">{new Date(p.start).toLocaleString()} – {new Date(p.end).toLocaleString()}</div></div>) : <p className="text-gray-400 text-sm">No upcoming programmes inside the rights window.</p>}</section>}
    {!data && !error && <p className="text-sm text-gray-400">Loading partnerships…</p>}
    {data?.items.length === 0 && <div className={panel + " text-center text-gray-400 text-sm"}>No partnerships registered. Add an initial DStv, CANAL+, StarTimes or other prospect when ready.</div>}
    {data?.items.map(row => <article className={panel + " space-y-3"} key={row.id}>
      <div className="flex justify-between flex-wrap gap-2"><div><p className="text-xs text-gray-400">{row.partner}</p><h3 className="font-semibold text-lg">{row.title}</h3><p className="text-sm text-gray-400 capitalize">{display(row.mode)} · {row.direction} · {row.delivery}</p></div><div className="text-right"><span className="text-sm text-[#FFB000]">{stageLabel[row.stage]}</span><p className="text-xs text-gray-400">{row.planning_ready ? "Internally ready for planning" : row.rights_current ? "Rights window current" : "No current rights window"}</p></div></div>
      <div className="grid sm:grid-cols-2 gap-2 text-sm text-gray-300"><p>Asset: {row.asset_ref}</p><p>Territories: {row.territories.join(", ") || "Not specified"}</p><p>Rights: {row.rights_start || "—"} to {row.rights_end || "—"}</p><p>Agreement: {row.agreement_ref || "Not recorded"}</p></div>
      <details className="text-sm text-gray-300 border-t border-white/10 pt-2">
        <summary className="cursor-pointer">Review scope and commercial details</summary>
        <dl className="grid sm:grid-cols-2 gap-3 mt-3">
          {[["Rights holder", row.rights_holder], ["Official information", row.official_url], ["Technical requirements", row.technical_requirements], ["Commercial terms", row.commercial_terms], ["Negotiation notes", row.notes]].map(([label, value]) => <div key={label}><dt className="text-xs text-gray-400">{label}</dt><dd className="whitespace-pre-wrap break-words">{value || "Not recorded"}</dd></div>)}
          <div><dt className="text-xs text-gray-400">Recorded reviews</dt><dd>{[row.rights_verified && "Rights", row.technical_reviewed && "Technical", row.commercial_reviewed && "Commercial"].filter(Boolean).join(" · ") || "None"}</dd></div>
        </dl>
      </details>
      {row.blockers.length > 0 && <p className="text-xs text-orange-300">Outstanding: {row.blockers.join(" · ")}</p>}
      {row.decision_reason && <p className="text-xs text-gray-400">Last decision: {row.decision_reason}</p>}
      <div className="flex flex-wrap gap-2">
        {["prospect", "negotiation"].includes(row.stage) && <button className={btn} onClick={() => { setEdit(row); setOpen(true); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Edit scope</button>}
        {transitions[row.stage].map(stage => <button key={stage} className={btn} onClick={() => { setReason(""); setDecision({ row, stage }); window.scrollTo({ top: 0, behavior: "smooth" }); }}>{stage === "approved" ? "Approve scope" : stage === "revoked" ? "Revoke" : "Move to " + stageLabel[stage]}</button>)}
        {row.planning_ready && row.asset_kind === "station" && row.direction !== "incoming" && row.territories.map(t => <button className={btn} key={t} onClick={() => preview(row, t)}>EPG · {t}</button>)}
      </div>
    </article>)}
    {data && <div className="flex justify-between"><button className={btn} disabled={!offset} onClick={() => setOffset(o => Math.max(0, o - 50))}><ChevronLeft size={16} /> Previous</button><button className={btn} disabled={!data.has_more} onClick={() => setOffset(o => o + 50)}>Next <ChevronRight size={16} /></button></div>}
  </div>;
}
