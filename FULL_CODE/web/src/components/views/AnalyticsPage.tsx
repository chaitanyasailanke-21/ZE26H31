import React, { useCallback, useEffect, useState } from 'react';
import { BarChart3, RefreshCw } from 'lucide-react';
import { localApi } from '../../lib/localApi';
import { arrivalsByHour, medianStayMinutes, openByLevel, type ExitRow } from '../../services/flowAnalytics';
import type { VisitRow } from '../../services/visitMapping';

interface BedRow { care_level: string; enabled: boolean | number; status: string }
interface Snapshot { visits: VisitRow[]; exits: ExitRow[]; beds: BedRow[]; at: number }

const careName = (value: string) => value.length <= 3 ? value.toUpperCase() : value.charAt(0).toUpperCase() + value.slice(1);

/** Counts from the local database. The page shows no sample values and no forecast. */
export const AnalyticsPage: React.FC = () => {
  const [data, setData] = useState<Snapshot | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const [visits, exits, beds] = await Promise.all([
      localApi.from('visits').select('id,created_at,level,stage'),
      localApi.from('visit_exit_logs').select('arrival_at,exit_at'),
      localApi.from('beds').select('care_level,enabled,status'),
    ]);
    if (visits.error || exits.error || beds.error) {
      setError('Analytics could not be loaded. Check that the local service is running.');
      return;
    }
    setData({ visits: visits.data, exits: exits.data, beds: beds.data, at: Date.now() });
    setError('');
  }, []);
  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 30_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const hours = data ? arrivalsByHour(data.visits, data.at) : [];
  const levels = data ? openByLevel(data.visits) : [];
  const enabledBeds = data ? data.beds.filter(bed => Boolean(bed.enabled)) : [];
  const occupied = enabledBeds.filter(bed => bed.status === 'occupied').length;
  const median = data ? medianStayMinutes(data.exits) : null;
  const wards = [...new Set(enabledBeds.map(bed => bed.care_level))].sort().map(care => {
    const group = enabledBeds.filter(bed => bed.care_level === care);
    return { label: careName(care), count: group.filter(bed => bed.status === 'occupied').length, total: group.length };
  });

  return <main className="space-y-4">
    <header className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-border bg-surface p-4">
      <div>
        <h1 className="flex items-center gap-2 text-lg font-semibold text-text"><BarChart3 className="h-5 w-5 text-primary" aria-hidden="true" />Flow analytics</h1>
        <p className="mt-1 text-sm text-text-muted">Counts from visits, exits and beds saved on this computer. No forecast or sample values.</p>
      </div>
      <button type="button" onClick={() => void load()} className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-3 text-sm"><RefreshCw size={14} aria-hidden="true" />Refresh</button>
    </header>
    {error && <p role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">{error}</p>}
    {!data ? !error && <p role="status" className="p-4 text-sm text-text-muted">Loading analytics…</p> : <>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label="Arrivals, last 24 hours" value={String(hours.reduce((sum, hour) => sum + hour.count, 0))} />
        <Tile label="Open visits" value={String(levels.reduce((sum, level) => sum + level.count, 0))} />
        <Tile label="Median arrival to exit" value={median === null ? 'No exits yet' : `${median} min`} detail={`${data.exits.length} recorded exits`} />
        <Tile label="Beds occupied" value={`${occupied} of ${enabledBeds.length}`} />
      </dl>
      <ArrivalsChart hours={hours} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Bars title="Open visits by triage level" rows={levels.map(level => ({ ...level, total: Math.max(1, ...levels.map(item => item.count)), text: String(level.count) }))} />
        <Bars title="Occupied beds by care level" rows={wards.map(ward => ({ ...ward, text: `${ward.count} of ${ward.total}` }))} />
      </div>
      <p className="text-xs text-text-muted">Updated {new Date(data.at).toLocaleTimeString()}. A clinician decides.</p>
    </>}
  </main>;
};

function Tile({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return <div className="rounded-lg border border-border bg-surface p-4"><dt className="text-sm text-text-muted">{label}</dt><dd className="mt-1 text-2xl font-semibold text-text">{value}</dd>{detail && <dd className="text-xs text-text-muted">{detail}</dd>}</div>;
}

function ArrivalsChart({ hours }: { hours: ReturnType<typeof arrivalsByHour> }) {
  const [active, setActive] = useState<number | null>(null);
  const peak = Math.max(1, ...hours.map(hour => hour.count));
  const shown = active === null ? null : hours[active];
  return <section className="rounded-lg border border-border bg-surface p-4" aria-labelledby="arrivals-heading">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h2 id="arrivals-heading" className="font-semibold text-text">Arrivals per hour</h2>
      <p className="text-sm tabular-nums text-text-muted">{shown ? `${shown.label}: ${shown.count} arrival${shown.count === 1 ? '' : 's'}` : `Busiest hour: ${Math.max(0, ...hours.map(hour => hour.count))}`}</p>
    </div>
    <div className="mt-4 flex h-40 items-stretch border-b border-border" aria-hidden="true" onMouseLeave={() => setActive(null)}>
      {hours.map((hour, index) => <div key={hour.start} onMouseEnter={() => setActive(index)} className="flex flex-1 items-end px-px">
        <div className={`w-full rounded-t bg-primary ${active !== null && active !== index ? 'opacity-40' : ''}`} style={{ height: `${(hour.count / peak) * 100}%` }} />
      </div>)}
    </div>
    <div className="mt-1 flex text-xs tabular-nums text-text-muted" aria-hidden="true">
      {hours.filter((_, index) => index % 6 === 0).map(hour => <span key={hour.start} className="flex-1">{hour.label}</span>)}
    </div>
    <details className="mt-3 text-sm"><summary className="cursor-pointer text-primary">Show as table</summary>
      <table className="mt-2 text-left tabular-nums"><thead><tr><th className="pr-6 font-semibold">Hour</th><th className="font-semibold">Arrivals</th></tr></thead>
        <tbody>{hours.map(hour => <tr key={hour.start}><td className="pr-6">{hour.label}</td><td>{hour.count}</td></tr>)}</tbody></table>
    </details>
  </section>;
}

function Bars({ title, rows }: { title: string; rows: Array<{ label: string; count: number; total: number; text: string }> }) {
  return <section className="rounded-lg border border-border bg-surface p-4"><h2 className="font-semibold text-text">{title}</h2>
    {rows.length === 0 ? <p className="mt-3 text-sm text-text-muted">No records yet.</p> : <ul className="mt-3 space-y-2">
      {rows.map(row => <li key={row.label} className="grid grid-cols-[7rem_minmax(0,1fr)_4.5rem] items-center gap-3 text-sm text-text">
        <span>{row.label}</span>
        <span className="h-3 rounded bg-surface-muted" aria-hidden="true"><span className="block h-full rounded bg-primary" style={{ width: `${(row.count / Math.max(1, row.total)) * 100}%` }} /></span>
        <span className="text-right tabular-nums">{row.text}</span>
      </li>)}
    </ul>}
  </section>;
}
