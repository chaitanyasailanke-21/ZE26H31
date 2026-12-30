import { describe, expect, it } from 'vitest';
import { deriveAlerts, type AlertInput } from './alerts';

const now = Date.parse('2026-12-28T10:00:00Z');
const ago = (min: number) => new Date(now - min * 60_000).toISOString();
const base: AlertInput = { visits: [], beds: [], transfers: [], states: [], now };
const visit = (id: string, level: string | null, min: number, stage = 'waiting') => ({ id, level, stage, created_at: ago(min), visit_code: `OPD-${id}` });
const ids = (input: Partial<AlertInput>) => deriveAlerts({ ...base, ...input }).map(alert => alert.id);

describe('operational alerts', () => {
  it('is empty when nothing needs attention', () => {
    expect(ids({ visits: [visit('A', '3', 5), visit('B', '1', 90, 'with_doctor'), visit('C', null, 90, 'left')] })).toEqual([]);
  });

  it('raises unassessed and Level 1 patients at once and others after the wait limit', () => {
    expect(ids({ visits: [visit('A', 'ABSTAIN', 1), visit('B', '1', 0), visit('C', '2', 9), visit('D', '2', 10), visit('E', '3', 31)] }))
      .toEqual(['overdue:D:L2', 'unassessed:A', 'level1:B', 'overdue:E:L3']);
  });

  it('reports capacity by care level and ignores disabled beds', () => {
    const bed = (id: string, care_level: string, status: string, enabled = 1) => ({ id, care_level, status, enabled });
    const alerts = deriveAlerts({ ...base, beds: [bed('1', 'icu', 'occupied'), bed('2', 'icu', 'free', 0), bed('3', 'general', 'free')] });
    expect(alerts).toHaveLength(1);
    expect(alerts[0]).toMatchObject({ id: 'full:icu:2026-12-28', title: 'ICU beds are full', severity: 'Critical' });
  });

  it('reminds staff about transfers without a response', () => {
    const transfer = (id: string, status: string, min: number) => ({ id, status, created_at: ago(min), reference_no: `TR-${id}` });
    expect(ids({ transfers: [transfer('A', 'pending_review', 29), transfer('B', 'pending_review', 30), transfer('C', 'accepted', 99)] })).toEqual(['transfer:B']);
  });

  it('applies saved actions and lists resolved alerts last', () => {
    const alerts = deriveAlerts({ ...base, visits: [visit('B', '1', 1)],
      beds: [{ id: '1', care_level: 'icu', status: 'occupied', enabled: 1 }],
      states: [{ alert_id: 'full:icu:2026-12-28', acknowledged_by: 'demo-nurse', assigned_role: 'Admin', resolved: 1 }] });
    expect(alerts.map(alert => alert.id)).toEqual(['level1:B', 'full:icu:2026-12-28']);
    expect(alerts[1]).toMatchObject({ resolved: true, acknowledged: true, acknowledgedBy: 'demo-nurse', assignedRole: 'Admin' });
  });

  it('never hides a waiting patient, even with an old resolved record', () => {
    const resolved = (alert_id: string) => ({ alert_id, acknowledged_by: null, assigned_role: null, resolved: 1 });
    const alerts = deriveAlerts({ ...base, visits: [visit('A', '1', 9), visit('B', '2', 70)],
      states: [resolved('level1:A'), resolved('overdue:B'), resolved('overdue:B:L4'), resolved('overdue:B:L2')] });
    expect(alerts.map(alert => alert.resolved)).toEqual([false, false]);
  });
});
