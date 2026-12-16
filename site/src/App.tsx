import * as React from 'react';

import { StarsBackground } from './vendor/stars-background';
import { ShimmeringText } from '@animate-ui/react/primitives/texts/shimmering';
import { CountingNumber } from '@animate-ui/react/primitives/texts/counting-number';
import { Fade } from '@animate-ui/react/primitives/effects/fade';
import { Highlight, HighlightItem } from '@animate-ui/react/primitives/effects/highlight';
import { cn } from 'cn';

type Summary = {
  headline?: string;
  cves?: string[];
  product?: string;
  severity?: 'critical' | 'high' | 'medium' | 'low' | 'unknown';
  exploited?: 'yes' | 'no' | 'unknown';
  tldr?: string;
  what_to_do?: string;
  key_points?: string[];
};

type Post = {
  id: string;
  url: string;
  title?: string;
  vendor?: string;
  published?: string;
  added?: string;
  summary?: Summary | null;
  video?: { url: string; seconds?: number } | null;
};

export type PageData = {
  page: 'index' | 'post';
  base: string; // relative path to the site root: "./" or "../"
  newsletter?: string; // Buttondown username; empty hides the signup box
  repo?: string;
  posts: Post[];
};

const SEV: Record<string, string> = {
  critical: 'bg-red-500/15 text-red-300 ring-red-500/40',
  high: 'bg-amber-500/15 text-amber-300 ring-amber-500/40',
  medium: 'bg-blue-500/15 text-blue-300 ring-blue-500/40',
  low: 'bg-white/5 text-neutral-400 ring-white/15',
};

const FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'exploited', label: 'Exploited' },
  { value: 'critical', label: 'Critical' },
  { value: 'video', label: 'Videos' },
] as const;

const safe = (u?: string) => (u && /^https?:\/\//.test(u) ? u : '#');
const headline = (p: Post) => p.summary?.headline || p.title || p.url;
const day = (iso?: string) =>
  iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';

function Chip({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <span className={cn('inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset', className)}>
      {children}
    </span>
  );
}

function Meta({ p }: { p: Post }) {
  const s = p.summary ?? {};
  return (
    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-xs text-neutral-400">
      <span>{day(p.published)}</span>
      <span className="text-neutral-500">·</span>
      <span>{p.vendor}</span>
      {s.severity && s.severity !== 'unknown' && <Chip className={SEV[s.severity]}>{s.severity.toUpperCase()}</Chip>}
      {s.exploited === 'yes' && <Chip className="bg-red-500 text-white ring-red-400">EXPLOITED</Chip>}
      {(s.cves ?? []).slice(0, 3).map((c) => (
        <span key={c} className="font-mono text-[11px] text-neutral-300">{c}</span>
      ))}
      {p.video && <Chip className="bg-violet-500/15 text-violet-300 ring-violet-500/40">▶ VIDEO</Chip>}
    </div>
  );
}

function Header({ base }: { base: string }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-3 border-b border-white/10 pb-5">
      <a href={`${base}index.html`} className="no-underline">
        <h1 className="m-0 text-3xl font-bold tracking-tight">
          <ShimmeringText text="disklosed" color="#cbd2e6" shimmeringColor="#ff4d5e" duration={1.4} />
        </h1>
      </a>
      <p className="m-0 text-sm text-neutral-400">Vendor vulnerability write-ups, boiled down</p>
    </header>
  );
}

function Stats({ posts }: { posts: Post[] }) {
  const weekAgo = Date.now() - 7 * 864e5;
  const week = posts.filter((p) => new Date(p.added || p.published || 0).getTime() >= weekAgo);
  const items = [
    { n: week.length, label: 'this week' },
    { n: week.filter((p) => p.summary?.exploited === 'yes').length, label: 'exploited in the wild' },
    { n: posts.filter((p) => p.video).length, label: 'explainer videos' },
  ];
  return (
    <div className="mb-6 grid grid-cols-3 gap-3">
      {items.map((it) => (
        <div key={it.label} className="rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 backdrop-blur-sm">
          <CountingNumber number={it.n} inView className="block text-2xl font-bold tabular-nums text-white" />
          <span className="text-xs text-neutral-400">{it.label}</span>
        </div>
      ))}
    </div>
  );
}

function Signup({ user }: { user?: string }) {
  if (!user) return null;
  return (
    <Fade inView className="my-6 rounded-2xl border border-white/10 bg-gradient-to-br from-[#151c38]/80 to-[#2a0f1f]/70 p-5 backdrop-blur-md">
      <h3 className="m-0 mb-1 text-base font-semibold">The weekly disklosed digest</h3>
      <p className="m-0 mb-3 text-sm text-neutral-400">
        Every vulnerability write-up from the week, boiled down to a line or two. One email, every Monday morning.
      </p>
      <form
        action={`https://buttondown.com/api/emails/embed-subscribe/${encodeURIComponent(user)}`}
        method="post"
        target="_blank"
        className="flex flex-wrap gap-2"
      >
        <input
          type="email"
          name="email"
          required
          placeholder="you@example.com"
          aria-label="Email address"
          className="min-w-[200px] flex-1 rounded-lg border border-white/15 bg-black/40 px-3 py-2 text-sm text-white outline-none focus:border-[#ff4d5e]"
        />
        <input type="hidden" name="embed" value="1" />
        <button type="submit" className="cursor-pointer rounded-lg bg-[#ff4d5e] px-4 py-2 text-sm font-semibold text-white transition hover:brightness-110">
          Subscribe
        </button>
      </form>
    </Fade>
  );
}

function Filters({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Highlight
      value={value}
      onValueChange={(v) => v && onChange(v)}
      className="rounded-full bg-white/10"
      containerClassName="inline-flex gap-1 rounded-full border border-white/10 bg-black/30 p-1 backdrop-blur-sm"
      mode="parent"
      controlledItems
    >
      {FILTERS.map((f) => (
        <HighlightItem key={f.value} value={f.value}>
          <button
            onClick={() => onChange(f.value)}
            className={cn(
              'relative z-[1] cursor-pointer rounded-full border-0 bg-transparent px-3 py-1 text-xs font-medium transition-colors',
              value === f.value ? 'text-white' : 'text-neutral-400 hover:text-neutral-200',
            )}
          >
            {f.label}
          </button>
        </HighlightItem>
      ))}
    </Highlight>
  );
}

function IndexPage({ data }: { data: PageData }) {
  const [filter, setFilter] = React.useState('all');
  const shown = data.posts.filter((p) =>
    filter === 'exploited' ? p.summary?.exploited === 'yes'
      : filter === 'critical' ? p.summary?.severity === 'critical'
      : filter === 'video' ? !!p.video
      : true,
  );
  return (
    <>
      <Stats posts={data.posts} />
      <Signup user={data.newsletter} />
      <div className="mb-4 flex items-center justify-between gap-3">
        <Filters value={filter} onChange={setFilter} />
        <span className="text-xs text-neutral-500">{shown.length} posts</span>
      </div>
      {shown.length === 0 && <p className="text-neutral-400">Nothing here yet.</p>}
      <Highlight
        hover
        click={false}
        mode="parent"
        controlledItems
        className="rounded-2xl bg-white/[0.07] ring-1 ring-[#ff4d5e]/40"
        containerClassName="flex flex-col gap-3"
      >
        <>
          {shown.map((p, i) => (
            <Fade key={p.id} inView delay={Math.min(i, 8) * 40}>
              <HighlightItem value={p.id}>
              <a
                href={`${data.base}posts/${p.id}.html`}
                className="relative z-[1] block rounded-2xl border border-white/10 bg-[#0b1020]/35 p-5 text-inherit no-underline backdrop-blur-sm"
              >
                <Meta p={p} />
                <h2 className="mt-2 mb-1 text-lg leading-snug font-semibold text-white">{headline(p)}</h2>
                {p.summary?.tldr && <p className="m-0 text-sm leading-relaxed text-neutral-300">{p.summary.tldr}</p>}
              </a>
              </HighlightItem>
            </Fade>
          ))}
        </>
      </Highlight>
    </>
  );
}

function PostPage({ data }: { data: PageData }) {
  const p = data.posts[0];
  const s = p.summary ?? {};
  const secs = p.video?.seconds ?? 0;
  return (
    <>
      <a href={`${data.base}index.html`} className="mb-4 inline-block text-sm text-neutral-400 no-underline hover:text-white">← All posts</a>
      <Fade inView className="rounded-2xl border border-white/10 bg-[#0b1020]/70 p-6 backdrop-blur-md">
        <Meta p={p} />
        <h2 className="mt-3 mb-2 text-2xl leading-tight font-bold text-white">{headline(p)}</h2>
        {s.tldr && <p className="m-0 text-base leading-relaxed text-neutral-200">{s.tldr}</p>}
        {s.what_to_do && (
          <p className="mt-4 mb-0 rounded-r-lg border-l-4 border-emerald-400 bg-emerald-400/10 px-4 py-2.5 text-sm text-emerald-50">
            <strong>Do:</strong> {s.what_to_do}
          </p>
        )}
        {!!s.key_points?.length && (
          <ul className="mt-4 mb-0 space-y-1 pl-5 text-sm text-neutral-300">
            {s.key_points.map((k) => <li key={k}>{k}</li>)}
          </ul>
        )}
        {p.video?.url && (
          <div className="mt-5">
            <video controls preload="none" src={safe(p.video.url)} className="w-full rounded-xl bg-black" />
            <p className="mt-2 mb-0 text-xs text-neutral-400">
              Narrated explainer, {Math.floor(secs / 60)}:{String(secs % 60).padStart(2, '0')} ·{' '}
              <a href={safe(p.video.url)} className="text-blue-400">download MP4</a>
            </p>
          </div>
        )}
        <p className="mt-5 mb-0 text-xs text-neutral-400">
          Source: <a href={safe(p.url)} rel="noopener" className="text-blue-400">{p.title || p.url}</a>
        </p>
      </Fade>
      <Signup user={data.newsletter} />
    </>
  );
}

export function App({ data }: { data: PageData }) {
  return (
    <StarsBackground
      className="fixed inset-0 bg-[radial-gradient(ellipse_at_bottom,_#1b2350_0%,_#05070f_70%)]"
      starColor="#dfe6ff"
      speed={70}
    >
      <div className="absolute inset-0 overflow-y-auto">
        <main className="mx-auto max-w-3xl px-5 pt-10 pb-16 font-sans">
          <Header base={data.base} />
          {data.page === 'post' ? <PostPage data={data} /> : <IndexPage data={data} />}
          <footer className="mt-12 text-xs leading-relaxed text-neutral-500">
            Summaries are written automatically by Claude from each vendor's post and can be wrong. Always check the
            original before acting.
            {data.repo && <> · <a href={`https://github.com/${data.repo}`} className="text-neutral-400">Source</a></>} ·{' '}
            <a href={`${data.base}feed.xml`} className="text-neutral-400">RSS</a> · Background and motion by{' '}
            <a href="https://animate-ui.com" className="text-neutral-400">Animate UI</a>
          </footer>
        </main>
      </div>
    </StarsBackground>
  );
}
