import { ReactNode, useEffect, useRef, useState } from "react";
import styles from "./ConfirmDialog.module.css";

interface Props {
  open: boolean; title: string; children?: ReactNode; confirmLabel?: string; danger?: boolean;
  requireText?: string; busy?: boolean; onConfirm: () => void; onCancel: () => void;
}
export function ConfirmDialog({ open, title, children, confirmLabel = "Confirm", danger, requireText, busy, onConfirm, onCancel }: Props) {
  const [typed, setTyped] = useState("");
  useEffect(() => { if (open) setTyped(""); }, [open]);
  const cancelRef = useRef(onCancel);
  cancelRef.current = onCancel;
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && cancelRef.current();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open]);
  if (!open) return null;
  const ok = !requireText || typed === requireText;
  return (
    <div className={styles.backdrop} onClick={onCancel}>
      <div className={styles.dialog} role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2>
        <div className={styles.body}>{children}</div>
        {requireText && (
          <label className="field">Type <strong>{requireText}</strong> to confirm
            <input type="text" value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus />
          </label>
        )}
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button className="btn" onClick={onCancel} disabled={busy}>Cancel</button>
          <button className={`btn ${danger ? "danger" : "primary"}`} onClick={onConfirm} disabled={!ok || busy}>
            {busy && <span className="spinner" />} {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
