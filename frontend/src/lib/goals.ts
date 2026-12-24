export type Goal = { id: string; title: string; detail: string; category: string; due_date: string | null; completed: number | boolean };

const pad = (value: number) => String(value).padStart(2, '0');
export const today = (now = new Date()) => `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
export const isLate = (goal: Goal, now = new Date()) => !goal.completed && !!goal.due_date && goal.due_date < today(now);
/** Unfinished goals first, the soonest at the top and those without a date after them. */
export const sortGoals = (goals: Goal[]) => [...goals].sort((a, b) => Number(!!a.completed) - Number(!!b.completed) || (a.due_date || '9999').localeCompare(b.due_date || '9999'));
