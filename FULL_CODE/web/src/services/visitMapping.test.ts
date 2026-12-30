import { describe, expect, it } from 'vitest';
import { reviewStatus, tokenNumber, toPatient, toQueueItem, type VisitRow } from './visitMapping';

const row = (extra: Partial<VisitRow> = {}): VisitRow => ({
  id: 'abcdef12-0000-4000-8000-000000000000', created_at: '2026-12-28T08:00:00Z', stage: 'waiting', level: '3', provisional: 0, ...extra,
});

describe('saved visit mapping', () => {
  it.each(['ABSTAIN', null, '', '0', '7'])('never shows unassessed level %s as routine', level => {
    const patient = toPatient(row({ level }));
    expect(patient.acuityPriority).toBe(2);
    expect(patient.clinicianReviewStatus).toBe('Needs Clinician Review');
    expect(patient.triageSnapshot?.abstained).toBe(true);
    expect(toQueueItem(row({ level })).priority).toBe(2);
  });

  it('clears the unassessed marker once a nurse assigns a level', () => {
    const before = toPatient(row({ level: null }));
    expect(toPatient(row({ level: '2', overridden: 1 }), before).triageSnapshot?.abstained).toBe(false);
  });

  it('keeps the saved review decision after a reload', () => {
    expect(reviewStatus(row())).toBe('Clinician Confirmed');
    expect(reviewStatus(row({ overridden: 1 }))).toBe('Clinician Overridden');
    expect(reviewStatus(row({ provisional: 1 }))).toBe('Pending Review');
    expect(reviewStatus(row({ provisional: 2 }))).toBe('Needs Clinician Review');
  });

  it('does not return departed patients to the waiting queue', () => {
    expect(toQueueItem(row({ stage: 'left' }))).toMatchObject({ stage: 'Cancelled', status: 'Cancelled' });
    expect(toQueueItem(row({ stage: 'completed' })).stage).toBe('Completed');
    expect(toPatient(row({ stage: 'left' })).status).toBe('Discharged');
  });

  it('uses the issued token and keeps session-only journey details', () => {
    expect(tokenNumber(row({ reasons: { token_number: 'T-9Z8Y' } }))).toBe('T-9Z8Y');
    expect(tokenNumber(row({ visit_code: 'OPD-ABCDEF12' }))).toBe('T-EF12');
    const first = { ...toPatient(row()), journey: [{ id: 'j1' }] } as ReturnType<typeof toPatient>;
    expect(toPatient(row({ level: '1' }), first)).toMatchObject({ acuityPriority: 1, journey: [{ id: 'j1' }] });
  });
});
