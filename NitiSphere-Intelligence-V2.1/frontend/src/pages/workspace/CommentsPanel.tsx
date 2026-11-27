import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Avatar } from "../../components/Avatar";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { MentionRef, MentionTextarea } from "../../components/MentionTextarea";
import { useToast } from "../../components/Toast";
import { EmptyState, ErrorBox, PageLoading } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { api } from "../../services/api";
import { useAuth } from "../../services/auth";
import { Comment, Role, can } from "../../types";
import { fmtDateTime, splitMentions } from "../../utils/format";
import styles from "./Workspace.module.css";

function Body({ c }: { c: Comment }) {
  return <p style={{ margin: "0.3rem 0", whiteSpace: "pre-wrap" }}>{splitMentions(c.body, c.mentions).map((s, i) => (s.mention ? <span key={i} className="mention">{s.text}</span> : <span key={i}>{s.text}</span>))}</p>;
}

export function CommentsPanel({ projectId, role, targetType, targetId }: { projectId: string; role: Role | null; targetType: string; targetId: string }) {
  const { user } = useAuth(); const toast = useToast(); const [sp] = useSearchParams(); const focusId = sp.get("comment");
  const { data, error, loading, reload } = useAsync(() => api.get<Comment[]>(`/api/projects/${projectId}/comments?target_type=${targetType}&target_id=${encodeURIComponent(targetId)}`), [projectId, targetType, targetId]);
  const [body, setBody] = useState(""); const [mentions, setMentions] = useState<MentionRef[]>([]);
  const [reply, setReply] = useState<string | null>(null); const [rbody, setRbody] = useState(""); const [rm, setRm] = useState<MentionRef[]>([]);
  const [editing, setEditing] = useState<string | null>(null); const [ebody, setEbody] = useState(""); const [em, setEm] = useState<MentionRef[]>([]);
  const [del, setDel] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  const canComment = can(role, "reviewer");
  useEffect(() => { if (focusId && data) document.getElementById(`c-${focusId}`)?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [focusId, data]);

  const post = async (text: string, parent: string | null, m: MentionRef[], done: () => void) => {
    if (!text.trim()) return; setBusy(true);
    try { await api.post(`/api/projects/${projectId}/comments`, { body: text, target_type: targetType, target_id: targetId, parent_id: parent, mentions: m }); done(); reload(true); } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const saveEdit = async (id: string) => {
    setBusy(true);
    try { await api.patch(`/api/projects/${projectId}/comments/${id}`, { body: ebody, mentions: em }); setEditing(null); reload(true); } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const resolve = async (c: Comment) => { try { await api.patch(`/api/projects/${projectId}/comments/${c.id}/resolve?resolved=${!c.resolved}`); reload(true); } catch (e: any) { toast("error", e.message); } };
  const remove = async () => { try { await api.del(`/api/projects/${projectId}/comments/${del}`); setDel(null); reload(true); } catch (e: any) { toast("error", e.message); setDel(null); } };
  if (loading) return <PageLoading />; if (error) return <ErrorBox message={error} onRetry={reload} />;
  const top = (data || []).filter((c) => !c.parent_id);
  const item = (c: Comment, isReply?: boolean) => (
    <div id={`c-${c.id}`} key={c.id} className={`${styles.comment} ${isReply ? styles.reply : ""} ${focusId === c.id ? styles.focus : ""}`} style={c.resolved ? { opacity: 0.65 } : undefined}>
      <div className="row small" style={{ gap: 8 }}><Avatar person={c.author} size={26} /><strong>{c.author_name}</strong><span className="muted">{fmtDateTime(c.created_at)}{c.edited_at ? " (edited)" : ""}</span>{c.resolved && <span className="badge green">Resolved</span>}</div>
      {editing === c.id ? (
        <div className="stack" style={{ marginTop: 6 }}>
          <MentionTextarea projectId={projectId} value={ebody} onChange={setEbody} mentions={em} onMentions={setEm} label="Edit comment" />
          <div className="row"><button className="btn sm primary" disabled={busy || !ebody.trim()} onClick={() => saveEdit(c.id)}>Save</button><button className="btn sm" onClick={() => setEditing(null)}>Cancel</button></div>
        </div>) : <Body c={c} />}
      {canComment && editing !== c.id && <div className="row" style={{ gap: 4 }}>
        {!isReply && <button className="btn link small" onClick={() => setReply(reply === c.id ? null : c.id)}>Reply</button>}
        {!isReply && <button className="btn link small" onClick={() => resolve(c)}>{c.resolved ? "Reopen" : "Resolve"}</button>}
        {c.author_id === user?.id && <button className="btn link small" onClick={() => { setEditing(c.id); setEbody(c.body); setEm(c.mentions.map((m) => ({ user_id: m.user_id, display: m.display }))); }}>Edit</button>}
        {(c.author_id === user?.id || can(role, "owner")) && <button className="btn link small" onClick={() => setDel(c.id)}>Delete</button>}
      </div>}
      {reply === c.id && <div className="stack" style={{ marginTop: 6 }}>
        <MentionTextarea projectId={projectId} value={rbody} onChange={setRbody} mentions={rm} onMentions={setRm} label="Reply" placeholder="Write a reply. Type @ to mention." rows={2} />
        <button className="btn sm primary" disabled={busy || !rbody.trim()} onClick={() => post(rbody, c.id, rm, () => { setRbody(""); setRm([]); setReply(null); })}>Reply</button></div>}
    </div>
  );
  return (
    <div>
      {top.length === 0 ? <EmptyState title="No comments yet" text={canComment ? "Start the review discussion below. Use @ to notify a teammate." : "Comments from reviewers will appear here."} /> :
        top.map((c) => <div key={c.id}>{item(c)}{(data || []).filter((r) => r.parent_id === c.id).map((r) => item(r, true))}</div>)}
      {canComment ? (
        <div className="stack" style={{ marginTop: 12 }}>
          <MentionTextarea projectId={projectId} value={body} onChange={setBody} mentions={mentions} onMentions={setMentions} label="New comment" />
          <button className="btn primary" onClick={() => post(body, null, mentions, () => { setBody(""); setMentions([]); })} disabled={busy || !body.trim()}>Post comment</button>
        </div>
      ) : <p className="muted small">Your role ({role}) can read but not post comments.</p>}
      <ConfirmDialog open={!!del} title="Delete comment?" danger confirmLabel="Delete" onConfirm={remove} onCancel={() => setDel(null)}>This also deletes its replies.</ConfirmDialog>
    </div>
  );
}
