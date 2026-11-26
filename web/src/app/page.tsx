"use client";

import Link from "next/link";
import { ArrowRight, ChevronDown, Flag } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Delta, Empty, ErrorNote, Loading, StatusPill } from "@/components/bits";
import { TrendLines } from "@/components/charts";
import { Explain, Term } from "@/components/help";
import { ReportButton } from "@/components/report-button";
import { Heatmap } from "@/components/swatch";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import type { HistoryRow, Overview, Status } from "@/lib/api";
import { BRAND_ORDER, brandColor } from "@/lib/brands";
import { humanise, ms, num, pct, providerLabel, usd, when } from "@/lib/format";
import { cn } from "@/lib/utils";

// ---------- helpers ----------

/** Each engine's rows from its most recent round. */
function latestByProvider(history: HistoryRow[]) {
  const out = new Map<string, HistoryRow[]>();
  for (const p of new Set(history.map((h) => h.provider))) {
    const rows = history.filter((h) => h.provider === p);
    const last = rows.reduce((m, h) => (h.started_at > m ? h.started_at : m), "");
    out.set(p, rows.filter((h) => h.started_at === last));
  }
  return out;
}

/** Number that counts up once when it appears (skipped for people who prefer less motion). */
function CountUp({ value, format }: { value: number; format: (v: number) => string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    const start = performance.now();
    const tick = (t: number) => {
      const k = Math.min(1, (t - start) / 900);
      el.textContent = format(value * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, format]);
  return <span ref={ref}>{format(value)}</span>;
}

const asPct = (v: number) => `${Math.round(v * 100)}%`;
const asInt = (v: number) => `${Math.round(v)}`;

// ---------- next step ----------

type Next = { step: number; title: string; text: string; href: string; action: string };

function nextStep(c: Record<string, number>, target: string): Next {
  if (!c.runs)
    return { step: 1, title: "Ask AI your first questions", text: "Nothing has been measured yet. Send shopping questions to the AI engines.", href: "/ask", action: "Ask AI" };
  if (!c.opportunities)
    return { step: 2, title: `See where ${target} stands`, text: "You have answers. Look at the results, then find the gaps where competitors are ahead.", href: "/results", action: "See results" };
  if (!c.recs_approved)
    return { step: 3, title: "Review the gaps", text: `${c.opportunities} gap${c.opportunities === 1 ? "" : "s"} found. Approve the fixes worth doing.`, href: "/fix", action: "Review gaps" };
  if (!c.drafts)
    return { step: 3, title: "Draft the content", text: "Fixes are approved. Let the assistant write website content from your facts.", href: "/fix?tab=write", action: "Write content" };
  if (!c.drafts_approved)
    return { step: 3, title: "Approve the drafts", text: `${c.drafts} draft${c.drafts === 1 ? "" : "s"} waiting. Check them before anything goes live.`, href: "/fix?tab=write", action: "Review drafts" };
  if (!c.experiments_done)
    return { step: 4, title: "Check it worked", text: "Once the content is live, ask the same questions again and compare.", href: "/check", action: "Re-test" };
  return { step: 4, title: "Check the numbers can be trusted", text: "The loop is complete. Review accuracy, or start a new round of questions.", href: "/check?tab=accuracy", action: "Check accuracy" };
}

const LOOP = ["Ask AI", "See results", "Fix gaps", "Check it worked"];

function NextStep({ next }: { next: Next }) {
  return (
    <section data-tour="next-step" className="rise-in flex flex-col gap-4 rounded-lg border bg-card p-5 sm:flex-row sm:items-center" style={{ animationDelay: "60ms" }}>
      <ol className="flex shrink-0 items-center gap-1.5" aria-label={`Step ${next.step} of 4`}>
        {LOOP.map((label, i) => (
          <li
            key={label}
            title={label}
            className={cn(
              "h-1.5 w-8 rounded-full",
              i + 1 < next.step ? "bg-foreground" : i + 1 === next.step ? "bg-foreground/40" : "bg-muted",
            )}
          />
        ))}
      </ol>
      <div className="min-w-0 flex-1">
        <p className="font-medium">
          <span className="text-muted-foreground">Next: </span>
          {next.title}
        </p>
        <p className="text-sm text-muted-foreground">{next.text}</p>
      </div>
      <Button asChild hint={`Opens step ${next.step}: ${LOOP[next.step - 1]}.`}>
        <Link href={next.href}>
          {next.action} <ArrowRight />
        </Link>
      </Button>
    </section>
  );
}

// ---------- the shade card ----------

/** Share of voice as one strip: every brand mention in the round, split by brand. The
 *  signature view of the app: one glance shows who the AI talks about. */
function ShadeCard({ rows, brands, target }: { rows: HistoryRow[]; brands: string[]; target: string }) {
  const parts = brands
    .map((b, i) => ({ row: rows.find((r) => r.brand === b), brand: b, color: brandColor(b, i) }))
    .filter((p) => (p.row?.share_of_voice ?? 0) > 0);
  const total = parts.reduce((s, p) => s + (p.row?.share_of_voice ?? 0), 0) || 1;
  return (
    <figure>
      <div
        className="shade-in flex h-28 w-full gap-[3px] overflow-hidden rounded-lg sm:h-32"
        role="img"
        aria-label={`Share of brand mentions: ${parts.map((p) => `${p.brand} ${pct(p.row?.share_of_voice)}`).join(", ")}`}
      >
        {parts.map((p) => {
          const share = (p.row?.share_of_voice ?? 0) / total;
          return (
            <div
              key={p.brand}
              className="flex min-w-0 flex-col justify-between p-3 text-white sm:p-4"
              style={{ width: `${share * 100}%`, background: p.color }}
            >
              <span className={cn("truncate text-xs sm:text-sm", p.brand === target && "font-semibold")}>{p.brand}</span>
              <span className="num font-[family-name:var(--font-bricolage)] text-2xl font-semibold leading-none sm:text-4xl">
                {Math.round(share * 100)}
                <span className="text-base sm:text-xl">%</span>
              </span>
            </div>
          );
        })}
      </div>
      <figcaption className="mt-3 grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-3">
        {parts.map((p) => (
          <span key={p.brand} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: p.color }} />
            <span className={cn("truncate", p.brand === target && "font-medium")}>{p.brand}</span>
            <span className="num ml-auto text-muted-foreground">named in {pct(p.row?.mention_rate)}</span>
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

// ---------- measures ----------

function Measure({
  label,
  term,
  value,
  delta,
  note,
  lowerIsBetter,
}: {
  label: string;
  term: string;
  value: React.ReactNode;
  delta?: React.ReactNode;
  note: React.ReactNode;
  lowerIsBetter?: boolean;
}) {
  return (
    <div className="min-w-0 border-l-2 border-border py-1 pl-4">
      <p className="text-sm text-muted-foreground">
        <Term term={term}>{label}</Term>
      </p>
      <p className="num mt-1 flex items-baseline gap-2 font-[family-name:var(--font-bricolage)] text-[2rem] font-semibold leading-none">
        {value}
        {delta && <span className="font-sans">{delta}</span>}
      </p>
      <p className="mt-1.5 text-xs text-muted-foreground">
        {note}
        {lowerIsBetter && " · lower is better"}
      </p>
    </div>
  );
}

// ---------- page ----------

export default function OverviewPage() {
  const { data, error, loading } = useApi<Overview>("/overview");
  const { data: status } = useApi<Status>("/status");
  const [engine, setEngine] = useState<string>();

  const latest = useMemo(() => latestByProvider(data?.history ?? []), [data]);
  const target = status?.project.target ?? "";
  const brands = useMemo(() => {
    const seen = new Set((data?.history ?? []).map((h) => h.brand));
    const known = [target, ...BRAND_ORDER].filter((b, i, a) => b && seen.has(b) && a.indexOf(b) === i);
    return known.concat([...seen].filter((b) => !known.includes(b)).sort());
  }, [data, target]);

  if (error) return <ErrorNote message={error} />;
  if (loading || !data || !status) return <Loading rows={4} />;

  const c = data.counts;
  const next = nextStep(c, target);
  // Default to the engine with the most answers, so the headline rests on the biggest sample.
  const providers = [...latest.entries()].sort((a, b) => (b[1][0]?.n_responses ?? 0) - (a[1][0]?.n_responses ?? 0));
  const ep = engine ?? providers[0]?.[0];
  const rows = latest.get(ep ?? "") ?? [];
  const me = rows.find((r) => r.brand === target);
  const leader = [...rows].sort((a, b) => (b.mention_rate ?? 0) - (a.mention_rate ?? 0))[0];
  const kpi = data.kpis.find((k) => k.provider === ep);
  const sov = data.sov.find((k) => k.provider === ep);

  // One point per round on this engine, one line per brand.
  const rounds = [...new Set(data.history.filter((h) => h.provider === ep).map((h) => h.started_at))].sort();
  const trend = rounds.map((t) => {
    const row: Record<string, string | number | null> = { label: when(t) };
    for (const h of data.history) if (h.provider === ep && h.started_at === t) row[h.brand] = h.mention_rate;
    return row;
  });
  const heat = data.categories
    .filter((x) => x.provider === ep)
    .map((x) => ({ category: x.category, brand: x.brand, value: x.mention_rate, n: x.n_responses }));

  return (
    <div className="space-y-8">
      <header className="rise-in max-w-4xl">
        {me && leader ? (
          <h1 className="font-[family-name:var(--font-bricolage)] text-[1.9rem] font-medium leading-[1.12] tracking-tight sm:text-[2.6rem]">
            On {providerLabel(ep!)}, {target} is named in{" "}
            <span className="num" style={{ color: brandColor(target) }}>
              {Math.round((me.mention_rate ?? 0) * 100)} of every 100
            </span>{" "}
            answers.
            {leader.brand !== target && (
              <span className="text-muted-foreground">
                {" "}
                {leader.brand} leads with{" "}
                <span className="num" style={{ color: brandColor(leader.brand) }}>
                  {Math.round((leader.mention_rate ?? 0) * 100)}
                </span>
                .
              </span>
            )}
          </h1>
        ) : (
          <h1 className="font-[family-name:var(--font-bricolage)] text-3xl font-medium tracking-tight sm:text-[2.6rem]">
            How AI assistants talk about {target}
          </h1>
        )}
        <p className="mt-3 max-w-[62ch] leading-relaxed text-muted-foreground">
          We ask AI assistants the questions shoppers ask, measure how often each brand is recommended, and help you
          close the gaps.
        </p>
      </header>

      <NextStep next={next} />

      {!data.history.length ? (
        <Empty title="No results yet">
          Your numbers appear here after the first round of questions.{" "}
          <Link href="/ask" className="underline underline-offset-2">
            Ask AI
          </Link>{" "}
          to take the first measurement.
        </Empty>
      ) : (
        <>
          <section className="rise-in rounded-lg border bg-card p-5 sm:p-6" style={{ animationDelay: "120ms" }}>
            <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold">
                  <Term term="share_of_voice">Who the AI talks about</Term>
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Every brand mention in the latest round on {providerLabel(ep!)}, split by brand.{" "}
                  {rows[0] && <span className="num">{rows[0].n_responses} answers, {when(rows[0].started_at)}.</span>}
                </p>
              </div>
              {providers.length > 1 && (
                <div className="flex rounded-md border p-0.5" role="group" aria-label="Choose an AI engine">
                  {providers.map(([p]) => (
                    <button
                      key={p}
                      type="button"
                      aria-pressed={p === ep}
                      onClick={() => setEngine(p)}
                      className={cn(
                        "rounded-[5px] px-3 py-1.5 text-sm transition-colors",
                        "focus-visible:outline-2 focus-visible:outline-ring",
                        p === ep ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {providerLabel(p)}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <ShadeCard rows={rows} brands={brands} target={target} />

            <div className="mt-7 grid gap-6 border-t pt-6 sm:grid-cols-2 lg:grid-cols-4">
              <Measure
                label={`${target} named`}
                term="mention_rate"
                value={<CountUp value={me?.mention_rate ?? 0} format={asPct} />}
                delta={<Delta value={kpi?.delta} />}
                note="share of answers naming the brand"
              />
              <Measure
                label="Share of voice"
                term="share_of_voice"
                value={<CountUp value={sov?.value ?? me?.share_of_voice ?? 0} format={asPct} />}
                delta={<Delta value={sov?.delta} />}
                note="of all brand mentions"
              />
              <Measure
                label="Average list position"
                term="list_position"
                value={me?.avg_rank != null ? `#${num(me.avg_rank)}` : "–"}
                note={leader && leader.brand !== target && leader.avg_rank != null ? `${leader.brand}: #${num(leader.avg_rank)}` : "when it appears in a list"}
                lowerIsBetter
              />
              <Measure
                label="Gaps to fix"
                term="gap"
                value={<CountUp value={c.opportunities ?? 0} format={asInt} />}
                note={c.opportunities ? "where a competitor is ahead" : "none found yet"}
              />
            </div>
          </section>

          <div className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
            <section className="rise-in min-w-0 rounded-lg border bg-card p-5 sm:p-6" style={{ animationDelay: "180ms" }}>
              <h2 className="text-lg font-semibold">
                <Term term="mention_rate">Over time</Term>
              </h2>
              <p className="mt-1 mb-4 text-sm text-muted-foreground">How often each brand is named, round by round on {providerLabel(ep!)}.</p>
              {trend.length > 1 ? (
                <TrendLines data={trend} series={brands} height={240} />
              ) : (
                <div className="grid h-[240px] place-items-center rounded-md border border-dashed px-6 text-center text-sm text-muted-foreground">
                  One round so far. The trend appears after the next round on this engine.
                </div>
              )}
            </section>

            <section className="rise-in min-w-0 rounded-lg border bg-card p-5 sm:p-6" style={{ animationDelay: "220ms" }}>
              <h2 className="text-lg font-semibold">By engine</h2>
              <p className="mt-1 mb-4 text-sm text-muted-foreground">Latest round on each engine.</p>
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground">
                  <tr className="border-b">
                    <th className="pb-2 font-normal">Engine</th>
                    <th className="pb-2 text-right font-normal">{target}</th>
                    <th className="pb-2 pl-4 font-normal">Leader</th>
                  </tr>
                </thead>
                <tbody>
                  {providers.map(([p, prow]) => {
                    const mine = prow.find((r) => r.brand === target);
                    const top = [...prow].sort((a, b) => (b.mention_rate ?? 0) - (a.mention_rate ?? 0))[0];
                    return (
                      <tr key={p} className={cn("border-b last:border-0", p === ep && "bg-muted/50")}>
                        <td className="py-2.5">
                          <button type="button" className="text-left hover:underline" onClick={() => setEngine(p)}>
                            {providerLabel(p)}
                          </button>
                          <span className="num block text-xs text-muted-foreground">{prow[0]?.n_responses} answers</span>
                        </td>
                        <td className="num py-2.5 text-right font-medium">{pct(mine?.mention_rate)}</td>
                        <td className="py-2.5 pl-4">
                          {top && (
                            <span className="inline-flex items-center gap-1.5">
                              <span className="size-2 rounded-[2px]" style={{ background: brandColor(top.brand, brands.indexOf(top.brand)) }} />
                              <span className={cn(top.brand === target && "font-medium")}>{top.brand}</span>
                              <span className="num text-muted-foreground">{pct(top.mention_rate)}</span>
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </section>
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
            {heat.length > 0 && (
              <section className="rise-in min-w-0 rounded-lg border bg-card p-5 sm:p-6" style={{ animationDelay: "260ms" }}>
                <h2 className="text-lg font-semibold">By product category</h2>
                <p className="mt-1 mb-4 text-sm text-muted-foreground">
                  Darker means named more often. Hover a cell for the number of answers behind it.
                </p>
                <Heatmap rows={heat} brands={brands} />
              </section>
            )}
            <section className="rise-in min-w-0 rounded-lg border bg-card p-5 sm:p-6" style={{ animationDelay: "300ms" }}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">
                    <Term term="gap">Top gaps</Term>
                  </h2>
                  <p className="mt-1 mb-4 text-sm text-muted-foreground">Where a competitor is ahead, highest priority first.</p>
                </div>
                <Button asChild variant="ghost" size="sm">
                  <Link href="/fix">
                    All gaps <ArrowRight />
                  </Link>
                </Button>
              </div>
              {data.top_opportunities.length ? (
                <ul className="divide-y">
                  {data.top_opportunities.map((o, i) => (
                    <li key={i} className="flex items-start gap-3 py-3">
                      <Flag className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm leading-snug">{o.title}</span>
                        <span className="mt-1 block text-xs text-muted-foreground">
                          {humanise(o.gap_type)}
                          {o.effort && ` · ${o.effort} effort`}
                          {o.priority_score != null && <span className="num"> · priority {num(o.priority_score)}</span>}
                        </span>
                      </span>
                      {o.review && <StatusPill status={o.review} />}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="rounded-md border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
                  No gaps yet. Find them from the results of a round.
                </p>
              )}
            </section>
          </div>

          <details className="group rounded-lg border bg-card">
            <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-4 font-medium sm:px-6">
              Rounds, cost and speed
              <span className="text-sm font-normal text-muted-foreground">for analysts</span>
              <ChevronDown className="ml-auto size-4 text-muted-foreground transition-transform group-open:rotate-180" />
            </summary>
            <div className="space-y-5 border-t px-5 py-5 sm:px-6">
              <div className="flex flex-wrap items-center gap-3">
                <ReportButton kind="run" runId={rows[0]?.run_id} label="Download this round as PDF" />
                <span className="text-sm text-muted-foreground">
                  <Term term="round">A printable report of the latest round</Term>
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead className="text-left text-xs text-muted-foreground">
                    <tr className="border-b">
                      <th className="py-2 font-normal">Started</th>
                      <th className="font-normal">AI engine</th>
                      <th className="font-normal">Status</th>
                      <th className="text-right font-normal">Questions</th>
                      <th className="text-right font-normal">Failed</th>
                      <th className="text-right font-normal">Cost</th>
                      <th className="text-right font-normal">Avg answer time</th>
                    </tr>
                  </thead>
                  <tbody className="num">
                    {data.ops.map((o) => (
                      <tr key={o.run_id} className="border-b last:border-0">
                        <td className="py-2.5">{when(o.started_at)}</td>
                        <td>{providerLabel(o.provider)}</td>
                        <td>
                          <StatusPill status={o.status} />
                        </td>
                        <td className="text-right">{o.calls}</td>
                        <td className={cn("text-right", o.errors && "text-loss")}>{o.errors}</td>
                        <td className="text-right text-muted-foreground">{usd(o.cost_usd)}</td>
                        <td className="text-right">{ms(o.avg_latency_ms)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Figures describe the questions, engines and dates measured, nothing wider. AI answers vary between
                rounds, so repeat rounds before drawing conclusions. <Explain term="round" />
              </p>
            </div>
          </details>
        </>
      )}
    </div>
  );
}
