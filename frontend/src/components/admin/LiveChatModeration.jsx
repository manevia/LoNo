import {useEffect,useState} from "react";
import {api,errorText} from "@/lib/api";
import {toast} from "sonner";
export default function LiveChatModeration(){
 const [rows,setRows]=useState([]),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const load=async()=>{try{setRows((await api.get("/chat/admin/reports")).data);setError("");}catch(e){setError(errorText(e));}};
 useEffect(()=>{load();},[]); // eslint-disable-line react-hooks/exhaustive-deps
 const resolve=async(r,action)=>{const reason=window.prompt("Enter your moderation reason")?.trim();if(!reason||reason.length<3)return;setBusy(true);try{await api.post(`/chat/admin/reports/${r.id}/resolve`,{action,reason});await load();toast.success("Chat report resolved");}catch(e){toast.error(errorText(e));}finally{setBusy(false);}};
 return <section className="space-y-3"><h2 className="font-display text-2xl">Live chat moderation</h2><p className="text-sm text-gray-400">Review reported messages from public broadcasts and stations. Moderator decisions are audited.</p><button className="rounded-full border border-white/15 px-3 py-2 text-sm" onClick={load}>Refresh chat reports</button>{error&&<p role="alert" className="text-red-300">{error}</p>}{!rows.length&&!error&&<p className="text-gray-400">No open live chat reports.</p>}{rows.map(r=><article key={r.id} className="rounded-xl border border-white/10 p-4 space-y-2"><p className="text-xs uppercase text-[#FFB000]">{r.reason} · {r.message?.hidden?"hidden":"reported"}</p><p className="whitespace-pre-wrap break-words">{r.message?.text||"Message no longer available"}</p><div className="flex gap-2"><button disabled={busy} className="rounded-full border border-red-400/50 px-3 py-2 text-sm" onClick={()=>resolve(r,"hide")}>Hide message</button><button disabled={busy} className="rounded-full border border-white/15 px-3 py-2 text-sm" onClick={()=>resolve(r,"dismiss")}>Dismiss report</button></div></article>)}</section>;
}
