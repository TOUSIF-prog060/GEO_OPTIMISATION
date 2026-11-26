"use client";

import { Building2, Rocket, Tags } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { useAuth } from "@/components/auth";
import { BrandEditor, EMPTY_SET, toBrands, type BrandDraft } from "@/components/brand-editor";
import { Panel } from "@/components/bits";
import { Section } from "@/components/section";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, type NewWorkspace } from "@/lib/api";

export default function NewWorkspacePage() {
  const router = useRouter();
  const { reloadMe, setWorkspace } = useAuth();
  const [name, setName] = useState("");
  const [market, setMarket] = useState("IN");
  const [language, setLanguage] = useState("en");
  const [brands, setBrands] = useState<BrandDraft[]>(EMPTY_SET);
  const [busy, setBusy] = useState(false);

  const parsed = toBrands(brands);
  const problem = !name.trim() ? "Give the workspace a name." : "problem" in parsed ? parsed.problem : null;

  async function create() {
    if ("problem" in parsed) return;
    setBusy(true);
    try {
      const body: NewWorkspace = { name: name.trim(), market, language, brands: parsed.brands };
      const out = await api.post<{ workspace_id: string }>("/workspaces", body);
      setWorkspace(out.workspace_id);
      reloadMe();
      toast.success(`${body.name} is ready. Ask your first questions to measure it.`);
      router.push("/ask");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not create the workspace.");
      setBusy(false);
    }
  }

  return (
    <Section
      title="New workspace"
      lede="A workspace tracks one brand against its competitors in one market. Its questions, answers and results stay separate from every other workspace."
      help={{
        id: "new-workspace",
        steps: [
          { icon: Tags, title: "Name your brand", text: "Add the names AI answers might use: short name, full name, website." },
          { icon: Building2, title: "Add competitors", text: "Two to five is usual. They set the bar for share of voice." },
          { icon: Rocket, title: "Ask the first questions", text: "You go straight to Ask AI to take the first measurement." },
        ],
      }}
    >
      <form
        className="grid gap-6 lg:grid-cols-[1fr_320px]"
        onSubmit={(e) => {
          e.preventDefault();
          void create();
        }}
      >
        <Panel title="Brands">
          <BrandEditor value={brands} onChange={setBrands} disabled={busy} />
        </Panel>
        <div className="space-y-6">
          <Panel title="Workspace">
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="ws-name">Name</Label>
                <Input id="ws-name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Lakmé India" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="ws-market">Market</Label>
                  <Input id="ws-market" value={market} maxLength={8} onChange={(e) => setMarket(e.target.value.toUpperCase())} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ws-language">Language</Label>
                  <Input id="ws-language" value={language} maxLength={12} onChange={(e) => setLanguage(e.target.value.toLowerCase())} />
                </div>
              </div>
              <p className="text-xs text-muted-foreground">Market is a country code such as IN or AE; language is a code such as en or hi.</p>
            </div>
          </Panel>
          <div className="space-y-2">
            <Button type="submit" className="w-full" disabled={busy || problem !== null}>
              <Rocket /> {busy ? "Creating…" : "Create workspace"}
            </Button>
            {problem && <p className="text-center text-sm text-muted-foreground">{problem}</p>}
          </div>
        </div>
      </form>
    </Section>
  );
}
