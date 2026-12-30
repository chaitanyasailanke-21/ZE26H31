import { describe, expect, it } from 'vitest';
import { arrivalsByHour, medianStayMinutes, openByLevel } from './flowAnalytics';

const now = new Date(2026, 11, 28, 10, 30).getTime();
const visit = (hoursAgo: number, level: string | null = '3', stage = 'waiting') => ({ id: 'x', level, stage, created_at: new Date(now - hoursAgo * 3_600_000).toISOString() });

describe('flow analytics', () => {
  it('counts arrivals in the last 24 clock hours only', () => {
    const buckets = arrivalsByHour([visit(0), visit(0.25), visit(1), visit(23), visit(24)], now);
    expect(buckets).toHaveLength(24);
    expect([buckets[23].count, buckets[22].count, buckets[0].count]).toEqual([2, 1, 1]);
    expect(buckets.reduce((sum, bucket) => sum + bucket.count, 0)).toBe(4);
  });
  it('separates unassessed visits and leaves out closed ones', () => {
    const counts = openByLevel([visit(1, '1'), visit(1, 'ABSTAIN'), visit(1, null), visit(1, '1', 'left')]);
    expect(counts[0]).toEqual({ label: 'Level 1', count: 1 });
    expect(counts[5]).toEqual({ label: 'Not assessed', count: 2 });
  });
  it('returns no median without exits', () => {
    const exit = (min: number) => ({ arrival_at: new Date(now).toISOString(), exit_at: new Date(now + min * 60_000).toISOString() });
    expect(medianStayMinutes([])).toBeNull();
    expect(medianStayMinutes([exit(10), exit(30), exit(-5)])).toBe(20);
  });
});
