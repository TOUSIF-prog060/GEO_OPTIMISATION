"use client";

import { Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Brand } from "@/lib/api";

/** A brand row while editing: aliases as typed (comma-separated). */
export type BrandDraft = { name: string; aliases: string; is_target: boolean };

export const toDrafts = (brands: Brand[]): BrandDraft[] =>
  brands.map((b) => ({ name: b.name, is_target: b.is_target, aliases: b.aliases.join(", ") }));

export const EMPTY_SET: BrandDraft[] = [
  { name: "", aliases: "", is_target: true },
  { name: "", aliases: "", is_target: false },
];

/** Drafts to brands, or a plain-language reason they cannot be saved yet. */
export function toBrands(drafts: BrandDraft[]): { brands: Brand[] } | { problem: string } {
  const rows = drafts.filter((d) => d.name.trim());
  if (!rows.length) return { problem: "Add your brand first." };
  const targets = rows.filter((d) => d.is_target);
  if (targets.length !== 1) return { problem: "Mark exactly one brand as yours." };
  const names = rows.map((d) => d.name.trim().toLowerCase());
  if (new Set(names).size !== names.length) return { problem: "Each brand needs a different name." };
  return {
    brands: rows.map((d) => {
      const aliases = d.aliases.split(",").map((a) => a.trim()).filter(Boolean);
      return { name: d.name.trim(), is_target: d.is_target, aliases: aliases.length ? aliases : [d.name.trim()] };
    }),
  };
}

/** Edit one target brand and its competitors. The names the AI answers are searched for are
 *  the aliases; a brand without aliases is searched for by its name. */
export function BrandEditor({
  value,
  onChange,
  disabled,
}: {
  value: BrandDraft[];
  onChange: (next: BrandDraft[]) => void;
  disabled?: boolean;
}) {
  const set = (i: number, patch: Partial<BrandDraft>) =>
    onChange(value.map((d, j) => (j === i ? { ...d, ...patch } : patch.is_target ? { ...d, is_target: false } : d)));

  return (
    <div className="space-y-3">
      <div className="hidden grid-cols-[88px_1fr_1.4fr_36px] gap-3 px-1 text-xs text-muted-foreground sm:grid">
        <span>Yours</span>
        <span>Brand name</span>
        <span>Also matches (comma-separated)</span>
        <span />
      </div>
      {value.map((d, i) => (
        <div key={i} className="grid grid-cols-[auto_1fr_36px] items-center gap-3 sm:grid-cols-[88px_1fr_1.4fr_36px]">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              name="target-brand"
              checked={d.is_target}
              disabled={disabled}
              onChange={() => set(i, { is_target: true })}
              aria-label={`Track ${d.name || "this brand"} as yours`}
            />
            <span className="text-xs text-muted-foreground sm:hidden">Yours</span>
            <span className="hidden text-xs sm:inline">{d.is_target ? "Yours" : "Competitor"}</span>
          </label>
          <Input
            aria-label="Brand name"
            placeholder={d.is_target ? "Your brand, e.g. Sephora India" : "A competitor, e.g. Nykaa"}
            value={d.name}
            disabled={disabled}
            maxLength={80}
            onChange={(e) => set(i, { name: e.target.value })}
          />
          <Input
            className="order-last col-span-3 sm:order-none sm:col-span-1"
            aria-label={`Other names for ${d.name || "this brand"}`}
            placeholder="Short names, website, e.g. Sephora, sephora.in"
            value={d.aliases}
            disabled={disabled}
            onChange={(e) => set(i, { aliases: e.target.value })}
          />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Remove ${d.name || "this row"}`}
            hint="Remove this brand."
            disabled={disabled || value.length <= 1}
            onClick={() => onChange(value.filter((_, j) => j !== i))}
          >
            <Trash2 />
          </Button>
        </div>
      ))}
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={disabled || value.length >= 20}
        onClick={() => onChange([...value, { name: "", aliases: "", is_target: false }])}
      >
        <Plus /> Add a competitor
      </Button>
    </div>
  );
}
