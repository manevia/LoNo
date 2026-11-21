import {useEffect,useState} from "react";
import {api,errorText} from "@/lib/api";
import {toast} from "sonner";

export default function CommunityModeration(){
 const [rows,setRows]=useState([]),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const load=async()=>{try{setRows((await api.get("/community/admin/reports")).data);setError("");}catch(e){setError(errorText(e));}};
 useEffect(()=>{load();},[]); // eslint-disable-line react-hooks/exhaustive-deps
 const resolve=async(r,action)=>{const reason=window.prompt("Enter the moderation reason (at least 3 characters)");if(!reason||reason.trim().length<3)return;setBusy(true);try{await api.post(`/community/admin/reports/${r.id}/resolve`,{action,reason});await load();toast.success("Report resolved");}catch(e){toast.error(errorText(e));}finally{setBusy(false);}};
 return <section className="space-y-4"><h2 className="font-display text-2xl">Community moderation</h2><p className="text-sm text-gray-400">Review reported comments. Hide harmful comments or dismiss unfounded reports. Decisions are recorded in the audit log.</p>{error&&<p role="alert" className="text-red-300">{error}</p>}<button className="rounded-full border border-white/15 px-3 py-2 text-sm" onClick={load}>Refresh reports</button>{!rows.length&&!error&&<p className="text-gray-400">No open community reports.</p>}{rows.map(r=><article key={r.id} className="rounded-xl border border-white/10 p-4 space-y-2"><p className="text-xs uppercase text-[#FFB000]">{r.reason} · {r.comment?.status||"unavailable"}</p><p className="whitespace-pre-wrap break-words">{r.comment?.text||"Comment no longer available"}</p><p className="text-xs text-gray-400">{new Date(r.created_at).toLocaleString()}</p><div className="flex gap-2"><button disabled={busy} className="rounded-full border border-red-400/50 px-3 py-2 text-sm" onClick={()=>resolve(r,"hide")}>Hide comment</button><button disabled={busy} className="rounded-full border border-white/15 px-3 py-2 text-sm" onClick={()=>resolve(r,"dismiss")}>Dismiss report</button></div></article>)}</section>;
}
