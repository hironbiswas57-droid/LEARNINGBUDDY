/** The server stores UTC times, some of them without saying so. */
export const parseTime = (value: string) => new Date(/Z|[+-]\d\d:?\d\d$/.test(value) ? value : `${value.replace(' ', 'T')}Z`);

const format = (options: Intl.DateTimeFormatOptions) => (value: string | Date) => new Intl.DateTimeFormat(undefined, options).format(typeof value === 'string' ? parseTime(value) : value);
export const longDate = format({ weekday: 'long', day: 'numeric', month: 'long' });
export const shortDate = format({ day: 'numeric', month: 'short' });
export const fullDate = format({ day: 'numeric', month: 'long', year: 'numeric' });
export const clock = format({ hour: 'numeric', minute: '2-digit' });
export const dateAndTime = format({ day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });

/** A plain calendar date such as 2026-12-24, which has no time zone. */
export const calendarDate = (value: string) => { const [year, month, day] = value.split('-').map(Number); return shortDate(new Date(year, month - 1, day)); };

export function when(value: string) {
  const time = parseTime(value);
  const minutes = Math.round((Date.now() - time.getTime()) / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  return time.toDateString() === new Date().toDateString() ? clock(time) : dateAndTime(time);
}

export const count = (number: number, one: string, many = `${one}s`) => `${number.toLocaleString()} ${number === 1 ? one : many}`;
export const minutesAndSeconds = (seconds: number) => `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
/** Turns a stored value such as pending_review into words. */
export const words = (value: string) => { const text = String(value || '').replaceAll('_', ' '); return text.charAt(0).toUpperCase() + text.slice(1); };
export const initials = (name: string) => (name || 'L').trim().split(/\s+/).slice(0, 2).map(part => part[0]).join('').toUpperCase();
export const query = (values: Record<string, string | number>) => new URLSearchParams(Object.entries(values).filter(([, value]) => value !== '').map(([key, value]) => [key, String(value)])).toString();
