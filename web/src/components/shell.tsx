"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Compass,
  House,
  Loader2,
  LogOut,
  Menu,
  MessagesSquare,
  Plus,
  Settings,
  ShieldCheck,
  Users,
  Wrench,
} from "lucide-react";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth";
import { ThemeToggle } from "@/components/theme-toggle";
import { startTour, Tour } from "@/components/tour";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { useApi } from "@/hooks/use-api";
import type { Status } from "@/lib/api";
import { providerLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

// Four steps, in the order a person actually uses them.
export const STEPS = [
  { href: "/ask", tour: "nav-ask", icon: MessagesSquare, label: "Ask AI", note: "Send questions to the AI engines" },
  { href: "/results", tour: "nav-results", icon: BarChart3, label: "See results", note: "How often each brand is named" },
  { href: "/fix", tour: "nav-fix", icon: Wrench, label: "Fix gaps", note: "Find problems and draft fixes" },
  { href: "/check", tour: "nav-check", icon: ShieldCheck, label: "Check it worked", note: "Re-test and check accuracy" },
] as const;

function Nav({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  const { required } = useAuth();
  const { data: status } = useApi<Status>("/status");
  const engines = status?.providers ?? [];
  const live = engines.filter((p) => p.has_key);

  const item = (active: boolean) =>
    cn(
      "group flex items-center gap-3 rounded-lg px-3 py-2.5 transition-colors",
      "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
      active ? "bg-sidebar-accent text-sidebar-accent-foreground" : "hover:bg-muted",
    );
  const icon = (active: boolean) =>
    cn(
      "grid size-8 shrink-0 place-items-center rounded-lg transition-colors",
      active ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground group-hover:text-primary",
    );

  return (
    <nav className="flex h-full flex-col gap-6" aria-label="Main">
      <Link href="/" onClick={onNavigate} className="block px-3 pt-1">
        <span className="font-[family-name:var(--font-bricolage)] text-[1.35rem] font-semibold leading-none tracking-tight">
          Beyond the
          <br />
          Search Bar
        </span>
        <span className="mt-2 block text-xs text-muted-foreground">
          {status ? `${status.project.target} in AI answers` : "AI answer visibility"}
        </span>
      </Link>

      <WorkspaceBlock onNavigate={onNavigate} />

      <Link href="/" onClick={onNavigate} className={item(path === "/")} data-tour="nav-home">
        <span className={icon(path === "/")}>
          <House className="size-4" />
        </span>
        <span className="min-w-0">
          <span className="block text-sm font-medium">Home</span>
          <span className="block text-xs text-muted-foreground">Summary and your next step</span>
        </span>
      </Link>

      <div>
        <p className="px-3 pb-2 text-xs font-medium text-muted-foreground">Four steps</p>
        <ol className="relative flex flex-col gap-1">
          <span aria-hidden className="absolute top-6 bottom-6 left-[1.75rem] w-px bg-border" />
          {STEPS.map((s, i) => {
            const active = path.startsWith(s.href);
            return (
              <li key={s.href} className="relative">
                <Link href={s.href} onClick={onNavigate} className={item(active)} data-tour={s.tour}>
                  <span className={cn(icon(active), "relative bg-sidebar", active && "bg-primary")}>
                    <s.icon className="size-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-medium">
                      <span className="num text-muted-foreground">{i + 1}.</span> {s.label}
                    </span>
                    <span className="block text-xs text-muted-foreground">{s.note}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ol>
      </div>

      <div className="space-y-1">
        <Link href="/settings" onClick={onNavigate} className={item(path.startsWith("/settings"))} data-tour="nav-settings">
          <span className={icon(path.startsWith("/settings"))}>
            <Settings className="size-4" />
          </span>
          <span className="min-w-0">
            <span className="block text-sm font-medium">Settings</span>
            <span className="block text-xs text-muted-foreground">Your brand and competitors</span>
          </span>
        </Link>
        {required && (
          <Link href="/team" onClick={onNavigate} className={item(path.startsWith("/team"))} data-tour="nav-team">
            <span className={icon(path.startsWith("/team"))}>
              <Users className="size-4" />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-medium">Team</span>
              <span className="block text-xs text-muted-foreground">Who can see and change things</span>
            </span>
          </Link>
        )}
      </div>

      <div className="mt-auto flex flex-col gap-4 px-1 pb-2">
        <Button
          variant="outline"
          className="h-9 justify-start"
          onClick={() => {
            onNavigate?.();
            startTour();
          }}
          data-tour="tour-button"
          hint="A one-minute walkthrough of the app. You can stop it at any time."
        >
          <Compass /> Show me around
        </Button>

        <div data-tour="help-legend" className="space-y-1.5 rounded-lg bg-muted/60 px-3 py-2.5 text-xs text-muted-foreground">
          <p className="flex items-center gap-2">
            <span className="grid size-4 place-items-center rounded-full border text-[0.6rem] font-semibold">?</span>
            Click for a plain explanation
          </p>
          <p>Hover any button to see what it does.</p>
        </div>

        {status && (
          <details className="group px-2 text-xs">
            <summary className="flex cursor-pointer list-none items-center gap-2 text-muted-foreground hover:text-foreground">
              <span className={cn("size-2 rounded-full", status.db.ok ? "bg-gain" : "bg-loss")} />
              {status.db.ok ? "Connected" : "Database offline"} · {live.length} of {engines.length} AI engines
              <span className="ml-auto group-open:rotate-180">⌄</span>
            </summary>
            <ul className="mt-2 space-y-1.5 pl-1">
              <li className="flex items-center gap-2">
                <Dot ok={status.db.ok} /> Database {status.db.ok ? "connected" : "offline"}
              </li>
              {engines.map((p) => (
                <li key={p.name} className="flex items-center gap-2">
                  <Dot ok={p.has_key} />
                  <span>{providerLabel(p.name)}</span>
                  <span className="text-muted-foreground">{p.has_key ? "ready" : "no key yet"}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        <ThemeToggle />
        <Account />
      </div>
    </nav>
  );
}

export const ROLE_TEXT = { owner: "Owner", editor: "Editor", viewer: "Viewer" } as const;
export const ROLE_NOTE = {
  viewer: "can look at everything, but not run, spend or approve.",
  editor: "can also ask the AI engines, draft content and approve fixes.",
  owner: "can also invite people and change their roles.",
} as const;

function WorkspaceBlock({ onNavigate }: { onNavigate?: () => void }) {
  const { me, workspace, setWorkspace, required } = useAuth();
  if (!workspace) return null;
  const many = (me?.workspaces.length ?? 0) > 1;
  return (
    <div className="mx-1 rounded-lg border bg-card px-3 py-2.5 text-xs">
      <p className="text-muted-foreground">Workspace</p>
      {many ? (
        <select
          aria-label="Switch workspace"
          className="mt-0.5 w-full bg-transparent text-sm font-medium"
          value={workspace.workspace_id}
          onChange={(e) => setWorkspace(e.target.value)}
        >
          {me!.workspaces.map((w) => (
            <option key={w.workspace_id} value={w.workspace_id}>
              {w.name}
            </option>
          ))}
        </select>
      ) : (
        <p className="mt-0.5 truncate text-sm font-medium">{workspace.name}</p>
      )}
      {required && (
        <p className="mt-1 text-muted-foreground">
          <span className="font-medium text-foreground">{ROLE_TEXT[workspace.role]}</span>: {ROLE_NOTE[workspace.role]}
        </p>
      )}
      <Link
        href="/workspaces/new"
        onClick={onNavigate}
        className="mt-1.5 inline-flex items-center gap-1 text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
      >
        <Plus className="size-3" /> New workspace
      </Link>
    </div>
  );
}

function Account() {
  const { me, signOut, required } = useAuth();
  if (!me || !required) return null;
  return (
    <div className="flex items-center gap-2 border-t px-2 pt-3 text-xs">
      <span className="min-w-0 flex-1 truncate text-muted-foreground" title={me.user.email}>
        {me.user.email}
      </span>
      <Button variant="ghost" size="sm" onClick={() => void signOut()} hint="Sign out of this browser.">
        <LogOut /> Sign out
      </Button>
    </div>
  );
}

function Dot({ ok }: { ok: boolean }) {
  return <span aria-hidden className={cn("size-1.5 rounded-full", ok ? "bg-gain" : "bg-muted-foreground/40")} />;
}

// Pages shown without the app frame or a sign-in check.
const BARE = new Set(["/sign-in"]);

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const auth = useAuth();
  const bare = BARE.has(path);
  const out = auth.status === "signed-out" || auth.status === "not-configured";

  useEffect(() => {
    if (bare && !auth.required) router.replace("/");
    else if (!bare && out) router.replace(`/sign-in?next=${encodeURIComponent(path)}`);
  }, [bare, out, path, router, auth.required]);

  if (bare && auth.required) return <>{children}</>;
  if (auth.status !== "signed-in") return <Centered><Loader2 className="size-5 animate-spin text-muted-foreground" /></Centered>;
  if (auth.meError)
    return (
      <Centered>
        <p className="font-medium">We could not load your account.</p>
        <p className="mt-1 text-sm text-muted-foreground">{auth.meError}</p>
        <div className="mt-4 flex justify-center gap-2">
          <Button onClick={auth.reloadMe}>Try again</Button>
          <Button variant="outline" onClick={() => void auth.signOut()}>Sign out</Button>
        </div>
      </Centered>
    );
  if (!auth.workspace && path === "/workspaces/new") return <Frame>{children}</Frame>;
  if (!auth.workspace)
    return (
      <Centered>
        <p className="font-[family-name:var(--font-bricolage)] text-xl font-semibold">You are signed in, but not in a workspace yet</p>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
          Ask a workspace owner to invite <span className="font-medium text-foreground">{auth.me?.user.email}</span> from
          the Team page. {auth.me?.user.email_verified ? "" : "Confirm your email first: invitations only open for confirmed addresses. "}
          Then come back and refresh.
        </p>
        <div className="mt-5 flex justify-center gap-2">
          <Button onClick={() => router.push("/workspaces/new")}>Create a workspace</Button>
          <Button variant="outline" onClick={auth.reloadMe}>Check again</Button>
          <Button variant="outline" onClick={() => void auth.signOut()}>Sign out</Button>
        </div>
      </Centered>
    );
  return <Frame key={auth.workspace!.workspace_id}>{children}</Frame>;
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh place-items-center px-4">
      <div className="max-w-md text-center">{children}</div>
    </div>
  );
}

function Frame({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-dvh">
      <aside className="sticky top-0 hidden h-dvh w-72 shrink-0 overflow-y-auto border-r bg-sidebar px-3 py-6 lg:block">
        <Nav />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b bg-background/90 px-4 py-3 backdrop-blur lg:hidden">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" aria-label="Open menu">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-80 overflow-y-auto bg-sidebar px-3 py-6">
              <SheetTitle className="sr-only">Menu</SheetTitle>
              <Nav onNavigate={() => setOpen(false)} />
            </SheetContent>
          </Sheet>
          <span className="font-[family-name:var(--font-bricolage)] font-semibold">Beyond the Search Bar</span>
          <Button variant="ghost" size="icon" className="ml-auto" aria-label="Show me around" onClick={startTour}>
            <Compass />
          </Button>
        </header>
        <main className="mx-auto w-full max-w-[1180px] flex-1 px-4 py-8 sm:px-8 lg:py-10">{children}</main>
      </div>
      <Tour />
    </div>
  );
}
