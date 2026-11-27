import { useEffect, useRef, useState } from "react";

const BOX = 260; // preview size in px (square, shown with a circular mask)

/** Client-side square crop with zoom and drag; outputs a 256x256 PNG blob. The server re-validates and re-encodes it. */
export function AvatarCropper({ file, onCancel, onCropped, busy }: { file: File; onCancel: () => void; onCropped: (blob: Blob) => void; busy?: boolean }) {
  const [url, setUrl] = useState<string>(""); const [img, setImg] = useState<HTMLImageElement | null>(null); const [err, setErr] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1); const [off, setOff] = useState({ x: 0, y: 0 });
  const drag = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null);
  useEffect(() => {
    let live = true; let u = "";
    setImg(null); setErr(null);
    const t = setTimeout(() => { // deferred so React StrictMode's immediate re-run never loads a revoked URL
      u = URL.createObjectURL(file); setUrl(u);
      const i = new Image(); i.onload = () => live && setImg(i); i.onerror = () => live && setErr("This file could not be read as an image."); i.src = u;
    }, 0);
    return () => { live = false; clearTimeout(t); if (u) URL.revokeObjectURL(u); };
  }, [file]);
  const base = img ? BOX / Math.min(img.width, img.height) : 1; // scale so the shorter side fills the box
  const w = img ? img.width * base * zoom : 0; const h = img ? img.height * base * zoom : 0;
  const clamp = (o: { x: number; y: number }) => ({ x: Math.min(0, Math.max(BOX - w, o.x)), y: Math.min(0, Math.max(BOX - h, o.y)) });
  useEffect(() => { if (img) setOff(clamp({ x: (BOX - w) / 2, y: (BOX - h) / 2 })); /* recentre when zoom changes */ // eslint-disable-next-line
  }, [img, zoom]);
  const move = (dx: number, dy: number) => setOff((o) => clamp({ x: o.x + dx, y: o.y + dy }));
  const crop = () => {
    if (!img) return;
    const c = document.createElement("canvas"); c.width = 256; c.height = 256;
    const k = 256 / BOX; const ctx = c.getContext("2d")!;
    ctx.drawImage(img, off.x * k, off.y * k, w * k, h * k);
    c.toBlob((b) => (b ? onCropped(b) : setErr("Could not process the image.")), "image/png");
  };
  if (err) return <div className="alert error">{err} <button className="btn sm" onClick={onCancel}>Close</button></div>;
  return (
    <div className="stack">
      <div style={{ width: BOX, height: BOX, margin: "0 auto", position: "relative", overflow: "hidden", borderRadius: "50%", background: "#eee", touchAction: "none", cursor: "grab", border: "3px solid var(--brand)" }}
        onPointerDown={(e) => { (e.target as HTMLElement).setPointerCapture?.(e.pointerId); drag.current = { sx: e.clientX, sy: e.clientY, ox: off.x, oy: off.y }; }}
        onPointerMove={(e) => { if (drag.current) setOff(clamp({ x: drag.current.ox + e.clientX - drag.current.sx, y: drag.current.oy + e.clientY - drag.current.sy })); }}
        onPointerUp={() => { drag.current = null; }} tabIndex={0} aria-label="Crop area. Drag to reposition, or use arrow keys."
        onKeyDown={(e) => { const d = 10; if (e.key === "ArrowLeft") move(d, 0); if (e.key === "ArrowRight") move(-d, 0); if (e.key === "ArrowUp") move(0, d); if (e.key === "ArrowDown") move(0, -d); }}>
        {img && <img src={url} alt="Selected picture preview" draggable={false} style={{ position: "absolute", left: off.x, top: off.y, width: w, height: h, maxWidth: "none", userSelect: "none" }} />}
      </div>
      <label className="field" style={{ marginBottom: 0 }}>Zoom<input type="range" min={1} max={3} step={0.05} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} aria-label="Zoom" /></label>
      <p className="muted small">Drag the picture to reposition it. PNG, JPEG or WebP, up to 2 MB.</p>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button className="btn" onClick={onCancel} disabled={busy}>Cancel</button>
        <button className="btn primary" onClick={crop} disabled={!img || busy}>{busy && <span className="spinner" />} Save picture</button>
      </div>
    </div>
  );
}
