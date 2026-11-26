import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BarChart3, MessagesSquare, ShieldCheck, Wrench } from "lucide-react";

export const metadata: Metadata = {
  title: "Beyond the Search Bar: see what AI tells shoppers about your brand",
  description:
    "Ask AI assistants the questions your shoppers ask, measure how often your brand is recommended against competitors, fix the gaps and prove the fix worked.",
};

const LOOP = [
  { icon: MessagesSquare, title: "Ask", text: "Send the questions shoppers really ask to ChatGPT, Gemini and Perplexity, in English and Hinglish." },
  { icon: BarChart3, title: "Measure", text: "Every answer is read for brand names, list positions and the sites it cites, then counted per brand and engine." },
  { icon: Wrench, title: "Fix", text: "Gaps where a competitor is ahead become fixes, and an assistant drafts the content from your own facts." },
  { icon: ShieldCheck, title: "Prove", text: "Ask again after the change and compare against the normal run-to-run noise, so a lucky day is not called a win." },
];

const TRUST = [
  { title: "Tested on questions it has not seen", text: "Models are scored on held-out questions and must beat a simple baseline before they are used." },
  { title: "The reader's own accuracy is measured", text: "How the app spots brand names is checked against a hand-labelled set, and the scores are published." },
  { title: "People approve, the AI drafts", text: "Nothing reaches your website without a named person approving it, and every approval is recorded." },
];

/** An answer as the app sees it. Illustration only: placeholder brands, no real figures. */
function AnswerIllustration() {
  const line = (w: string) => <span className="block h-2.5 rounded-full bg-foreground/10" style={{ width: w }} />;
  const brand = (name: string, color: string) => (
    <span className="rounded-[4px] px-1.5 py-0.5 text-xs font-medium text-white" style={{ background: color }}>
      {name}
    </span>
  );
  return (
    <figure className="relative">
      <div className="rounded-xl border bg-card p-5 shadow-[0_24px_60px_-30px_rgba(21,20,26,0.35)] sm:p-6">
        <p className="ml-auto w-fit max-w-[85%] rounded-lg rounded-br-sm bg-foreground px-3.5 py-2 text-sm text-background">
          Where should I buy foundation online in India?
        </p>
        <div className="mt-5 space-y-3">
          <div className="space-y-2">{line("92%")}{line("78%")}</div>
          <ol className="space-y-2.5 text-sm">
            {[
              ["1.", brand("Competitor A", "var(--brand-nykaa)"), "64%"],
              ["2.", brand("Your brand", "var(--brand-sephora)"), "52%"],
              ["3.", brand("Competitor B", "var(--brand-tira)"), "58%"],
            ].map(([n, b, w], i) => (
              <li key={i} className="flex items-center gap-2.5">
                <span className="num w-4 text-muted-foreground">{n}</span>
                {b}
                <span className="block h-2.5 flex-1 rounded-full bg-foreground/10" style={{ maxWidth: w as string }} />
              </li>
            ))}
          </ol>
          <div className="space-y-2 pt-1">{line("85%")}{line("40%")}</div>
        </div>
        <div className="mt-5 flex flex-wrap gap-2 border-t pt-4 text-xs text-muted-foreground">
          <span className="rounded-full border px-2 py-0.5">Named: 3 brands</span>
          <span className="rounded-full border px-2 py-0.5">Your position: #2</span>
          <span className="rounded-full border px-2 py-0.5">Sources cited: 4</span>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-xs text-muted-foreground">
        Illustration: how one AI answer is read. Your real answers appear in the dashboard.
      </figcaption>
    </figure>
  );
}

export default function WelcomePage() {
  return (
    <div className="min-h-dvh bg-background">
      <header className="mx-auto flex h-16 max-w-[1180px] items-center gap-3 px-4 sm:px-8">
        <span aria-hidden className="flex h-7 w-7 flex-col justify-center gap-[3px] rounded-[5px] bg-foreground px-[6px]">
          <span className="h-[3px] w-full rounded-full bg-background" />
          <span className="h-[3px] w-3/4 rounded-full bg-background/70" />
          <span className="h-[3px] w-1/2 rounded-full bg-background/45" />
        </span>
        <span className="font-[family-name:var(--font-bricolage)] font-semibold tracking-tight">Beyond the Search Bar</span>
        <Link
          href="/"
          className="ml-auto inline-flex h-9 items-center gap-1.5 rounded-md bg-foreground px-3.5 text-sm font-medium text-background hover:opacity-90"
        >
          Open the dashboard <ArrowRight className="size-4" />
        </Link>
      </header>

      <main>
        <section className="mx-auto grid max-w-[1180px] items-center gap-12 px-4 pt-10 pb-20 sm:px-8 lg:grid-cols-[1.1fr_1fr] lg:pt-16">
          <div>
            <h1 className="font-[family-name:var(--font-bricolage)] text-[2.4rem] font-medium leading-[1.05] tracking-tight sm:text-[3.6rem]">
              When shoppers ask AI where to buy, is your brand in the answer?
            </h1>
            <p className="mt-5 max-w-[54ch] text-lg leading-relaxed text-muted-foreground">
              More shoppers ask an AI assistant instead of a search box. Beyond the Search Bar asks the same questions,
              shows how often each brand is recommended, and helps you close the gap with proof that it worked.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                href="/"
                className="inline-flex h-11 items-center gap-2 rounded-md bg-foreground px-5 font-medium text-background hover:opacity-90"
              >
                Open the dashboard <ArrowRight className="size-4" />
              </Link>
              <a href="#how" className="inline-flex h-11 items-center rounded-md border px-5 font-medium hover:bg-muted">
                How it works
              </a>
            </div>
          </div>
          <AnswerIllustration />
        </section>

        <section id="how" className="border-y bg-card">
          <div className="mx-auto max-w-[1180px] px-4 py-16 sm:px-8">
            <h2 className="max-w-xl font-[family-name:var(--font-bricolage)] text-3xl font-medium tracking-tight">
              One loop, from question to proof
            </h2>
            <ol className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
              {LOOP.map((s, i) => (
                <li key={s.title} className="relative">
                  <div className="flex items-center gap-3">
                    <span className="num grid size-8 place-items-center rounded-full bg-foreground text-sm font-medium text-background">
                      {i + 1}
                    </span>
                    <s.icon className="size-4 text-muted-foreground" />
                  </div>
                  <h3 className="mt-4 text-lg font-semibold">{s.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{s.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto max-w-[1180px] px-4 py-16 sm:px-8">
          <div className="grid gap-10 lg:grid-cols-[1fr_1.6fr]">
            <h2 className="font-[family-name:var(--font-bricolage)] text-3xl font-medium tracking-tight">
              Numbers you can put in front of a budget meeting
            </h2>
            <div className="grid gap-8 sm:grid-cols-3">
              {TRUST.map((t) => (
                <div key={t.title} className="border-t-2 border-foreground pt-4">
                  <h3 className="font-semibold leading-snug">{t.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{t.text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-[1180px] px-4 pb-20 sm:px-8">
          <div className="flex flex-col items-start gap-6 rounded-xl bg-foreground px-6 py-10 text-background sm:flex-row sm:items-center sm:px-10">
            <div className="flex-1">
              <h2 className="font-[family-name:var(--font-bricolage)] text-2xl font-medium tracking-tight sm:text-3xl">
                See where your brand stands today
              </h2>
              <p className="mt-2 max-w-[56ch] text-background/70">
                Start with a handful of questions. The first measurement takes minutes.
              </p>
            </div>
            <Link href="/" className="inline-flex h-11 items-center gap-2 rounded-md bg-background px-5 font-medium text-foreground hover:opacity-90">
              Open the dashboard <ArrowRight className="size-4" />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="mx-auto flex max-w-[1180px] flex-wrap gap-x-6 gap-y-2 px-4 py-6 text-xs text-muted-foreground sm:px-8">
          <span>Beyond the Search Bar</span>
          <span>An AI discovery intelligence platform. XIME analytics capstone.</span>
        </div>
      </footer>
    </div>
  );
}
