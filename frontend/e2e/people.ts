import { test as base, expect, type Browser, type Page } from '@playwright/test';

type Session = { token: string; password: string; user: { id: string; email: string; display_name: string } };
const toSession = ({ data }: any, password: string): Session => ({ user: data.user, token: data.tokens.access_token, password });
export const PASSWORD = 'correct horse battery';
let made = 0;

/** Every console error or failed script fails the test, unless the test says what it expects. */
export const watch = (page: Page, problems: string[]) => {
  page.on('pageerror', error => problems.push(error.message));
  page.on('console', message => { if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) problems.push(message.text()); });
  page.on('response', response => { if (response.status() >= 500) problems.push(`${response.status()} ${response.url()}`); });
};

export class Person {
  constructor(readonly page: Page, readonly name: string, readonly session: Session | null) {}
  /** Opens a workspace address, such as /courses. */
  go = (path: string) => this.page.goto(`/workspace${path === '/' ? '' : path}`);
  async api(path: string, body?: unknown, method = body ? 'POST' : 'GET') {
    const response = await this.page.request.fetch(`/api/v1${path}`, { method, headers: { Authorization: `Bearer ${this.session!.token}` }, ...(body ? { data: body } : {}) });
    expect(response.ok(), `${method} ${path}: ${response.status()}`).toBe(true);
    return (await response.json()).data;
  }
}

async function open(browser: Browser, name: string, session: Session | null, problems: string[], options = {}) {
  const context = await browser.newContext({ permissions: ['camera', 'microphone'], ...options });
  if (session) {
    const response = await context.request.post('/api/v1/auth/login', { headers: { 'X-Session-Mode': 'cookie' }, data: { email: session.user.email, password: session.password } });
    expect(response.ok(), await response.text()).toBe(true);
    const page = await context.newPage();
    await page.goto('/robots.txt');
    await page.evaluate(id => localStorage.setItem('learnmate-signed-in', id), session.user.id);
    await page.close();
  }
  const page = await context.newPage();
  watch(page, problems);
  return new Person(page, name, session);
}

type Join = (age?: 'adult' | 'teen', options?: object) => Promise<Person>;
export const test = base.extend<{ problems: string[]; join: Join; admin: () => Promise<Person>; guest: Person }>({
  problems: [async ({}, give) => { const problems: string[] = []; await give(problems); expect(problems).toEqual([]); }, { auto: true }],
  join: async ({ browser, request, problems }, give) => {
    const people: Person[] = [];
    await give(async (age = 'adult', options = {}) => {
      made += 1;
      const name = `${age === 'teen' ? 'Tia' : 'Ann'} Learner${process.env.TEST_WORKER_INDEX}x${made}`;
      const response = await request.post('/api/v1/auth/register', { data: { display_name: name, email: `${name.replace(' ', '.').toLowerCase()}@example.test`, password: PASSWORD, age_bracket: age } });
      expect(response.ok(), await response.text()).toBe(true);
      const person = await open(browser, name, toSession(await response.json(), PASSWORD), problems, options);
      people.push(person);
      return person;
    });
    await Promise.all(people.map(person => person.page.context().close()));
  },
  admin: async ({ browser, request, problems }, give) => {
    let person: Person | undefined;
    await give(async () => {
      const response = await request.post('/api/v1/auth/login', { data: { email: 'root@example.test', password: 'long enough password' } });
      expect(response.ok(), await response.text()).toBe(true);
      return person = await open(browser, 'Admin', toSession(await response.json(), 'long enough password'), problems);
    });
    await person?.page.context().close();
  },
  guest: async ({ browser, problems }, give) => { const person = await open(browser, 'Guest', null, problems); await give(person); await person.page.context().close(); },
});
export { expect };
