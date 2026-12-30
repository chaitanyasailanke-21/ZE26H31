/** Build operational alerts from saved records. No alert is stored or invented here. */
import type { HospitalAlert, UserRole } from '../types';
import { queueDeadline, DEFAULT_WAIT_CAPS, type QueueWaitCaps } from '../triage/queueOrder';
import { assessedLevel, visitCode, WAITING_STAGES, type VisitRow } from './visitMapping';

export interface AlertBedRow { id: string; care_level: string; enabled: boolean | number; status: string; held_until?: string | null }
export interface AlertTransferRow { id: string; reference_no: string; status: string; created_at: string }
export interface AlertStateRow { alert_id: string; acknowledged_by: string | null; assigned_role: string | null; resolved: number | boolean }
export interface AlertInput {
  visits: readonly VisitRow[];
  beds: readonly AlertBedRow[];
  transfers: readonly AlertTransferRow[];
  states: readonly AlertStateRow[];
  caps?: QueueWaitCaps;
  now: number;
}

/** Operational reminders, not clinical limits. */
export const TRANSFER_REMINDER_MINUTES = 30;
export const NEARLY_FULL_RATIO = 0.9;

/** Patient alerts clear when the patient is assessed or seen; the server refuses to resolve them. */
export const canResolveAlert = (id: string) => !/^(unassessed|level1|overdue):/.test(id);

type Draft = Pick<HospitalAlert, 'id' | 'title' | 'message' | 'severity' | 'category' | 'targetLink'> & { since: number };
const minutes = (from: number, to: number) => Math.max(0, Math.floor((to - from) / 60_000));

export function deriveAlerts({ visits, beds, transfers, states, caps = DEFAULT_WAIT_CAPS, now }: AlertInput): HospitalAlert[] {
  const drafts: Draft[] = [];
  for (const visit of visits) {
    if (!WAITING_STAGES.includes(visit.stage)) continue;
    const level = assessedLevel(visit.level);
    const since = Date.parse(visit.created_at);
    const code = visitCode(visit);
    const waited = `${minutes(since, now)} min since arrival.`;
    if (level === null) {
      drafts.push({ id: `unassessed:${visit.id}`, since, severity: 'Critical', category: 'Clinical Triage', targetLink: 'patients',
        title: `${code} needs a nurse assessment`, message: `No triage level could be assigned. ${waited}` });
    } else if (level === 1) {
      drafts.push({ id: `level1:${visit.id}`, since, severity: 'Critical', category: 'Clinical Triage', targetLink: 'queues',
        title: `Level 1 patient ${code} has not reached a doctor`, message: waited });
    } else if (queueDeadline({ id: visit.id, created_at: visit.created_at, level }, caps) <= now) {
      drafts.push({ id: `overdue:${visit.id}:L${level}`, since, severity: level === 2 ? 'Critical' : 'Warning', category: 'Wait Time', targetLink: 'queues',
        title: `Level ${level} patient ${code} is past the wait limit`, message: waited });
    }
  }

  // Capacity alerts restart each day so yesterday's "resolved" does not hide today's shortage.
  const day = new Date(now).toISOString().slice(0, 10);
  const enabled = beds.filter(bed => Boolean(bed.enabled));
  for (const care of [...new Set(enabled.map(bed => bed.care_level))].sort()) {
    const group = enabled.filter(bed => bed.care_level === care);
    const free = group.filter(bed => bed.status === 'free' || (bed.status === 'held' && Date.parse(bed.held_until ?? '') <= now)).length;
    const name = care.length <= 3 ? care.toUpperCase() : care.charAt(0).toUpperCase() + care.slice(1);
    if (free === 0) {
      drafts.push({ id: `full:${care}:${day}`, since: now, severity: 'Critical', category: 'Capacity', targetLink: 'bed-board',
        title: `${name} beds are full`, message: `0 of ${group.length} beds are free.` });
    } else if ((group.length - free) / group.length >= NEARLY_FULL_RATIO) {
      drafts.push({ id: `nearly-full:${care}:${day}`, since: now, severity: 'Warning', category: 'Capacity', targetLink: 'bed-board',
        title: `${name} beds are nearly full`, message: `${free} of ${group.length} beds are free.` });
    }
  }

  for (const transfer of transfers) {
    const since = Date.parse(transfer.created_at);
    if (transfer.status !== 'pending_review' || minutes(since, now) < TRANSFER_REMINDER_MINUTES) continue;
    drafts.push({ id: `transfer:${transfer.id}`, since, severity: 'Warning', category: 'Transfer Delay', targetLink: 'transfers',
      title: `Transfer ${transfer.reference_no} is waiting for a response`, message: `Requested ${minutes(since, now)} min ago.` });
  }

  const saved = new Map(states.map(state => [state.alert_id, state]));
  return drafts
    .map(({ since, ...draft }): HospitalAlert & { since: number } => {
      const state = saved.get(draft.id);
      return {
        ...draft, since,
        timestamp: new Date(since).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        acknowledged: Boolean(state?.acknowledged_by),
        acknowledgedBy: state?.acknowledged_by ?? undefined,
        assignedRole: (state?.assigned_role as UserRole | null) ?? undefined,
        resolved: Boolean(state?.resolved) && canResolveAlert(draft.id),
      };
    })
    .sort((a, b) => Number(a.resolved) - Number(b.resolved)
      || Number(a.severity !== 'Critical') - Number(b.severity !== 'Critical')
      || a.since - b.since)
    .map(({ since: _since, ...alert }) => alert);
}
