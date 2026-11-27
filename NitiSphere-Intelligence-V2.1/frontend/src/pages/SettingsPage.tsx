import { Camera, Trash2 } from "lucide-react";
import { FormEvent, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Avatar, clearAvatarCache } from "../components/Avatar";
import { AvatarCropper } from "../components/AvatarCropper";
import { Modal } from "../components/Modal";
import { useToast } from "../components/Toast";
import { ErrorBox, PageLoading } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { useAuth } from "../services/auth";
import { fmtDateTime } from "../utils/format";

export function SettingsPage() {
  const [sp, setSp] = useSearchParams(); const tab = sp.get("tab") === "notifications" ? "notifications" : "profile";
  return (
    <div className="stack" style={{ maxWidth: 820 }}>
      <h1>Settings</h1>
      <div className="pill-tabs" role="tablist">
        <button className="pill" role="tab" aria-pressed={tab === "profile"} onClick={() => setSp({})}>Profile</button>
        <button className="pill" role="tab" aria-pressed={tab === "notifications"} onClick={() => setSp({ tab: "notifications" })}>Notification preferences</button>
      </div>
      {tab === "profile" ? <ProfileSection /> : <PreferencesSection />}
    </div>
  );
}

function ProfileSection() {
  const { user, refreshProfile } = useAuth(); const toast = useToast();
  const [f, setF] = useState({ full_name: user?.full_name ?? "", designation: user?.designation ?? "", organisation: user?.organisation ?? "", phone: user?.phone ?? "" });
  const [busy, setBusy] = useState(false); const [file, setFile] = useState<File | null>(null); const [uploading, setUploading] = useState(false); const [confirmRemove, setConfirmRemove] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const person = user ? { id: user.id, name: user.full_name || user.email, email: user.email, avatar_version: user.avatar_version ?? null, oauth_avatar_url: user.oauth_avatar_url } : null;
  const save = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true);
    try { await api.patch("/api/me", { ...f, timezone_offset_minutes: -new Date().getTimezoneOffset() }); await refreshProfile(); toast("success", "Profile saved."); } catch (x: any) { toast("error", x.message); } finally { setBusy(false); }
  };
  const choose = (fl: File | undefined) => {
    if (!fl) return;
    if (!/^image\/(png|jpeg|webp)$/.test(fl.type)) { toast("error", "Please choose a PNG, JPEG or WebP image."); return; }
    if (fl.size > 2 * 1024 * 1024) { toast("error", "That image is larger than 2 MB. Choose a smaller one."); return; }
    setFile(fl);
  };
  const upload = async (blob: Blob) => {
    setUploading(true);
    try { await api.uploadOne("/api/me/avatar", "file", blob, "avatar.png"); clearAvatarCache(); await refreshProfile(); toast("success", "Profile picture updated."); setFile(null); } catch (x: any) { toast("error", x.message); } finally { setUploading(false); }
  };
  const remove = async () => {
    try { await api.del("/api/me/avatar"); clearAvatarCache(); await refreshProfile(); toast("success", "Picture removed. Your initials are shown instead."); } catch (x: any) { toast("error", x.message); }
    setConfirmRemove(false);
  };
  return (
    <>
      <div className="card row" style={{ gap: "1.25rem" }}>
        <Avatar person={person} size={88} />
        <div className="stack" style={{ flex: 1 }}>
          <div><strong>Profile picture</strong><p className="muted small" style={{ margin: 0 }}>Shown on comments, tasks and team lists. PNG, JPEG or WebP, up to 2 MB.</p></div>
          <div className="row">
            <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => { choose(e.target.files?.[0]); e.target.value = ""; }} />
            <button className="btn" onClick={() => input.current?.click()}><Camera size={16} /> {user?.avatar_version ? "Change picture" : "Upload picture"}</button>
            {user?.avatar_version && <button className="btn danger" onClick={() => setConfirmRemove(true)}><Trash2 size={16} /> Remove</button>}
          </div>
        </div>
      </div>
      <form className="card" onSubmit={save}>
        <div className="grid grid-2">
          <label className="field">Full name<input type="text" required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} maxLength={200} /></label>
          <label className="field">Email<input type="email" value={user?.email ?? ""} disabled /></label>
          <label className="field">Designation<input type="text" value={f.designation} onChange={(e) => setF({ ...f, designation: e.target.value })} maxLength={200} /></label>
          <label className="field">Organisation<input type="text" value={f.organisation} onChange={(e) => setF({ ...f, organisation: e.target.value })} maxLength={200} /></label>
          <label className="field">Phone <span className="hint">(optional)</span><input type="text" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} maxLength={50} /></label>
        </div>
        <p className="muted small">Role: <strong>{user?.role}</strong> &middot; Member since {fmtDateTime(user?.created_at)}</p>
        <button className="btn primary" disabled={busy || !f.full_name.trim()}>{busy && <span className="spinner" />} Save profile</button>
      </form>
      <Modal open={!!file} title="Adjust your picture" onClose={() => !uploading && setFile(null)}>{file && <AvatarCropper file={file} busy={uploading} onCancel={() => setFile(null)} onCropped={upload} />}</Modal>
      <Modal open={confirmRemove} title="Remove profile picture?" onClose={() => setConfirmRemove(false)}>
        <p>Your initials will be shown instead. You can upload a new picture at any time.</p>
        <div className="row" style={{ justifyContent: "flex-end" }}><button className="btn" onClick={() => setConfirmRemove(false)}>Cancel</button><button className="btn danger" onClick={remove}>Remove picture</button></div>
      </Modal>
    </>
  );
}

interface Prefs { in_app: Record<string, boolean>; email: Record<string, boolean>; email_frequency: string; quiet_start_hour: number | null; quiet_end_hour: number | null; groups: Record<string, string>; email_configured: boolean }

function PreferencesSection() {
  const toast = useToast(); const { data, error, loading, reload, setData } = useAsync(() => api.get<Prefs>("/api/notification-preferences"));
  const [busy, setBusy] = useState(false);
  if (loading) return <PageLoading />; if (error || !data) return <ErrorBox message={error || "Failed to load"} onRetry={reload} />;
  const set = (patch: Partial<Prefs>) => setData({ ...data, ...patch });
  const save = async () => {
    setBusy(true);
    try { const r = await api.put<Prefs>("/api/notification-preferences", { in_app: data.in_app, email: data.email, email_frequency: data.email_frequency, quiet_start_hour: data.quiet_start_hour, quiet_end_hour: data.quiet_end_hour }); setData(r); toast("success", "Notification preferences saved."); } catch (e: any) { toast("error", e.message); } finally { setBusy(false); }
  };
  const reset = async () => { try { setData(await api.post<Prefs>("/api/notification-preferences/reset")); toast("success", "Preferences reset to defaults."); } catch (e: any) { toast("error", e.message); } };
  const hours = Array.from({ length: 24 }, (_, h) => h);
  const hourLabel = (h: number) => `${String(h).padStart(2, "0")}:00`;
  return (
    <div className="stack">
      {!data.email_configured && <div className="alert info">Email delivery is not configured on this server, so notifications appear in the app only. Your email choices are saved and take effect when the administrator enables SMTP.</div>}
      <div className="card">
        <div className="table-wrap" style={{ boxShadow: "none" }}><table className="table">
          <thead><tr><th>Notify me about</th><th style={{ width: 110 }}>In the app</th><th style={{ width: 110 }}>By email</th></tr></thead>
          <tbody>{Object.entries(data.groups).map(([k, label]) => (
            <tr key={k}><td>{label}</td>
              <td><input type="checkbox" checked={!!data.in_app[k]} onChange={(e) => set({ in_app: { ...data.in_app, [k]: e.target.checked } })} aria-label={`${label}, in the app`} /></td>
              <td><input type="checkbox" checked={!!data.email[k]} onChange={(e) => set({ email: { ...data.email, [k]: e.target.checked } })} aria-label={`${label}, by email`} /></td></tr>))}</tbody>
        </table></div>
      </div>
      <div className="card grid grid-2">
        <label className="field" style={{ marginBottom: 0 }}>Email frequency
          <select value={data.email_frequency} onChange={(e) => set({ email_frequency: e.target.value })}>
            <option value="immediate">Immediately</option><option value="daily">Daily digest (about 08:00 your time)</option><option value="off">Do not email me</option></select></label>
        <div className="row" style={{ alignItems: "flex-end" }}>
          <label className="field" style={{ marginBottom: 0, flex: 1 }}>Quiet hours from
            <select value={data.quiet_start_hour ?? ""} onChange={(e) => set({ quiet_start_hour: e.target.value === "" ? null : Number(e.target.value) })}><option value="">Off</option>{hours.map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}</select></label>
          <label className="field" style={{ marginBottom: 0, flex: 1 }}>until
            <select value={data.quiet_end_hour ?? ""} onChange={(e) => set({ quiet_end_hour: e.target.value === "" ? null : Number(e.target.value) })}><option value="">Off</option>{hours.map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}</select></label>
        </div>
        <p className="muted small" style={{ gridColumn: "1 / -1", margin: 0 }}>Quiet hours pause emails only. In-app notifications are always recorded.</p>
      </div>
      <div className="row"><button className="btn primary" onClick={save} disabled={busy}>{busy && <span className="spinner" />} Save preferences</button><button className="btn" onClick={reset}>Reset to defaults</button></div>
    </div>
  );
}
