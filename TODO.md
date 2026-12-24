# To do

What is left for people to do, most urgent first. The code for all six phases of the [roadmap](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/issues/70) is done. Everything here fits free plans.

## Do now

- [ ] **Keep people's data.** Until this is done, every account is lost whenever the server restarts.
  - Create a Firebase project on the free Spark plan, and a Firestore database. Choose the region carefully, because it cannot be changed.
  - Put the service account key in Render as `FIRESTORE_CREDENTIALS`.
  - Publish `firestore.rules`, then run `python -m learnmate.transfer status`. All steps: [data storage](docs/data-model.md#set-up).
- [ ] **Create the first admin.** Set `LEARNMATE_BOOTSTRAP_ADMIN_EMAIL` and `LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD` in Render. See [settings](docs/operations.md#settings).
- [ ] **Choose at least two moderators**, and agree who acts when someone may be in danger. See the [moderation guide](docs/moderation.md).

## Before inviting many people

- [ ] Get legal advice on consent, privacy, and how long to keep data, above all for teens. Start from [this list](docs/privacy.md#before-many-teens-use-it).
- [ ] Ask the live study assistant a real question. If it cannot answer, check the two `CLOUDFLARE_` settings in Render.
- [ ] Set up password reset emails with any provider that has a free plan: the four `SMTP_` settings. Until then, nobody can recover an account.
- [ ] Turn on private vulnerability reporting: **Settings → Security**. Only the repository owner can.
- [ ] Tidy the Git history. Large files that nobody uses any more are gone from the project but still in its history. Only the owner can remove them there, with [`git filter-repo`](https://github.com/newren/git-filter-repo). Everyone must make a fresh copy of the project afterwards.
- [ ] Protect `main`: require a pull request and passing checks. Only the owner can.
- [ ] Confirm that the built-in answers marked "Checked by an expert" really were. If not, an admin can change the label in the answer library.
- [ ] Confirm you may use the animated scenes in `assets/scenes/`. Their source is not recorded.
- [ ] Look at the second Render service, `learnmate-ai`. It serves a page without the app, so it looks like a leftover. Remove it if nobody needs it.

## Try by hand

Automated tests cover Chrome with stand-ins for outside services. These need a person:

- [ ] The [Vercel address](https://learningbuddy-eight.vercel.app/): sign in, reload, and check you are still signed in. Then ask a question and watch the answer appear bit by bit, and chat between two browsers.
- [ ] A video call between two homes, and between a home and a school network. If it fails, add a TURN server.
- [ ] Safari and Firefox, on a computer and a phone.
- [ ] The main screens with a screen reader.
- [ ] The Windows installer. Run **Build LearnMate installers** on GitHub, then install the result.
- [ ] The voice guide, if you want it. It has never been tried with a real Vapi account.

## Know about

- One server only. By our measurements it can serve about 70 people clicking around at once, and [other limits](docs/operations.md#how-many-people-it-can-serve) come sooner.
- About 40 new AI answers a day for everyone together.
- Uploaded files are not checked for viruses.
- If the AI review is down, answers are shown as unverified drafts.
- A crash can lose the last two seconds of changes.
- Visitors on the Vercel address who are not signed in may share one request limit.
- Error counts are kept in memory, so they are lost when the free server sleeps.
