import { expect, test, PASSWORD } from './people';

test('someone signs up from an invitation and returns to it', async ({ guest: { page, go } }) => {
  await go('/courses');
  await expect(page.locator('.book').first()).toBeVisible(); // Visitors can look first.
  await page.getByRole('main').getByRole('link', { name: 'Create a free account' }).click();
  await page.getByLabel('Your name').fill('New Person');
  await page.getByLabel('Email address').fill(`new.${Date.now()}@example.test`);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible(); // An age group is needed.
  await page.getByLabel('Age group').selectOption('adult');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/workspace\/courses$/);
  await expect(page.getByRole('article').or(page.locator('.book')).first()).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('banner').getByRole('link', { name: 'Create account' })).toBeVisible();
});

test('a sign-in link cannot send anyone to another site', async ({ join }) => {
  const { page, go } = await join();
  await go('/sign-in?next=//evil.example/');
  await expect(page).toHaveURL(/127\.0\.0\.1:\d+\/workspace\/?$/);
});

test('old links, deep links and the back button work', async ({ guest: { page, go } }) => {
  for (const [old, now] of [['?section=assessments', '/quizzes'], ['?section=labs', '/labs'], ['?mode=register', '/sign-up'], ['?session=abc', '/rooms/abc'], ['#reset=token', '/reset-password#reset=token']]) {
    await page.goto('about:blank');
    await go(old);
    await expect(page).toHaveURL(new RegExp(`/workspace${now}$`));
  }
  await go('/labs/guides');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Labs/);
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Answer library' }).click();
  await expect(page).toHaveTitle(/Answer library/);
  await expect(page.getByRole('main')).toBeFocused();
  await page.goBack();
  await expect(page).toHaveURL(/labs\/guides$/);
  await page.reload();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Labs/);
});

test('goals are added, ticked and remembered', async ({ join }) => {
  const { page, go } = await join();
  await go('/');
  await page.getByLabel('New goal').fill('Read chapter four');
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByLabel('New goal')).toHaveValue('');
  await page.getByLabel('Read chapter four').click();
  await expect(page.getByText('Everything is ticked off.')).toBeVisible();
  await page.getByRole('main').getByRole('link', { name: 'All goals' }).click();
  await page.getByRole('button', { name: 'Done' }).click();
  await expect(page.getByLabel('Read chapter four', { exact: true })).toBeChecked();
});

test('a course is finished and gives a certificate', async ({ join }) => {
  const { page, go } = await join();
  await go('/courses');
  await page.locator('.book').first().getByRole('button').click();
  await expect(page).toHaveURL(/courses\/[^/]+$/);
  await expect(page.locator('.lessons > li').first()).toBeVisible();
  const lessons = await page.locator('.lessons > li').count();
  for (let lesson = 1; lesson <= lessons; lesson += 1) {
    await page.getByRole('button', { name: 'I have finished this lesson' }).filter({ visible: true }).click();
    if (lesson < lessons) await expect(page.locator('.lesson-tick.done')).toHaveCount(lesson);
  }
  await expect(page.locator('.certificate')).toContainText('Ann Learner');
});

test('the study assistant answers and keeps the conversation', async ({ join }) => {
  const { page, go } = await join();
  await go('/');
  await page.getByLabel('Ask the study assistant').fill('Why do ionic compounds conduct electricity when molten?');
  await page.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(page.locator('.question')).toContainText('ionic compounds');
  await expect(page.locator('.reply .answer').first()).toBeVisible();
  await expect(page).toHaveURL(/tutor\/[\w-]+$/);
  await page.reload();
  await expect(page.locator('.question')).toHaveCount(1);
  await expect(page.locator('.history li')).toHaveCount(1);
});

test('the focus timer survives a reload', async ({ join }) => {
  const { page, go } = await join();
  await go('/focus');
  await page.getByRole('button', { name: 'Start 25 minutes' }).click();
  await expect(page.getByRole('timer')).toHaveText(/24:5\d/);
  await page.reload();
  await expect(page.getByRole('timer')).toHaveText(/24:[345]\d/);
  await page.getByRole('button', { name: 'Pause' }).click();
  await expect(page.getByRole('button', { name: 'Carry on' })).toBeVisible();
  await page.getByRole('button', { name: 'Stop without saving' }).click();
  await expect(page.getByRole('timer')).toHaveText('25:00');
});

test('a session is renewed once, survives a lost reply, and a server error signs nobody out', async ({ join }) => {
  const { page, go } = await join();
  let renewals = 0;
  page.on('request', request => { if (request.url().endsWith('/auth/refresh')) renewals += 1; });
  await go('/');
  await expect(page.locator('.week')).toBeVisible();
  expect(renewals).toBe(1);
  // The server renews, but the reply never arrives, as when someone reloads twice quickly.
  const before = await page.context().cookies();
  await page.request.post('/api/v1/auth/refresh', { headers: { 'X-Session-Mode': 'cookie' }, data: {} });
  await page.context().clearCookies(); await page.context().addCookies(before);
  await page.reload();
  await expect(page.locator('.week')).toBeVisible();
  await page.route('**/auth/refresh', route => route.fulfill({ status: 418, body: '{}' }));
  await page.reload();
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
});

test('no script can read the session, and tabs sign out together', async ({ join }) => {
  const { page, go } = await join();
  await go('/');
  await expect(page.locator('.week')).toBeVisible();
  const readable = await page.evaluate(() => document.cookie + JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }));
  expect(readable).not.toMatch(/eyJ|token|refresh/i);
  const cookie = (await page.context().cookies()).find(item => item.name === 'learnmate_refresh')!;
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: 'Strict', path: '/api/v1/auth', expires: -1 });
  const other = await page.context().newPage();
  await other.goto('/workspace/goals');
  await expect(other.getByRole('button', { name: 'Sign out' })).toBeVisible();
  await other.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('main').getByRole('link', { name: 'Create a free account' })).toBeVisible();
  expect((await page.context().cookies()).filter(item => item.name === 'learnmate_refresh')).toEqual([]);
});

test('the workspace opens without a connection after one visit', async ({ guest: { page, go } }) => {
  await go('/focus');
  await page.evaluate(() => navigator.serviceWorker.ready);
  await expect.poll(() => page.evaluate(async () => (await caches.keys()).length)).toBe(1);
  await page.reload();
  await expect(page.getByRole('timer')).toBeVisible();
  await page.context().setOffline(true);
  await page.reload();
  await expect(page.getByRole('timer')).toBeVisible();
});

test('an ended session keeps what was typed, and signing in again carries on', async ({ join }) => {
  const { page, go } = await join();
  await go('/goals');
  await page.getByLabel('What will you finish?').fill('A half-written goal');
  await page.context().clearCookies();
  await page.route('**/api/v1/goals*', route => route.fulfill({ status: 401, body: '{}' }), { times: 1 });
  await page.getByRole('button', { name: 'Add goal' }).click();
  const dialog = page.getByRole('dialog', { name: 'Sign in again to carry on' });
  await dialog.getByLabel('Password').fill('not the password');
  await dialog.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(dialog.getByRole('alert')).toBeVisible();
  await dialog.getByLabel('Password').fill(PASSWORD);
  await dialog.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByLabel('What will you finish?')).toHaveValue('A half-written goal');
  await page.getByRole('button', { name: 'Add goal' }).click();
  await expect(page.getByLabel('A half-written goal', { exact: true })).toBeVisible();
});

test('a server that is starting does not sign anyone out', async ({ join }) => {
  const { page, go } = await join();
  await page.route('**/auth/refresh', route => route.fulfill({ status: 418, body: '{}' }));
  await go('/');
  await expect(page.getByText(/You are still signed in/)).toBeVisible();
  await page.unroute('**/auth/refresh');
  await page.getByRole('button', { name: 'Try now' }).click();
  await expect(page.locator('.week')).toBeVisible();
});

test('a visitor keeps their question when they sign up', async ({ guest: { page, go } }) => {
  await go('/curiosity');
  await page.getByRole('link', { name: 'Ask about it' }).first().click();
  await page.getByRole('main').getByRole('link', { name: 'Create a free account' }).click();
  await page.getByLabel('Your name').fill('Curious Person');
  await page.getByLabel('Email address').fill(`curious.${Date.now()}@example.test`);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByLabel('Age group').selectOption('adult');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByLabel('Your question')).toHaveValue(/Help me understand this research/);
  await expect(page.getByRole('button', { name: 'Study circles' })).toHaveCount(0); // They are for teens.
});

test('searching keeps every letter and can be shared', async ({ guest: { page, go } }) => {
  await go('/answers');
  const box = page.getByRole('searchbox', { name: 'Search' });
  await box.pressSequentially('common denominator', { delay: 15 });
  await expect(box).toHaveValue('common denominator');
  await expect(page).toHaveURL(/q=common\+denominator/);
  await page.reload();
  await expect(box).toHaveValue('common denominator');
  await expect(page.getByRole('main').getByRole('heading', { level: 2 })).toHaveCount(1);
});

test('text typed while something is being sent is kept', async ({ join }) => {
  const { page, go } = await join();
  await go('/');
  await page.route('**/api/v1/goals', async route => { await new Promise(done => setTimeout(done, 600)); await route.continue(); }, { times: 1 });
  const box = page.getByLabel('New goal');
  await box.fill('First');
  await box.press('Enter');
  await box.pressSequentially('Second');
  await expect(page.getByLabel('First', { exact: true })).toBeVisible();
  await expect(box).toHaveValue('Second');
  await page.route('**/api/v1/goals', route => route.fulfill({ status: 400, body: '{"error":{"code":"x","message":"Not now."}}' }), { times: 1 });
  await box.press('Enter');
  await expect(page.getByText('Not now.')).toBeVisible();
  await expect(box).toHaveValue('Second');
});

test('the timer runs on other screens and says when it ends', async ({ guest: { page, go } }) => {
  await page.clock.install();
  await go('/focus');
  await page.getByLabel('Length').selectOption('10');
  await page.getByRole('button', { name: 'Start 10 minutes' }).click();
  await page.reload();
  await expect(page.getByLabel('Length')).toHaveValue('10');
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Answer library' }).click();
  await expect(page.getByRole('link', { name: /Focus timer, 10 minutes left/ })).toBeVisible();
  await page.clock.fastForward('10:05');
  await expect(page.getByText(/10 minutes done/)).toBeVisible();
  await expect(page.getByRole('link', { name: /Focus timer,/ })).toHaveCount(0);
});

test('focus follows what someone does', async ({ join }) => {
  const person = await join();
  const { page, go } = person;
  for (const title of ['One', 'Two']) await person.api('/goals', { title });
  await go('/goals');
  await page.getByLabel('One', { exact: true }).click();
  await expect(page.getByLabel('Two', { exact: true })).toBeFocused();
  await page.getByRole('button', { name: 'Delete Two' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByRole('button', { name: 'Delete Two' })).toBeFocused();
  await go('/labs');
  await page.getByRole('button', { name: 'Subject guides' }).click();
  await expect(page).toHaveURL(/labs\/guides$/);
  await expect(page.getByRole('button', { name: 'Subject guides' })).toBeFocused();
  await go('/study-views');
  await page.getByRole('button', { name: 'Make a mind map' }).click();
  await expect(page.locator('.desk')).toBeFocused();
  await expect(page.locator('.desk')).toBeInViewport();
});

test('a course link offers to start the course', async ({ join }) => {
  const { page, go } = await join();
  await go('/courses/course-python');
  await page.getByRole('button', { name: 'Start this course' }).click();
  await expect(page.locator('.lessons pre').first()).toContainText('minutes = 25');
  await go('/courses/course-python/certificate');
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(page.getByRole('button', { name: /Print/ })).toHaveCount(0);
});
