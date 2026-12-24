import type { IconName } from '../components/Icon';

export type Area = 'learn' | 'practise' | 'together' | 'you';
type Entry = { to: string; label: string; icon: IconName; about?: string };
export const NAV: { area: Area; title: string; entries: Entry[] }[] = [
  { area: 'learn', title: 'Learn', entries: [
    { to: '/', label: 'Today', icon: 'today' },
    { to: '/courses', label: 'Courses', icon: 'book', about: 'Short lessons with a certificate at the end.' },
    { to: '/tutor', label: 'Study assistant', icon: 'chat', about: 'Ask a question and get a checked explanation.' },
    { to: '/answers', label: 'Answer library', icon: 'answer', about: 'Worked explanations that show their sources.' },
    { to: '/curiosity', label: 'Curiosity', icon: 'spark', about: 'Surprising research, and room to ask about it.' },
  ] },
  { area: 'practise', title: 'Practise', entries: [
    { to: '/focus', label: 'Focus timer', icon: 'timer', about: 'A quiet scene and a clock.' },
    { to: '/quizzes', label: 'Quizzes', icon: 'quiz', about: 'Test yourself, or turn your notes into questions.' },
    { to: '/labs', label: 'Labs and guides', icon: 'flask', about: 'Safe experiments and ways to approach a subject.' },
    { to: '/study-views', label: 'Study views', icon: 'shapes', about: 'Mind maps, flashcards and summaries from your notes.' },
    { to: '/notes', label: 'My PDFs', icon: 'notes', about: 'A private shelf for your study PDFs.' },
    { to: '/career', label: 'Career lab', icon: 'career', about: 'Try a small piece of a real job.' },
  ] },
  { area: 'together', title: 'Together', entries: [
    { to: '/communities', label: 'Communities', icon: 'people', about: 'Groups to ask, share and chat with.' },
    { to: '/rooms', label: 'Study rooms', icon: 'video', about: 'Small video rooms for working together.' },
  ] },
  { area: 'you', title: 'You', entries: [
    { to: '/goals', label: 'Goals', icon: 'goal' },
    { to: '/account', label: 'Account', icon: 'person' },
    { to: '/feedback', label: 'Send feedback', icon: 'letter' },
    { to: '/journeys', label: 'Learner stories', icon: 'route' },
  ] },
];
export const STAFF_NAV: (Entry & { admin?: boolean })[] = [
  { to: '/staff/safety', label: 'Safety desk', icon: 'shield' },
  { to: '/staff/feedback', label: 'Feedback inbox', icon: 'letter', admin: true },
  { to: '/staff/ai-review', label: 'AI review', icon: 'answer', admin: true },
  { to: '/staff/service', label: 'Service', icon: 'timer', admin: true },
];

/** The part of the app an address belongs to, which decides its cover colour. */
export function areaOf(path: string): Area {
  const found = NAV.find(group => group.entries.some(entry => entry.to !== '/' && path.startsWith(entry.to)));
  return found?.area || (path === '/' ? 'learn' : 'you');
}
