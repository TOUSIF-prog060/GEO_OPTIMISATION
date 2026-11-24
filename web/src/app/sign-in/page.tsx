"use client";

import { Loader2, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { supabase } from "@/lib/supabase";
import { cn } from "@/lib/utils";

type Mode = "sign-in" | "create" | "link";

function nextPath(): string {
  if (typeof window === "undefined") return "/";
  const n = new URLSearchParams(window.location.search).get("next") ?? "/";
  // Only same-site paths, so the page can't be used to bounce people elsewhere.
  return n.startsWith("/") && !n.startsWith("//") ? n : "/";
}

export default function SignInPage() {
  const router = useRouter();
  const { status } = useAuth();
  const [mode, setMode] = useState<Mode>("sign-in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (status === "signed-in") router.replace(nextPath());
  }, [status, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    const auth = supabase().auth;
    const redirect = `${window.location.origin}/sign-in?next=${encodeURIComponent(nextPath())}`;
    try {
      if (mode === "sign-in") {
        const { error } = await auth.signInWithPassword({ email, password });
        if (error) throw error;
      } else if (mode === "create") {
        const { data, error } = await auth.signUp({ email, password, options: { emailRedirectTo: redirect } });
        if (error) throw error;
        if (!data.session) setNotice("Check your inbox and click the link to confirm your email. Then sign in here.");
      } else {
        const { error } = await auth.signInWithOtp({ email, options: { emailRedirectTo: redirect } });
        if (error) throw error;
        setNotice("We've emailed you a sign-in link. Open it on this device.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  if (status === "not-configured") {
    return (
      <Frame>
        <p className="text-sm text-muted-foreground">
          Sign-in is not set up on this server. Add <code>NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
          <code>NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> to the environment and restart.
        </p>
      </Frame>
    );
  }

  const tabs: { id: Mode; label: string }[] = [
    { id: "sign-in", label: "Sign in" },
    { id: "create", label: "Create account" },
  ];
  return (
    <Frame>
      {mode !== "link" && (
        <div role="tablist" className="mb-6 grid grid-cols-2 rounded-lg bg-muted p-1 text-sm">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={mode === t.id}
              onClick={() => {
                setMode(t.id);
                setError(null);
                setNotice(null);
              }}
              className={cn(
                "rounded-md py-1.5 font-medium transition-colors",
                mode === t.id ? "bg-background shadow-sm" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
      )}

      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="email">Work email</Label>
          <Input id="email" type="email" autoComplete="email" required value={email}
            onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
        </div>
        {mode !== "link" && (
          <div className="space-y-1.5">
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" required minLength={mode === "create" ? 8 : 1}
              autoComplete={mode === "create" ? "new-password" : "current-password"}
              value={password} onChange={(e) => setPassword(e.target.value)} />
            {mode === "create" && <p className="text-xs text-muted-foreground">At least 8 characters.</p>}
          </div>
        )}

        {error && <p role="alert" className="rounded-md bg-loss/10 px-3 py-2 text-sm text-loss">{error}</p>}
        {notice && <p role="status" className="rounded-md bg-accent px-3 py-2 text-sm text-accent-foreground">{notice}</p>}

        <Button type="submit" className="w-full" disabled={busy}>
          {busy && <Loader2 className="animate-spin" />}
          {mode === "sign-in" ? "Sign in" : mode === "create" ? "Create account" : "Email me a sign-in link"}
        </Button>
      </form>

      <button
        type="button"
        onClick={() => {
          setMode(mode === "link" ? "sign-in" : "link");
          setError(null);
          setNotice(null);
        }}
        className="mt-4 flex w-full items-center justify-center gap-2 text-sm text-muted-foreground hover:text-foreground"
      >
        <Mail className="size-4" />
        {mode === "link" ? "Use a password instead" : "Email me a sign-in link instead"}
      </button>

      <p className="mt-6 border-t pt-4 text-xs leading-relaxed text-muted-foreground">
        New here? Create an account with the email your team invited. You will see your workspace as soon as your
        email is confirmed.
      </p>
    </Frame>
  );
}

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh place-items-center bg-sidebar px-4 py-10">
      <div className="rise-in w-full max-w-sm">
        <p className="mb-1 font-[family-name:var(--font-bricolage)] text-2xl font-semibold leading-tight">
          Beyond the Search Bar
        </p>
        <p className="mb-6 text-sm text-muted-foreground">See how AI assistants talk about your brand, and fix it.</p>
        <div className="rounded-xl border bg-card p-6 shadow-sm">{children}</div>
      </div>
    </div>
  );
}
