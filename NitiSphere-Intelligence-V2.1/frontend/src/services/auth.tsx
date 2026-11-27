import { createClient, SupabaseClient } from "@supabase/supabase-js";
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api, apiBase, setTokenGetter, setUnauthorizedHandler } from "./api";
import { clearAsyncCache } from "../hooks/useAsync";
import { Profile } from "../types";

interface AppConfig { auth_mode: "supabase" | "dev"; ai_mock_mode: boolean; ocr_available: boolean; max_upload_mb: number; allowed_extensions: string[] }
interface AuthCtx {
  user: Profile | null; loading: boolean; config: AppConfig | null; configError: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, fullName: string, organisation: string) => Promise<{ needsConfirmation: boolean }>;
  signOut: () => Promise<void>;
  resetPassword: (email: string) => Promise<void>;
  updatePassword: (password: string) => Promise<void>;
  refreshProfile: () => Promise<void>;
}
const Ctx = createContext<AuthCtx>(null as unknown as AuthCtx);
export const useAuth = () => useContext(Ctx);

const DEV_KEY = "nitisphere_dev_token";
let supabase: SupabaseClient | null = null;
function sb(): SupabaseClient {
  if (!supabase) {
    const url = import.meta.env.VITE_SUPABASE_URL as string | undefined;
    const key = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;
    if (!url || !key) throw new Error("Supabase is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY.");
    supabase = createClient(url, key);
  }
  return supabase;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const mode = useRef<"supabase" | "dev">("supabase");

  const loadProfile = useCallback(async () => {
    try { setUser(await api.get<Profile>("/api/me")); } catch { setUser(null); }
  }, []);

  useEffect(() => {
    setTokenGetter(async () => {
      if (mode.current === "dev") return localStorage.getItem(DEV_KEY);
      try { return (await sb().auth.getSession()).data.session?.access_token ?? null; } catch { return null; }
    });
    setUnauthorizedHandler(() => { clearAsyncCache(); setUser(null); });
    (async () => {
      try {
        const r = await fetch(`${apiBase}/api/config`);
        if (!r.ok) throw new Error();
        const c: AppConfig = await r.json();
        setConfig(c); mode.current = c.auth_mode;
        if (c.auth_mode === "supabase") {
          sb().auth.onAuthStateChange((_e, session) => { if (!session) setUser(null); });
        }
        await loadProfile();
      } catch {
        setConfigError("Cannot reach the backend API. If it is hosted on a free tier it may be starting up - wait a minute and reload.");
      } finally { setLoading(false); }
    })();
  }, [loadProfile]);

  const signIn = async (email: string, password: string) => {
    clearAsyncCache();   // never show another account's cached pages
    if (mode.current === "dev") {
      const r = await api.post<{ access_token: string }>("/api/auth/dev-login", { email, full_name: email.split("@")[0] });
      localStorage.setItem(DEV_KEY, r.access_token);
    } else {
      const { error } = await sb().auth.signInWithPassword({ email, password });
      if (error) throw new Error(error.message);
    }
    await loadProfile();
  };
  const signUp = async (email: string, password: string, fullName: string, organisation: string) => {
    if (mode.current === "dev") {
      const r = await api.post<{ access_token: string }>("/api/auth/dev-login", { email, full_name: fullName });
      localStorage.setItem(DEV_KEY, r.access_token);
      await loadProfile();
      if (organisation || fullName) await api.patch("/api/me", { full_name: fullName, organisation }).then(setUser);
      return { needsConfirmation: false };
    }
    const { data, error } = await sb().auth.signUp({ email, password, options: { data: { full_name: fullName, organisation }, emailRedirectTo: window.location.origin } });
    if (error) throw new Error(error.message);
    if (data.session) await loadProfile();
    return { needsConfirmation: !data.session };
  };
  const signOut = async () => {
    clearAsyncCache();
    if (mode.current === "dev") localStorage.removeItem(DEV_KEY); else await sb().auth.signOut();
    setUser(null);
  };
  const resetPassword = async (email: string) => {
    if (mode.current === "dev") throw new Error("Password reset is not available in development login mode.");
    const { error } = await sb().auth.resetPasswordForEmail(email, { redirectTo: `${window.location.origin}/reset-password` });
    if (error) throw new Error(error.message);
  };
  const updatePassword = async (password: string) => {
    const { error } = await sb().auth.updateUser({ password });
    if (error) throw new Error(error.message);
  };
  return (
    <Ctx.Provider value={{ user, loading, config, configError, signIn, signUp, signOut, resetPassword, updatePassword, refreshProfile: loadProfile }}>
      {children}
    </Ctx.Provider>
  );
}
