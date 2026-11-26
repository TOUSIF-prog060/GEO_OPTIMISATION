"use client";

import { Building2, Save, Tags, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { useAuth } from "@/components/auth";
import { BrandEditor, toBrands, toDrafts, type BrandDraft } from "@/components/brand-editor";
import { ErrorNote, Loading, Panel } from "@/components/bits";
import { Section } from "@/components/section";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { api, type Brand } from "@/lib/api";

export default function SettingsPage() {
  const { workspace } = useAuth();
  const { data, error, loading, reload } = useApi<Brand[]>("/workspace/brands");
  const owner = workspace?.role === "owner";
  // Edits belong to the brand list they started from; a reload starts afresh.
  const [edit, setEdit] = useState<{ from: Brand[]; drafts: BrandDraft[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const drafts = data ? (edit?.from === data ? edit.drafts : toDrafts(data)) : null;
  const setDrafts = (next: BrandDraft[]) => data && setEdit({ from: data, drafts: next });

  const parsed = drafts ? toBrands(drafts) : null;
  const changed = drafts && data && JSON.stringify(toDrafts(data)) !== JSON.stringify(drafts);

  async function save() {
    if (!parsed || "problem" in parsed) return;
    setBusy(true);
    try {
      await api.put<Brand[]>("/workspace/brands", { brands: parsed.brands });
      toast.success("Brands saved. New answers are measured against this list.");
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save the brands.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="Settings"
      lede={`The brands ${workspace?.name ?? "this workspace"} tracks. Every AI answer is searched for these names.`}
      help={{
        id: "settings",
        steps: [
          { icon: Tags, title: "One brand is yours", text: "Results, gaps and drafts are all about this brand." },
          { icon: Building2, title: "Competitors set the bar", text: "Share of voice and gaps compare your brand with these." },
          { icon: Users, title: "Owners edit", text: "Editors and viewers can see the list but not change it." },
        ],
      }}
    >
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <Panel title="Tracked brands" note={owner ? "Owners can change this list." : "Only owners can change this list."}>
          {error && <ErrorNote message={error} />}
          {loading && !data && <Loading rows={2} />}
          {drafts && (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                void save();
              }}
            >
              <BrandEditor value={drafts} onChange={setDrafts} disabled={!owner || busy} />
              {owner && (
                <div className="flex flex-wrap items-center gap-3 border-t pt-4">
                  <Button
                    type="submit"
                    disabled={busy || !changed || (parsed !== null && "problem" in parsed)}
                    hint="Past results keep the names they were measured with. A brand that already has results cannot be removed; mark it as a competitor instead."
                  >
                    <Save /> Save brands
                  </Button>
                  {parsed && "problem" in parsed && <span className="text-sm text-loss">{parsed.problem}</span>}
                  {changed && data && (
                    <Button type="button" variant="ghost" onClick={() => setDrafts(toDrafts(data))} disabled={busy}>
                      Undo changes
                    </Button>
                  )}
                </div>
              )}
            </form>
          )}
        </Panel>

        <div className="space-y-6">
          <Panel title="This workspace">
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Name</dt>
                <dd className="font-medium">{workspace?.name}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Address</dt>
                <dd className="font-mono text-xs">{workspace?.slug}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Organisation</dt>
                <dd>{workspace?.org_name}</dd>
              </div>
            </dl>
            <p className="mt-3 text-xs text-muted-foreground">
              Each workspace keeps its own questions, answers, results and drafts. Nothing is shared between workspaces.
            </p>
          </Panel>
          <Panel title="Track another brand">
            <p className="text-sm text-muted-foreground">Start a separate workspace for another brand or market.</p>
            <Button asChild variant="outline" className="mt-3">
              <Link href="/workspaces/new">New workspace</Link>
            </Button>
          </Panel>
        </div>
      </div>
    </Section>
  );
}
