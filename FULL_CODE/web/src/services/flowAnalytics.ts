/** Summarise saved visits. Every number comes from the local database; nothing is forecast. */
import { assessedLevel, OPEN_STAGES, type VisitRow } from './visitMapping';

export interface ExitRow { arrival_at: string; exit_at: string }
export interface HourBucket { start: number; label: string; count: number }

const HOUR = 3_600_000;

/** Arrivals in each of the last 24 clock hours, oldest first. */
export function arrivalsByHour(visits: readonly VisitRow[], now: number): HourBucket[] {
  const current = new Date(now);
  current.setMinutes(0, 0, 0);
  const first = current.getTime() - 23 * HOUR;
  const buckets = Array.from({ length: 24 }, (_, index) => {
    const start = first + index * HOUR;
    return { start, label: new Date(start).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }), count: 0 };
  });
  for (const visit of visits) {
    const index = Math.floor((Date.parse(visit.created_at) - first) / HOUR);
    if (index >= 0 && index < 24) buckets[index].count += 1;
  }
  return buckets;
}

/** Open visits by level; visits without an assessed level are counted separately. */
export function openByLevel(visits: readonly VisitRow[]): Array<{ label: string; count: number }> {
  const open = visits.filter(visit => OPEN_STAGES.includes(visit.stage));
  return [
    ...[1, 2, 3, 4, 5].map(level => ({ label: `Level ${level}`, count: open.filter(visit => assessedLevel(visit.level) === level).length })),
    { label: 'Not assessed', count: open.filter(visit => assessedLevel(visit.level) === null).length },
  ];
}

/** Median minutes from arrival to exit, or null when there are no valid exits. */
export function medianStayMinutes(exits: readonly ExitRow[]): number | null {
  const stays = exits.map(row => (Date.parse(row.exit_at) - Date.parse(row.arrival_at)) / 60_000)
    .filter(value => Number.isFinite(value) && value >= 0).sort((a, b) => a - b);
  if (stays.length === 0) return null;
  const middle = Math.floor(stays.length / 2);
  return Math.round(stays.length % 2 ? stays[middle] : (stays[middle - 1] + stays[middle]) / 2);
}
