/** Exercise books come in one colour per subject. White text must stay readable on each of these. */
const COLOURS: [RegExp, string][] = [[/math/i, '#b3401a'], [/phys/i, '#2b4acb'], [/chem/i, '#74327f'], [/bio/i, '#0b6e57'], [/scien|stem|engineer/i, '#0b6e57'], [/comput|data|tech|\bai\b|program/i, '#1a6482'], [/creativ|art|design|writ|language/i, '#a5235d']];
export const bookColour = (subject: string) => COLOURS.find(([pattern]) => pattern.test(subject || ''))?.[1] || '#323a63';
export const SCIENCES = ['Biology', 'Chemistry', 'Physics'];
export const TUTOR_SUBJECTS = [...SCIENCES, 'Mathematics'];
