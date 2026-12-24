import { describe, expect, it } from 'vitest';
import { oldAddress } from '../src/app/routes';
import { safeNext } from '../src/features/Auth';
import { makeView, terms } from '../src/lib/artifacts';
import { calendarDate, count, parseTime, words } from '../src/lib/format';
import { isLate, sortGoals, today, type Goal } from '../src/lib/goals';
import { finish, left, pause, resume, start } from '../src/lib/timer';
import { wrap } from '../src/lib/text';

const goal = (title: string, due_date: string | null, completed = false): Goal => ({ id: title, title, detail: '', category: '', due_date, completed });
const NOTES = 'Triangles keep their shape under load. A bridge deck passes the load to beams. Beams bend when the load is heavy.';

describe('goals', () => {
  it('puts the soonest first, then goals without a date, then finished ones', () =>
    expect(sortGoals([goal('done', '2020-01-01', true), goal('someday', null), goal('later', '2030-02-01'), goal('soon', '2030-01-01')]).map(item => item.title)).toEqual(['soon', 'later', 'someday', 'done']));
  it('uses the local calendar day', () => {
    const lateEvening = new Date(2026, 11, 24, 23, 59);
    expect(today(lateEvening)).toBe('2026-12-24');
    expect(isLate(goal('today', '2026-12-24'), lateEvening)).toBe(false);
    expect(isLate(goal('yesterday', '2026-12-23'), lateEvening)).toBe(true);
    expect(isLate(goal('finished', '2026-12-23', true), lateEvening)).toBe(false);
  });
});

describe('timer', () => {
  it('follows the clock and does not count pauses', () => {
    const timer = start(25, 'a', 0);
    expect(left(timer, 60_000)).toBe(24 * 60);
    const paused = pause(timer, 60_000);
    expect(left(paused, 999_999_999)).toBe(24 * 60);
    expect(left(resume(paused, 600_000), 660_000)).toBe(23 * 60);
    expect(left(timer, 99_999_999)).toBe(0);
    expect(left(finish(timer), 0)).toBe(0);
  });
});

describe('text', () => {
  it('reads server times as UTC, whether or not they say so', () => {
    for (const value of ['2026-12-24 10:00:00', '2026-12-24T10:00:00Z', '2026-12-24T15:30:00+05:30']) expect(parseTime(value).toISOString()).toBe('2026-12-24T10:00:00.000Z');
  });
  it('keeps calendar dates on their own day', () => expect(calendarDate('2026-12-24')).toMatch(/24/));
  it('counts and spells', () => { expect([count(1, 'lesson'), count(0, 'lesson'), count(2, 'person', 'people')]).toEqual(['1 lesson', '0 lessons', '2 people']); expect(words('pending_review')).toBe('Pending review'); });
  it('breaks lines between words', () => expect(wrap('one two three', 7)).toEqual(['one two', 'three']));
});

describe('study views', () => {
  it('finds the words that come up most', () => expect(terms(NOTES)[0]).toBe('load'));
  it('hides the answer on the front of a card', () => { for (const card of makeView('flashcards', 'Bridges', NOTES).cards) { expect(card.front).toContain('_____'); expect(card.front.toLowerCase()).not.toContain(card.answer); expect(card.back).not.toContain('_____'); } });
  it('works with almost no notes', () => { for (const type of ['summary', 'flashcards', 'knowledge_graph', 'mind_map'] as const) expect(makeView(type, 'Bridges', '')).toBeTruthy(); });
});

describe('addresses', () => {
  it('sends old links to the new screens', () => {
    expect(oldAddress('?section=pdfs', '')).toBe('/notes');
    expect(oldAddress('?session=a%2Fb', '')).toBe('/rooms/a%2Fb');
    expect(oldAddress('', '#reset=abc')).toBe('/reset-password#reset=abc');
    expect(oldAddress('?utm=1', '')).toBeNull();
  });
  it('only returns people to this site after signing in', () => { for (const bad of ['//evil.example', '/\\evil.example', 'https://evil.example', 'javascript:alert(1)', null]) expect(safeNext(bad)).toBe('/'); expect(safeNext('/courses/1?a=b')).toBe('/courses/1?a=b'); });
});
