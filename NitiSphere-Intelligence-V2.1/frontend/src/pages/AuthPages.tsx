import { FormEvent, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AuthLayout } from "../layouts/AuthLayout";
import { useAuth } from "../services/auth";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function LoginPage() {
  const { signIn, user, config, configError } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as any;
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { if (user) nav(loc.state?.from || "/", { replace: true }); }, [user]); // eslint-disable-line
  const dev = config?.auth_mode === "dev";
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (!EMAIL_RE.test(email)) return setErr("Enter a valid email address.");
    if (!dev && !password) return setErr("Enter your password.");
    setBusy(true);
    try { await signIn(email.trim(), password); } catch (x: any) { setErr(x.message || "Login failed"); } finally { setBusy(false); }
  };
  return (
    <AuthLayout title="Log in" subtitle="Welcome back. Sign in to continue your assessments.">
      {configError && <div className="alert error">{configError}</div>}
      {dev && <div className="alert warn"><strong>Development login mode.</strong> Enter any email; no password is checked. Never use in production.</div>}
      {err && <div className="alert error" role="alert">{err}</div>}
      <form onSubmit={submit} noValidate>
        <label className="field">Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" autoFocus /></label>
        {!dev && <label className="field">Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></label>}
        <button className="btn primary" disabled={busy} style={{ width: "100%", justifyContent: "center" }}>{busy && <span className="spinner" />} Log in</button>
      </form>
      <p className="muted" style={{ marginTop: "1rem" }}>
        <Link to="/forgot-password">Forgot your password?</Link> &middot; <Link to="/signup">Create an account</Link>
      </p>
    </AuthLayout>
  );
}

export function SignupPage() {
  const { signUp, config } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ full_name: "", organisation: "", email: "", password: "", confirm: "" });
  const [errs, setErrs] = useState<Record<string, string>>({}); const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  const dev = config?.auth_mode === "dev";
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {};
    if (f.full_name.trim().length < 2) er.full_name = "Enter your full name.";
    if (!EMAIL_RE.test(f.email)) er.email = "Enter a valid email address.";
    if (!dev) {
      if (f.password.length < 8) er.password = "Use at least 8 characters.";
      else if (!/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) er.password = "Include letters and numbers.";
      if (f.password !== f.confirm) er.confirm = "Passwords do not match.";
    }
    setErrs(er); if (Object.keys(er).length) return;
    setBusy(true);
    try {
      const r = await signUp(f.email.trim(), f.password, f.full_name.trim(), f.organisation.trim());
      if (r.needsConfirmation) setMsg("Account created. Check your email for a confirmation link, then log in."); else nav("/");
    } catch (x: any) { setErrs({ form: x.message }); } finally { setBusy(false); }
  };
  return (
    <AuthLayout title="Create your account" subtitle="Register to start RIA assessments.">
      {msg && <div className="alert success">{msg} <Link to="/login">Go to login</Link></div>}
      {errs.form && <div className="alert error" role="alert">{errs.form}</div>}
      <form onSubmit={submit} noValidate>
        <label className="field">Full name<input type="text" value={f.full_name} onChange={set("full_name")} />{errs.full_name && <div className="field-error">{errs.full_name}</div>}</label>
        <label className="field">Organisation <span className="hint">(optional)</span><input type="text" value={f.organisation} onChange={set("organisation")} /></label>
        <label className="field">Email<input type="email" value={f.email} onChange={set("email")} autoComplete="email" />{errs.email && <div className="field-error">{errs.email}</div>}</label>
        {!dev && <>
          <label className="field">Password<input type="password" value={f.password} onChange={set("password")} autoComplete="new-password" />{errs.password && <div className="field-error">{errs.password}</div>}</label>
          <label className="field">Confirm password<input type="password" value={f.confirm} onChange={set("confirm")} autoComplete="new-password" />{errs.confirm && <div className="field-error">{errs.confirm}</div>}</label>
        </>}
        <button className="btn primary" disabled={busy} style={{ width: "100%", justifyContent: "center" }}>{busy && <span className="spinner" />} Sign up</button>
      </form>
      <p className="muted" style={{ marginTop: "1rem" }}>Already registered? <Link to="/login">Log in</Link></p>
    </AuthLayout>
  );
}

export function ForgotPasswordPage() {
  const { resetPassword } = useAuth();
  const [email, setEmail] = useState(""); const [msg, setMsg] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setMsg("");
    if (!EMAIL_RE.test(email)) return setErr("Enter a valid email address.");
    setBusy(true);
    try { await resetPassword(email.trim()); setMsg("If an account exists for that email, a reset link has been sent."); } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <AuthLayout title="Reset your password" subtitle="We will email you a secure reset link.">
      {msg && <div className="alert success">{msg}</div>}{err && <div className="alert error" role="alert">{err}</div>}
      <form onSubmit={submit} noValidate>
        <label className="field">Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <button className="btn primary" disabled={busy}>{busy && <span className="spinner" />} Send reset link</button>
      </form>
      <p className="muted" style={{ marginTop: "1rem" }}><Link to="/login">Back to login</Link></p>
    </AuthLayout>
  );
}

export function ResetPasswordPage() {
  const { updatePassword } = useAuth();
  const nav = useNavigate();
  const [pw, setPw] = useState(""); const [pw2, setPw2] = useState(""); const [err, setErr] = useState(""); const [ok, setOk] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (pw.length < 8) return setErr("Use at least 8 characters.");
    if (pw !== pw2) return setErr("Passwords do not match.");
    try { await updatePassword(pw); setOk(true); setTimeout(() => nav("/"), 1500); } catch (x: any) { setErr(x.message); }
  };
  return (
    <AuthLayout title="Choose a new password">
      {ok && <div className="alert success">Password updated. Redirecting...</div>}{err && <div className="alert error" role="alert">{err}</div>}
      <form onSubmit={submit}>
        <label className="field">New password<input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" /></label>
        <label className="field">Confirm password<input type="password" value={pw2} onChange={(e) => setPw2(e.target.value)} autoComplete="new-password" /></label>
        <button className="btn primary">Update password</button>
      </form>
    </AuthLayout>
  );
}
