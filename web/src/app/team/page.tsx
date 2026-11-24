"use client";

import { MailPlus, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useAuth } from "@/components/auth";
import { Empty, ErrorNote, Loading, Panel } from "@/components/bits";
import { Section } from "@/components/section";
import { ROLE_NOTE, ROLE_TEXT } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApi } from "@/hooks/use-api";
import { api, type Members, type Role } from "@/lib/api";

const ROLES: Role[] = ["viewer", "editor", "owner"];

function RoleSelect({ value, onChange, disabled, label }: {
  value: Role;
  onChange: (r: Role) => void;
  disabled?: boolean;
  label: string;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value as Role)}
      className="h-9 rounded-md border bg-background px-2 text-sm disabled:opacity-60"
    >
      {ROLES.map((r) => (
        <option key={r} value={r}>
          {ROLE_TEXT[r]}
        </option>
      ))}
    </select>
  );
}

export default function TeamPage() {
  const { required } = useAuth();
  if (!required)
    return (
      <Section
        title="Team"
        lede="Sign-in is turned off, so there are no team accounts. Everyone who opens the app can do everything."
        help={{
          id: "team-off",
          steps: [
            { icon: ShieldCheck, title: "Turn sign-in on", text: "Set AUTH_REQUIRED=true in .env and restart the app." },
            { icon: MailPlus, title: "Invite people", text: "Owners invite colleagues by email and pick a role." },
            { icon: UserPlus, title: "They sign in", text: "Each person gets their own account, so approvals show who made them." },
          ],
        }}
      >
        <Empty title="No team accounts while sign-in is off">To give people their own accounts and roles, set AUTH_REQUIRED=true in .env and restart the app.</Empty>
      </Section>
    );
  return <TeamManager />;
}

function TeamManager() {
  const { me, workspace } = useAuth();
  const { data, error, loading, reload } = useApi<Members>("/workspace/members");
  const owner = workspace?.role === "owner";
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const [busy, setBusy] = useState(false);

  async function act(fn: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await fn();
      toast.success(done);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "That didn't work.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="Team"
      lede={`Who can see and change ${workspace?.name ?? "this workspace"}. Everyone signs in with their own email, so every approval shows who made it.`}
      help={{
        id: "team",
        steps: [
          { icon: MailPlus, title: "Invite by email", text: "An owner adds a work email and picks a role." },
          { icon: UserPlus, title: "They sign in", text: "They create an account with that email and confirm it. The workspace appears for them." },
          { icon: ShieldCheck, title: "Roles keep it safe", text: "Viewers look, editors run and approve, owners also manage the team." },
        ],
      }}
    >
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <Panel title="People" note={data ? `${data.members.length} with access` : undefined}>
          {error && <ErrorNote message={error} />}
          {loading && !data && <Loading rows={2} />}
          {data && (
            <ul className="divide-y">
              {data.members.map((m) => {
                const you = m.user_id === me?.user.user_id;
                return (
                  <li key={m.user_id} className="flex flex-wrap items-center gap-3 py-3">
                    <span className="grid size-8 shrink-0 place-items-center rounded-full bg-muted text-xs font-semibold uppercase">
                      {m.email.slice(0, 2)}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">
                        {m.email} {you && <span className="text-muted-foreground">(you)</span>}
                      </span>
                      <span className="block text-xs text-muted-foreground">
                        {ROLE_TEXT[m.role]}: {ROLE_NOTE[m.role]}
                      </span>
                    </span>
                    {owner && (
                      <span className="flex items-center gap-2">
                        <RoleSelect
                          label={`Role for ${m.email}`}
                          value={m.role}
                          disabled={busy}
                          onChange={(r) =>
                            act(() => api.patch(`/workspace/members/${m.user_id}`, { role: r }), `${m.email} is now ${ROLE_TEXT[r].toLowerCase()}`)
                          }
                        />
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Remove ${m.email}`}
                          disabled={busy}
                          hint={you ? "Leave this workspace. Another owner must remain." : "Remove their access. They keep their account."}
                          onClick={() => {
                            if (window.confirm(`Remove ${m.email} from ${workspace?.name}?`))
                              act(() => api.del(`/workspace/members/${m.user_id}`), `${m.email} removed`);
                          }}
                        >
                          <Trash2 />
                        </Button>
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>

        <div className="space-y-6">
          {owner ? (
            <Panel title="Invite someone">
              <form
                className="space-y-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  act(() => api.post("/workspace/invitations", { email, role }), `Invitation saved for ${email}`).then(() =>
                    setEmail(""),
                  );
                }}
              >
                <div className="space-y-1.5">
                  <Label htmlFor="invite-email">Work email</Label>
                  <Input id="invite-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.com" />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="invite-role">Role</Label>
                  <div>
                    <RoleSelect label="Role for the invitation" value={role} onChange={setRole} />
                  </div>
                  <p className="text-xs text-muted-foreground">{ROLE_TEXT[role]}: {ROLE_NOTE[role]}</p>
                </div>
                <Button type="submit" disabled={busy || !email} hint="Saves the invitation. Tell them to sign up with this email; no email is sent from here yet.">
                  <MailPlus /> Invite
                </Button>
              </form>
            </Panel>
          ) : (
            <Panel title="Need more access?">
              <p className="text-sm text-muted-foreground">Only owners can invite people or change roles. Ask an owner listed here.</p>
            </Panel>
          )}

          {owner && data && (
            <Panel title="Waiting to join" note="They appear under People after their first sign-in.">
              {data.invitations.length ? (
                <ul className="divide-y text-sm">
                  {data.invitations.map((i) => (
                    <li key={i.email} className="flex items-center gap-2 py-2">
                      <span className="min-w-0 flex-1 truncate">{i.email}</span>
                      <span className="text-xs text-muted-foreground">{ROLE_TEXT[i.role]}</span>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Cancel invitation for ${i.email}`}
                        hint="Cancel this invitation."
                        disabled={busy}
                        onClick={() => act(() => api.del(`/workspace/invitations/${encodeURIComponent(i.email)}`), "Invitation cancelled")}
                      >
                        <Trash2 />
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title="No pending invitations" />
              )}
            </Panel>
          )}
        </div>
      </div>
    </Section>
  );
}
