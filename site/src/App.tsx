import * as React from 'react';

import { StarsBackground } from './vendor/stars-background';
import { SwappingText } from '@animate-ui/react/primitives/texts/swapping';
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
  key_points?: string[]; // older posts only
  flaw?: { name?: string; score?: string; cwe?: string; summary?: string };
  vector?: { summary?: string; conditions?: string[]; affected?: string[]; not_affected?: string[] };
  speed?: { summary?: string; facts?: string[] };
  chain?: string[];
  prevention?: { title?: string; items?: string[]; general?: boolean }[];
  hunt?: { indicators?: string[]; if_compromised?: string };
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
  members?: Ref[]; // set on the index when several posts are grouped (scripts/grouping.py)
  batch?: boolean; // the members are separate flaws in one product, not write-ups of one flaw
  kev?: { cve: string; added: string; due?: string; ransomware?: boolean }[] | null; // CISA KEV matches
  source?: string;
  references?: string[];
  categories?: string[]; // topic tags (supply-chain, os, rce, ...)
};

type Ref = { id: string; vendor?: string; label?: string; title?: string; published?: string };

export type PageData = {
  page: 'index' | 'post';
  base: string; // relative path to the site root: "./" or "../"
  newsletter?: string; // Buttondown username; empty hides the signup box
  repo?: string;
  posts: Post[];
  categories?: Record<string, string>; // topic id -> label, in display order
  related?: Ref[]; // post page: the other posts in its group
  batch?: boolean; // post page: the group is a batch of separate flaws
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
  { value: 'kev', label: 'KEV' },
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
      {!!p.kev?.length && <Chip className="bg-amber-400/15 text-amber-200 ring-amber-400/50">CISA KEV</Chip>}
      {(s.cves ?? []).slice(0, 3).map((c) => (
        <span key={c} className="font-mono text-[11px] text-neutral-300">{c}</span>
      ))}
      {p.video && <Chip className="bg-violet-500/15 text-violet-300 ring-violet-500/40">▶ VIDEO</Chip>}
    </div>
  );
}

// Long hold on the real name, then a quick run through the variants and back.
const BRAND_SCHEDULE: [string, number][] = [
  ['disklosed', 7000],
  ['diskovered', 750],
  ['disklaimed', 750],
  ['disklockd', 750],
];

function BrandTitle() {
  const [step, setStep] = React.useState(0);
  React.useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const t = setTimeout(() => setStep((i) => (i + 1) % BRAND_SCHEDULE.length), BRAND_SCHEDULE[step][1]);
    return () => clearTimeout(t);
  }, [step]);
  return <SwappingText text={BRAND_SCHEDULE[step][0]} stagger={0.03} className="brand-shimmer" />;
}

function Header({ base }: { base: string }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-3 border-b border-white/10 pb-5">
      <a href={`${base}index.html`} className="no-underline">
        <h1 className="m-0 text-3xl font-bold tracking-tight">
          <BrandTitle />
        </h1>
      </a>
      <div className="flex items-center gap-3">
        <p className="m-0 text-sm text-neutral-400">Vendor vulnerability write-ups, boiled down</p>
        <a
          href={`${base}feed.xml`}
          title="Subscribe with any RSS reader"
          className="inline-flex items-center gap-1.5 rounded-full border border-orange-400/40 bg-orange-400/10 px-3 py-1 text-xs font-medium text-orange-200 no-underline backdrop-blur-sm transition-colors hover:bg-orange-400/20 hover:text-white"
        >
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 fill-current" aria-hidden="true">
            <circle cx="5" cy="19" r="2.5" />
            <path d="M3 10.5a10.5 10.5 0 0 1 10.5 10.5h-3A7.5 7.5 0 0 0 3 13.5zM3 4a17 17 0 0 1 17 17h-3A14 14 0 0 0 3 7z" />
          </svg>
          RSS
        </a>
      </div>
    </header>
  );
}

function Stats({ posts }: { posts: Post[] }) {
  const weekAgo = Date.now() - 7 * 864e5;
  const week = posts.filter((p) => new Date(p.added || p.published || 0).getTime() >= weekAgo);
  const flaws = (ps: Post[]) => ps.reduce((n, p) => n + (p.batch ? p.members!.length : 1), 0);
  const items = [
    { n: flaws(week), label: 'vulnerabilities this week' },
    { n: flaws(week.filter((p) => p.summary?.exploited === 'yes')), label: 'exploited in the wild' },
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

function Topics({ labels, counts, value, onChange }: {
  labels: Record<string, string>; counts: Record<string, number>; value: string; onChange: (v: string) => void;
}) {
  const items = [['any', 'All topics'] as [string, string], ...Object.entries(labels).filter(([k]) => counts[k])];
  return (
    <Highlight
      value={value}
      onValueChange={(v) => v && onChange(v)}
      className="rounded-full bg-[#ff4d5e]/15 ring-1 ring-[#ff4d5e]/40"
      containerClassName="flex flex-wrap gap-1.5"
      mode="parent"
      controlledItems
    >
      {items.map(([k, label]) => (
        <HighlightItem key={k} value={k}>
          <button
            onClick={() => onChange(value === k ? 'any' : k)}
            className={cn(
              'relative z-[1] cursor-pointer rounded-full border border-white/10 bg-black/30 px-2.5 py-0.5 text-[11px] font-medium backdrop-blur-sm transition-colors',
              value === k ? 'border-transparent bg-transparent text-white' : 'text-neutral-400 hover:text-neutral-200',
            )}
          >
            {label}
            {k !== 'any' && <span className="ml-1 text-neutral-500">{counts[k]}</span>}
          </button>
        </HighlightItem>
      ))}
    </Highlight>
  );
}

const topicFromHash = () => decodeURIComponent(window.location.hash.slice(1)) || 'any';

// ---------------------------------------------------------------- weeks, search, compact rows
const DAY = 864e5;
const weekStart = (iso?: string) => {
  const d = new Date(iso || 0);
  const t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());
  return t - ((new Date(t).getUTCDay() + 6) % 7) * DAY; // Monday 00:00 UTC
};
const short = (t: number) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
function weekLabel(start: number) {
  const now = weekStart(new Date().toISOString());
  if (start === now) return 'This week';
  if (start === now - 7 * DAY) return 'Last week';
  const endT = start + 6 * DAY;
  const a = new Date(start), b = new Date(endT);
  return a.getUTCMonth() === b.getUTCMonth()
    ? `${a.getUTCDate()}–${b.getUTCDate()} ${short(endT).split(' ')[1]}`
    : `${short(start)} – ${short(endT)}`;
}
const weekChip = (start: number) => {
  const l = weekLabel(start);
  return l.includes('week') ? l : short(start);
};

// Weeks overlapping the current month, then one section per earlier month this year
// (the newest is "Last month"), then one per earlier year (the newest is "Last year").
type Bucket = { start: number; label: string; chip: string; posts: Post[] };
const MONTH = (t: number) => new Date(t).toLocaleDateString('en-GB', { month: 'long', timeZone: 'UTC' });
function bucketOf(iso?: string): Omit<Bucket, 'posts'> {
  const now = new Date();
  const y = now.getUTCFullYear(), m = now.getUTCMonth();
  const monthStart = Date.UTC(y, m, 1);
  const w = weekStart(iso);
  if (w + 6 * DAY >= monthStart) return { start: w, label: weekLabel(w), chip: weekChip(w) };
  const d = new Date(iso || 0);
  const py = d.getUTCFullYear(), pm = d.getUTCMonth();
  const lastMonth = Date.UTC(y, m - 1, 1);
  const ms = Date.UTC(py, pm, 1);
  if (py === y || ms === lastMonth) {
    const name = MONTH(ms) + (py === y ? '' : ` ${py}`);
    return ms === lastMonth
      ? { start: ms, label: `Last month · ${name}`, chip: 'Last month' }
      : { start: ms, label: name, chip: name.slice(0, 3) };
  }
  const ys = Date.UTC(py, 0, 1);
  return py === y - 1
    ? { start: ys, label: `Last year · ${py}`, chip: 'Last year' }
    : { start: ys, label: String(py), chip: String(py) };
}

const searchText = (p: Post) =>
  [p.title, p.vendor, p.summary?.headline, p.summary?.product, ...(p.summary?.cves ?? []), ...(p.members ?? []).map((m) => m.vendor)]
    .filter(Boolean).join(' ').toLowerCase();

const SEV_DOT: Record<string, string> = {
  critical: 'bg-red-500', high: 'bg-amber-400', medium: 'bg-blue-400', low: 'bg-neutral-500', unknown: 'bg-neutral-700',
};

function Row({ p, base, open, onToggle }: { p: Post; base: string; open: boolean; onToggle: () => void }) {
  const s = p.summary ?? {};
  return (
    <li className={cn('border-b border-white/5 last:border-0', open && 'bg-white/[0.04]')}>
      <button
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full cursor-pointer items-center gap-3 border-0 bg-transparent px-4 py-2.5 text-left transition-colors hover:bg-white/[0.05]"
      >
        <span title={s.severity} className={cn('h-2 w-2 shrink-0 rounded-full', SEV_DOT[s.severity ?? 'unknown'])} />
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 text-sm leading-snug font-medium text-white sm:block sm:truncate">{headline(p)}</span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-neutral-500">
            <span>{p.vendor}{p.members?.length ? ` · ${p.members.length} ${p.batch ? 'flaws' : 'write-ups'}` : ''}</span>
            {(s.cves ?? []).slice(0, 1).map((c) => <span key={c} className="font-mono text-neutral-400">{c}</span>)}
          </span>
        </span>
        <span className="hidden shrink-0 items-center gap-1.5 sm:flex">
          {s.exploited === 'yes' && <Chip className="bg-red-500 text-white ring-red-400">EXPLOITED</Chip>}
          {!!p.kev?.length && <Chip className="bg-amber-400/15 text-amber-200 ring-amber-400/50">KEV</Chip>}
          {p.video && <Chip className="bg-violet-500/15 text-violet-300 ring-violet-500/40">▶</Chip>}
        </span>
        {s.exploited === 'yes' && <span title="Exploited" className="shrink-0 text-[10px] font-bold text-red-400 sm:hidden">EXP</span>}
        <span className="w-10 shrink-0 text-right text-[11px] tabular-nums text-neutral-500 sm:w-12">
          {p.published ? short(Date.parse(p.published)) : ''}
        </span>
        <span className={cn('shrink-0 text-neutral-500 transition-transform', open && 'rotate-90')}>›</span>
      </button>
      {open && (
        <div className="px-4 pt-1 pb-4 pl-9">
          <Meta p={p} />
          {s.tldr && <p className="mt-2 mb-0 text-sm leading-relaxed text-neutral-300">{s.tldr}</p>}
          {s.what_to_do && (
            <p className="mt-3 mb-0 rounded-r-lg border-l-4 border-emerald-400 bg-emerald-400/10 px-3 py-2 text-sm text-emerald-50">
              <strong>Do:</strong> {s.what_to_do}
            </p>
          )}
          {p.batch ? (
            <ul className="mt-3 mb-0 list-none space-y-1 p-0 text-xs">
              {(p.members ?? []).map((m) => (
                <li key={m.id}>
                  <a href={`${base}posts/${m.id}.html`}
                    className="block rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-neutral-300 no-underline hover:border-[#ff4d5e]/50 hover:text-white">
                    {m.label}
                  </a>
                </li>
              ))}
            </ul>
          ) : (
          <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
            <a href={`${base}posts/${p.id}.html`}
              className="rounded-full bg-[#ff4d5e] px-3 py-1 font-semibold text-white no-underline hover:bg-[#ff6b79]">
              Full write-up →
            </a>
            {(p.members ?? []).filter((m) => m.id !== p.id).map((m) => (
              <a key={m.id} href={`${base}posts/${m.id}.html`}
                className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-neutral-300 no-underline hover:text-white">
                {m.label}
              </a>
            ))}
          </div>
          )}
        </div>
      )}
    </li>
  );
}

function IndexPage({ data }: { data: PageData }) {
  const [filter, setFilter] = React.useState('all');
  const labels = data.categories ?? {};
  const [topic, setTopicState] = React.useState(() => (labels[topicFromHash()] ? topicFromHash() : 'any'));
  const setTopic = (t: string) => {
    setTopicState(t);
    history.replaceState(null, '', t === 'any' ? window.location.pathname : `#${encodeURIComponent(t)}`);
  };
  const [q, setQ] = React.useState('');
  const [openRow, setOpenRow] = React.useState<string | null>(null);
  const [openWeeks, setOpenWeeks] = React.useState<Set<number> | null>(null); // null = default (newest two open)

  const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
  const searched = terms.length ? data.posts.filter((p) => { const t = searchText(p); return terms.every((w) => t.includes(w)); }) : data.posts;
  const byKind = searched.filter((p) =>
    filter === 'exploited' ? p.summary?.exploited === 'yes'
      : filter === 'critical' ? p.summary?.severity === 'critical'
      : filter === 'kev' ? !!p.kev?.length
      : true,
  );
  // topic counts follow the filters above, so the numbers match what a click will show
  const counts: Record<string, number> = {};
  for (const p of byKind) for (const c of p.categories ?? []) counts[c] = (counts[c] ?? 0) + 1;
  const shown = topic === 'any' ? byKind : byKind.filter((p) => p.categories?.includes(topic));

  const byStart = new Map<number, Bucket>();
  for (const p of shown) {
    const b = bucketOf(p.published);
    const cur = byStart.get(b.start);
    if (cur) cur.posts.push(p); else byStart.set(b.start, { ...b, posts: [p] });
  }
  const weeks = [...byStart.values()];
  weeks.sort((a, b) => b.start - a.start);
  const filtering = terms.length > 0 || filter !== 'all' || topic !== 'any';
  const isOpen = (w: number, i: number) => (openWeeks ? openWeeks.has(w) : filtering || i < 2);
  const setWeek = (w: number, i: number, open: boolean) => {
    const cur = new Set(openWeeks ?? weeks.filter((x, j) => isOpen(x.start, j)).map((x) => x.start));
    if (open) cur.add(w); else cur.delete(w);
    setOpenWeeks(cur);
  };
  const jump = (w: number, i: number) => {
    setWeek(w, i, true);
    requestAnimationFrame(() => document.getElementById(`w${w}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };

  return (
    <>
      <Stats posts={data.posts} />
      <Signup user={data.newsletter} />
      <div className="relative mb-3">
        <input
          type="search"
          value={q}
          onChange={(e) => { setQ(e.target.value); setOpenWeeks(null); }}
          placeholder="Search CVE, product or vendor"
          aria-label="Search posts"
          className="w-full rounded-full border border-white/10 bg-black/40 px-4 py-2 pl-9 text-sm text-white placeholder-neutral-500 outline-none backdrop-blur-sm focus:border-[#ff4d5e]/60"
        />
        <svg viewBox="0 0 24 24" className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 fill-none stroke-neutral-500" strokeWidth="2" aria-hidden="true">
          <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
        </svg>
      </div>
      <div className="mb-3 flex items-center justify-between gap-3 overflow-x-auto">
        <Filters value={filter} onChange={(v) => { setFilter(v); setOpenWeeks(null); }} />
        <span className="shrink-0 text-xs text-neutral-500">{shown.length} {shown.length === 1 ? 'entry' : 'entries'}</span>
      </div>
      {Object.keys(labels).length > 0 && (
        <div className="mb-4">
          <Topics labels={labels} counts={counts} value={topic} onChange={(t) => { setTopic(t); setOpenWeeks(null); }} />
        </div>
      )}
      {weeks.length > 1 && (
        <nav className="sticky top-0 z-20 -mx-4 mb-3 flex gap-1.5 overflow-x-auto border-b border-white/10 bg-[#05070f]/85 px-4 py-2 backdrop-blur-md [scrollbar-width:none]">
          {weeks.map((w, i) => (
            <button key={w.start} onClick={() => jump(w.start, i)}
              className="shrink-0 cursor-pointer rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 text-[11px] whitespace-nowrap text-neutral-300 hover:text-white">
              {w.chip} <span className="text-neutral-500">{w.posts.length}</span>
            </button>
          ))}
        </nav>
      )}
      {shown.length === 0 && <p className="text-neutral-400">Nothing matches.</p>}
      <div className="flex flex-col gap-3">
        {weeks.map((w, i) => {
          const open = isOpen(w.start, i);
          const exp = w.posts.filter((p) => p.summary?.exploited === 'yes').length;
          return (
            <section key={w.start} id={`w${w.start}`} className="scroll-mt-14 overflow-hidden rounded-2xl border border-white/10 bg-[#0b1020]/50 backdrop-blur-sm">
              <button onClick={() => setWeek(w.start, i, !open)} aria-expanded={open}
                className="flex w-full cursor-pointer items-center gap-3 border-0 bg-white/[0.03] px-4 py-2.5 text-left hover:bg-white/[0.06]">
                <span className={cn('text-neutral-500 transition-transform', open && 'rotate-90')}>›</span>
                <span className="flex-1 text-sm font-semibold text-white">{w.label}</span>
                <span className="text-xs text-neutral-500">
                  {w.posts.length} {w.posts.length === 1 ? 'entry' : 'entries'}{exp ? <> · <span className="text-red-400">{exp} exploited</span></> : ''}
                </span>
              </button>
              {open && (
                <ul className="m-0 list-none border-t border-white/10 p-0">
                  {w.posts.map((p) => (
                    <Row key={p.id} p={p} base={data.base} open={openRow === p.id}
                      onToggle={() => setOpenRow(openRow === p.id ? null : p.id)} />
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}

function Bullets({ items, ordered }: { items?: string[]; ordered?: boolean }) {
  const list = (items ?? []).filter(Boolean);
  if (!list.length) return null;
  const Tag = ordered ? 'ol' : 'ul';
  return (
    <Tag className={cn('mt-2 mb-0 space-y-1.5 pl-5 text-sm leading-relaxed text-neutral-300', ordered ? 'list-decimal' : 'list-disc')}>
      {list.map((x, i) => <li key={i}>{x}</li>)}
    </Tag>
  );
}

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <Fade inView className="rounded-2xl border border-white/10 bg-[#0b1020]/55 p-5 backdrop-blur-md">
      <div className="mb-2 flex items-baseline gap-3">
        <span className="font-mono text-xs font-bold text-[#ff4d5e]">{String(n).padStart(2, '0')}</span>
        <h3 className="m-0 text-sm font-semibold tracking-wider text-white uppercase">{title}</h3>
      </div>
      {children}
    </Fade>
  );
}

function SixParts({ s }: { s: Summary }) {
  const parts: { title: string; body: React.ReactNode }[] = [];
  const f = s.flaw ?? {}, v = s.vector ?? {}, sp = s.speed ?? {}, h = s.hunt ?? {};
  if (f.summary || f.name)
    parts.push({
      title: 'The flaw',
      body: (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {f.name && <span className="text-base font-semibold text-white">{f.name}</span>}
            {f.score && <Chip className={SEV[s.severity ?? ''] ?? SEV.low}>CVSS {f.score}</Chip>}
            {f.cwe && <span className="font-mono text-[11px] text-neutral-400">{f.cwe}</span>}
          </div>
          {f.summary && <p className="mt-2 mb-0 text-sm leading-relaxed text-neutral-300">{f.summary}</p>}
        </>
      ),
    });
  if (v.summary || v.affected?.length)
    parts.push({
      title: 'What it does',
      body: (
        <>
          {v.summary && <p className="m-0 text-sm leading-relaxed text-neutral-300">{v.summary}</p>}
          {!!v.conditions?.length && (
            <div className="mt-3 flex flex-wrap gap-2">
              {v.conditions.map((c) => <Chip key={c} className="bg-amber-500/10 text-amber-200 ring-amber-500/30">{c}</Chip>)}
            </div>
          )}
          {(!!v.affected?.length || !!v.not_affected?.length) && (
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {!!v.affected?.length && (
                <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-3">
                  <p className="m-0 text-[11px] font-bold tracking-wider text-red-300">AFFECTED</p>
                  <Bullets items={v.affected} />
                </div>
              )}
              {!!v.not_affected?.length && (
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3">
                  <p className="m-0 text-[11px] font-bold tracking-wider text-emerald-300">NOT AFFECTED</p>
                  <Bullets items={v.not_affected} />
                </div>
              )}
            </div>
          )}
        </>
      ),
    });
  if (sp.summary || sp.facts?.length)
    parts.push({
      title: 'How fast it was exploited',
      body: (
        <>
          {sp.summary && <p className="m-0 text-sm leading-relaxed text-neutral-300">{sp.summary}</p>}
          <Bullets items={sp.facts} />
        </>
      ),
    });
  if (s.chain?.length)
    parts.push({
      title: 'Attack chain',
      body: (
        <ol className="m-0 list-none space-y-2 p-0">
          {s.chain.map((step, i) => (
            <li key={i} className="flex gap-3 text-sm text-neutral-300">
              <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-[#ff4d5e]/20 font-mono text-[10px] font-bold text-[#ff8a95]">
                {i + 1}
              </span>
              <span className="leading-relaxed">{step}</span>
            </li>
          ))}
        </ol>
      ),
    });
  if (s.prevention?.length)
    parts.push({
      title: 'Prevention',
      body: (
        <div className="grid gap-3 sm:grid-cols-3">
          {s.prevention.map((c, i) => (
            <div key={i} className="rounded-xl border border-white/10 bg-white/[0.03] p-3">
              <p className="m-0 text-sm font-semibold text-white">{c.title}</p>
              {c.general && <p className="m-0 mt-0.5 text-[10px] tracking-wider text-neutral-500 uppercase">general hardening</p>}
              <Bullets items={c.items} />
            </div>
          ))}
        </div>
      ),
    });
  if (h.indicators?.length || h.if_compromised)
    parts.push({
      title: 'What to hunt for',
      body: (
        <>
          {!!h.indicators?.length && (
            <ul className="m-0 list-none space-y-1.5 p-0">
              {h.indicators.map((x, i) => (
                <li key={i} className="rounded-md bg-black/40 px-2.5 py-1.5 font-mono text-xs break-all text-neutral-200">{x}</li>
              ))}
            </ul>
          )}
          {h.if_compromised && (
            <p className="mt-3 mb-0 rounded-r-lg border-l-4 border-[#ff4d5e] bg-[#ff4d5e]/10 px-4 py-2.5 text-sm text-red-50">{h.if_compromised}</p>
          )}
        </>
      ),
    });
  return (
    <div className="mt-4 flex flex-col gap-3">
      {parts.map((p, i) => <Section key={p.title} n={i + 1} title={p.title}>{p.body}</Section>)}
    </div>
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
        {!!p.categories?.length && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {p.categories.map((c) => (
              <a key={c} href={`${data.base}index.html#${encodeURIComponent(c)}`}
                className="rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 text-[11px] text-neutral-300 no-underline hover:text-white">
                {data.categories?.[c] ?? c}
              </a>
            ))}
          </div>
        )}
        <h2 className="mt-3 mb-2 text-2xl leading-tight font-bold text-white">{headline(p)}</h2>
        {s.tldr && <p className="m-0 text-base leading-relaxed text-neutral-200">{s.tldr}</p>}
        {s.what_to_do && (
          <p className="mt-4 mb-0 rounded-r-lg border-l-4 border-emerald-400 bg-emerald-400/10 px-4 py-2.5 text-sm text-emerald-50">
            <strong>Do:</strong> {s.what_to_do}
          </p>
        )}
        {!s.flaw && <Bullets items={s.key_points} />}
        {!!p.kev?.length && (
          <div className="mt-4 rounded-xl border border-amber-400/30 bg-amber-400/5 px-4 py-3 text-sm text-amber-100">
            {[...new Map(p.kev.map((k) => [k.cve, k])).values()].map((k) => (
              <p key={k.cve} className="m-0">
                <strong>{k.cve}</strong> is in CISA's Known Exploited Vulnerabilities catalogue (added {day(k.added)}
                {k.due ? `, federal patch deadline ${day(k.due)}` : ''}){k.ransomware ? ', with known ransomware use' : ''}.
              </p>
            ))}
          </div>
        )}
        {!!p.references?.length && (
          <div className="mt-3 text-xs text-neutral-400">
            References:{' '}
            {p.references.map((r, i) => (
              <span key={r}>{i > 0 && ' · '}<a href={safe(r)} rel="noopener" className="break-all text-blue-400">{r.replace(/^https?:\/\//, '').slice(0, 60)}</a></span>
            ))}
          </div>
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
      </Fade>
      <SixParts s={s} />
      <p className="mt-5 mb-0 text-xs text-neutral-400">
        Source: <a href={safe(p.url)} rel="noopener" className="text-blue-400">{p.title || p.url}</a>
      </p>
      {!!data.related?.length && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-neutral-400">
          <span>{data.batch ? 'Related flaws:' : 'Also covered by:'}</span>
          {data.related.map((m) => (
            <a key={m.id} href={`${data.base}posts/${m.id}.html`} title={m.title}
               className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-neutral-200 no-underline hover:border-[#ff4d5e]/50 hover:text-white">
              {m.label}
            </a>
          ))}
        </div>
      )}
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
            {data.repo && <> · <a href={`https://github.com/${data.repo}`} className="text-neutral-400">Source</a></>} · Background and motion by{' '}
            <a href="https://animate-ui.com" className="text-neutral-400">Animate UI</a>
          </footer>
        </main>
      </div>
    </StarsBackground>
  );
}
