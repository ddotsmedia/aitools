import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ToolCard } from "@hub/ui";
import { api, type ToolDoc } from "@/lib/api";

export const dynamic = "force-dynamic";

const SITE = process.env.NEXT_PUBLIC_SITE_URL ?? "https://milestonm.ae";

// slug -> (title, description, search criteria)
const BEST_PAGES: Record<string, { title: string; desc: string; filter: (t: ToolDoc) => boolean }> = {
  "free-ai-tools": {
    title: "Best Free AI Tools 2026",
    desc: "Top verified AI tools with real free tiers. No credit card required.",
    filter: (t) => t.freeTierReal,
  },
  "chatgpt-alternatives": {
    title: "ChatGPT Alternatives",
    desc: "Powerful AI chat tools comparable to ChatGPT with unique features.",
    filter: (t) => /chatgpt|gpt|openai|conversation|chat/i.test(t.name + t.tagline + t.description),
  },
  "claude-alternatives": {
    title: "Claude Alternatives",
    desc: "Advanced AI assistants and coding tools similar to Claude.",
    filter: (t) => /claude|assistant|coding|code/.test(t.name + t.tagline + t.description),
  },
  "ai-tools-for-developers": {
    title: "AI Tools for Developers",
    desc: "AI-powered tools to accelerate development, debugging, and code generation.",
    filter: (t) => /develop|code|api|programming|debug|github|git/.test(t.name + t.tagline + t.description),
  },
  "ai-tools-for-students": {
    title: "AI Tools for Students",
    desc: "Educational AI tools for research, writing, and learning.",
    filter: (t) => /student|education|learning|research|essay|study|homework/.test(t.name + t.tagline + t.description),
  },
  "open-source-ai-tools": {
    title: "Open Source AI Tools",
    desc: "Free and open source AI projects you can self-host or deploy.",
    filter: (t) => t.isOpenSource,
  },
  "ai-tools-with-api": {
    title: "AI Tools with APIs",
    desc: "AI tools offering APIs for integration into your applications.",
    filter: (t) => t.hasApi,
  },
  "arabic-ai-tools": {
    title: "Arabic AI Tools",
    desc: "AI tools with Arabic language support and Arabic-first features.",
    filter: (t) => /arabic|عربي|ar\b/.test(t.name + t.tagline + t.description + t.languages?.join(" ")),
  },
  "best-ai-coding-tools": {
    title: "Best AI Coding Tools",
    desc: "AI-powered code assistants, generators, and pair programmers.",
    filter: (t) => /code|coding|programmer|debug|refactor|completion|pair/.test(t.name + t.tagline + t.description),
  },
  "best-ai-writing-tools": {
    title: "Best AI Writing Tools",
    desc: "AI tools for content creation, copywriting, and long-form writing.",
    filter: (t) => /writing|write|content|copy|article|blog|email|marketing/.test(t.name + t.tagline + t.description),
  },
};

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const page = BEST_PAGES[slug];
  if (!page) return { title: "Not found" };
  return {
    title: page.title,
    description: page.desc,
    alternates: { canonical: `/best/${slug}` },
  };
}

export default async function BestPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const page = BEST_PAGES[slug];
  if (!page) notFound();

  let tools: ToolDoc[] = [];
  try {
    // Load tools without specific filter, then apply client-side filtering
    const res = await api.searchSafe("?take=200");
    tools = res.items.filter(page.filter).slice(0, 50);
  } catch {
    tools = [];
  }

  const ld = {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: page.title,
    description: page.desc,
    url: `${SITE}/best/${slug}`,
    numberOfItems: tools.length,
    itemListElement: tools.slice(0, 10).map((t, i) => ({
      "@type": "ListItem",
      position: i + 1,
      url: `${SITE}/tools/${t.slug}`,
      name: t.name,
    })),
  };

  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }} />
      <div className="mb-8">
        <h1 className="text-4xl font-bold">{page.title}</h1>
        <p className="mt-2 text-lg text-slate-400">{page.desc}</p>
        <p className="mt-1 text-sm text-slate-500">{tools.length} tools</p>
      </div>
      {tools.length === 0 ? (
        <p className="text-slate-400">No tools found in this category.</p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {tools.map((t) => (
            <ToolCard key={t.slug} tool={t as any} />
          ))}
        </div>
      )}
    </main>
  );
}
