/** Convert saved visit rows into the view models used by the staff pages. */
import type { AcuityPriority, Patient, QueueItem } from '../types';

export interface VisitRow {
  id: string;
  visit_code?: string | null;
  created_at: string;
  display_name?: string | null;
  age_years?: number | null;
  sex?: string | null;
  department?: string | null;
  complaint?: string | null;
  vitals?: unknown;
  known_conditions?: string | null;
  level?: string | number | null;
  red_flags?: unknown;
  reasons?: unknown;
  stage: string;
  overridden?: boolean | number | null;
  override_reason?: string | null;
  /** 0 = nurse reviewed, 1 = waiting for review, 2 = flagged for a second clinician. */
  provisional?: boolean | number | null;
}

export const OPEN_STAGES = ['on_the_way', 'waiting', 'called', 'with_doctor', 'in_bed'];
export const WAITING_STAGES = ['waiting', 'called'];

/** Null means nobody has assessed the visit: the model abstained or triage has not happened. */
export function assessedLevel(level: VisitRow['level']): AcuityPriority | null {
  const value = Number(level);
  return level !== null && level !== undefined && Number.isInteger(value) && value >= 1 && value <= 5
    ? value as AcuityPriority
    : null;
}

/** An unassessed visit is ordered with Level 2 so it reaches a nurse quickly. */
export function displayPriority(level: VisitRow['level']): AcuityPriority {
  return assessedLevel(level) ?? 2;
}

const strings = (value: unknown): string[] => Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
const metadata = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};

export function visitCode(row: VisitRow): string {
  return row.visit_code || String(metadata(row.reasons).visit_code ?? `OPD-${row.id.slice(0, 8).toUpperCase()}`);
}

export function tokenNumber(row: VisitRow): string {
  return String(metadata(row.reasons).token_number ?? `T-${visitCode(row).slice(-4)}`);
}

export function reviewStatus(row: VisitRow): Patient['clinicianReviewStatus'] {
  if (Number(row.provisional) === 2 || assessedLevel(row.level) === null) return 'Needs Clinician Review';
  if (row.provisional) return 'Pending Review';
  return row.overridden ? 'Clinician Overridden' : 'Clinician Confirmed';
}

function patientStatus(row: VisitRow): Patient['status'] {
  if (row.stage === 'with_doctor') return 'In Consultation';
  if (row.stage === 'in_bed') return 'Admitted';
  if (row.stage === 'completed' || row.stage === 'left') return 'Discharged';
  const review = reviewStatus(row);
  return review === 'Clinician Confirmed' || review === 'Clinician Overridden' ? 'Triaged' : 'Waiting Triage';
}

/** Details that exist only in this session (such as the journey) are carried over from `existing`. */
export function toPatient(row: VisitRow, existing?: Patient): Patient {
  const meta = metadata(row.reasons);
  const assessed = assessedLevel(row.level) !== null;
  const reasons = strings(Array.isArray(row.reasons) ? row.reasons : meta.trace);
  return {
    ...existing,
    id: row.id,
    mrn: visitCode(row),
    name: row.display_name || 'Name not recorded',
    age: row.age_years ?? 0,
    gender: row.sex === 'F' ? 'Female' : row.sex === 'M' ? 'Male' : 'Other',
    department: row.department || (assessed ? 'Emergency' : 'Nurse review'),
    arrivalTime: row.created_at,
    chiefComplaint: row.complaint || '',
    vitals: metadata(row.vitals) as unknown as Patient['vitals'],
    acuityPriority: displayPriority(row.level),
    status: patientStatus(row),
    knownConditions: row.known_conditions ? [row.known_conditions] : [],
    currentMedicines: strings(meta.current_medications),
    clinicianReviewStatus: reviewStatus(row),
    clinicianOverrideReason: row.overridden ? row.override_reason ?? undefined : undefined,
    triageDecisionReason: row.overridden ? row.override_reason ?? undefined : existing?.triageDecisionReason,
    triageSnapshot: {
      ...(existing?.triageSnapshot ?? {
        suggestedDepartment: row.department || '',
        redFlags: strings(row.red_flags),
        plainReasons: reasons,
        warnings: [],
        matchedSymptomTags: [],
        geminiExtraTags: [],
      }),
      // Always from the saved row: a nurse may have assigned a level since this visit was loaded.
      abstained: !assessed,
      abstentionHeadline: assessed ? null : 'Not assessed: send to a nurse now',
    },
    journey: existing?.journey ?? [],
  };
}

const QUEUE_STAGE: Record<string, QueueItem['stage']> = {
  called: 'In Consultation', with_doctor: 'In Consultation', in_bed: 'Awaiting Bed', completed: 'Completed', left: 'Cancelled',
};

export function toQueueItem(row: VisitRow): QueueItem {
  const priority = displayPriority(row.level);
  return {
    id: row.id,
    token: tokenNumber(row),
    queueType: 'OPD',
    patientId: row.id,
    patientName: row.display_name || 'Name not recorded',
    priority,
    arrivalTime: row.created_at,
    stage: QUEUE_STAGE[row.stage] ?? 'Waiting Call',
    estimatedWaitMins: 0,
    assignedDoctorOrStation: row.department || 'Triage',
    status: row.stage === 'completed' ? 'Completed' : row.stage === 'left' ? 'Cancelled' : priority <= 2 ? 'Fast-Track' : 'Active',
  };
}
