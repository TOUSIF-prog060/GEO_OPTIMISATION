"use client";

import type { Session } from "@supabase/supabase-js";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, ApiError, sessionExpired, WORKSPACE_KEY, type Me, type WorkspaceSummary } from "@/lib/api";
import { useLocal, writeLocal } from "@/lib/local-store";
import { authConfigured, authRequired, supabase } from "@/lib/supabase";

type Status = "loading" | "signed-out" | "signed-in" | "not-configured";

type AuthState = {
  status: Status;
  /** False when sign-in is turned off: everyone is the local owner. */
  required: boolean;
  session: Session | null;
  me: Me | null;
  meError: string | null;
  workspace: WorkspaceSummary | null;
  setWorkspace: (id: string) => void;
  signOut: () => Promise<void>;
  reloadMe: () => void;
};

const Ctx = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const required = authRequired();
  const configured = required && authConfigured();
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [me, setMe] = useState<{ uid: string; data: Me | null; error: string | null } | null>(null);
  const [tick, setTick] = useState(0);
  const stored = useLocal(WORKSPACE_KEY);

  // Session changes arrive as events. Supabase warns against awaiting its own calls inside
  // this callback, so it only records the session; /api/me is loaded by the effect below.
  useEffect(() => {
    if (!configured) return;
    const { data } = supabase().auth.onAuthStateChange((_event, s) => setSession(s));
    const onExpired = () => void supabase().auth.signOut();
    sessionExpired.add(onExpired);
    return () => {
      data.subscription.unsubscribe();
      sessionExpired.delete(onExpired);
    };
  }, [configured]);

  const uid = required ? (session?.user.id ?? null) : "local";
  useEffect(() => {
    if (!uid) return;
    let alive = true;
    api
      .get<Me>("/me")
      .then((data) => alive && setMe({ uid, data, error: null }))
      .catch((e: ApiError) => alive && setMe({ uid, data: null, error: e.message }));
    return () => {
      alive = false;
    };
  }, [uid, tick]);

  const current = me && me.uid === uid ? me : null;
  const workspaces = current?.data?.workspaces ?? [];
  const workspace = workspaces.find((w) => w.workspace_id === stored) ?? workspaces[0] ?? null;

  // Remember the workspace actually in use, so API calls send it.
  useEffect(() => {
    if (workspace && workspace.workspace_id !== stored) writeLocal(WORKSPACE_KEY, workspace.workspace_id);
  }, [workspace, stored]);

  const signOut = useCallback(async () => {
    writeLocal(WORKSPACE_KEY, null);
    if (required) await supabase().auth.signOut();
  }, [required]);
  const reloadMe = useCallback(() => setTick((t) => t + 1), []);
  const setWorkspace = useCallback((id: string) => writeLocal(WORKSPACE_KEY, id), []);

  const status: Status = !required
    ? current
      ? "signed-in"
      : "loading"
    : !configured
      ? "not-configured"
      : session === undefined
      ? "loading"
        : session === null
          ? "signed-out"
          : current
            ? "signed-in"
            : "loading";

  const value = useMemo<AuthState>(
    () => ({
      status,
      required,
      session: session ?? null,
      me: current?.data ?? null,
      meError: current?.error ?? null,
      workspace,
      setWorkspace,
      signOut,
      reloadMe,
    }),
    [status, required, session, current, workspace, setWorkspace, signOut, reloadMe],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
