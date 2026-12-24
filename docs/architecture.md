# Architecture

One Python server answers every request: pages, the API, and live updates. It keeps its data in SQLite and, when hosted, copies every change to Firestore. This keeps LearnMate on free plans, and lets the same code run as an offline Windows app.

```mermaid
flowchart LR
  Browser["Workspace (React)"] -->|"/api/v1"| Gateway["Gateway: limits, headers, timing"]
  Vercel["Vercel: pages"] -.->|"passes on /api"| Gateway
  Gateway --> Routers["Routers: check input and sign-in"]
  Routers --> Services["Services: the rules"]
  Services --> SQLite[("SQLite")]
  SQLite -->|"every 2 seconds"| Firestore[("Firestore copy")]
  Services --> AI["AI provider"]
  Services --> Wikipedia
  SQLite --> Outbox["Outbox: email index, Slack, Airtable"]
  Browser <-->|"WebRTC calls"| Peer["Other browsers"]
```

| Decision | Why | What it costs |
|---|---|---|
| One server with SQLite | Free, fast, and the same as the Windows app | Cannot spread over several servers |
| Firestore holds a copy, and is not queried | Its free quota would run out with a few hundred learners | About two seconds of changes can be lost in a crash |
| FastAPI with ordinary, blocking services | Simple code. Only streams need to be asynchronous | At most 100 requests at once |
| Calls connect browsers directly | No media server to pay for | Six people, and some networks block it |

## Where things are

| Folder | Holds |
|---|---|
| `learnmate/api/` | `gateway.py` wraps every request, `core.py` has sign-in checks and limits, `headers.py` has the security headers, `pages.py` serves files, and `routers/` has one file for each part of the product |
| `learnmate/services/` | The rules. Each file says what it does in its first line |
| `learnmate/migrations/` | Numbered database changes. They run when the server starts |
| `learnmate/replica.py`, `firestore.py` | The hosted copy. See [data storage](data-model.md) |
| `learnmate/library.py` | Builds the study library into the container, so a sleeping server wakes quickly |
| `frontend/` | The workspace |
| `index.html`, `assets/site/`, `static/` | The landing page, reference pages, and service worker |
| `desktop/` | The Windows app |
| `tools/` | Smoke test, load test, API types, and the library importer |

## A request

1. The gateway gives it an ID, checks its size, and applies the limit for that person or address.
2. The router checks the body and whether the person is signed in with the right role.
3. The service opens one database transaction, applies the rules, and returns plain data.
4. The answer is `{"data": …}`, with `meta.next_cursor` for long lists, or `{"error": {"code": …, "message": …}}`.

`/api/v1/openapi.json` describes every route. `/docs` lists the main ones. `tests/contract/routes.json` records the status, shape, and sign-in rule of each, so a change is never accidental.

Database connections are reused, because opening one costs more than most queries. One that saw an error is closed instead.

## Signing in

The workspace sends `X-Session-Mode: cookie`. The server then puts the refresh token in a cookie that only `/api/v1/auth` receives and no script can read. The header also stops other websites from using that cookie, since they cannot send it. The access token lasts 20 minutes and stays in memory.

Refresh tokens work once. If a reply is lost, the previous token still works for a minute. Any later reuse ends the session, because it means someone else has a copy. Programs that do not send the header get the refresh token in the answer instead.

Roles are `LEARNER`, `MODERATOR`, and `ADMIN`. Sign-up always gives `LEARNER`. The [moderation guide](moderation.md) has the details.

## Who can see whom

`services/policy.py` decides for every social feature: teens and adults never see or reach each other, blocks work both ways, and only members see inside a community. Ages are stated by each person and not checked.

Shared files carry a signature from a key in the sender's browser, and their content is checked again when they are opened. That shows a file was not changed. It does not show that it is safe.

## The study assistant

```mermaid
sequenceDiagram
  participant L as Learner
  participant S as Server
  participant A as AI provider
  L->>S: Question
  S->>S: Safety check, daily allowance, find sources
  S->>A: Write a draft from the sources
  A-->>S: Draft
  S->>S: Remove citations that do not hold up
  S->>A: Review the draft
  alt Approved
    S-->>L: Answer with sources
  else Rejected
    S->>A: Rewrite once, then review again
    S-->>L: Answer, or a note that none could be approved
  end
  S->>S: Save the question and answer together
```

[How answers are made and measured](ai-quality.md) explains the steps, limits, and scores.

The study library has 710 chemistry and 615 physics records made from supplied datasets by `tools/build_science_library.py`, an original glossary, and maths examples. They are marked **unverified** until someone checks them. The supplied biology set is not used, because it holds database exercises and not lessons.

Learners can offer a PDF as a shared source. An admin must approve it, and the learner can withdraw it. Nothing trains a model automatically.

## Live updates

Open pages follow `GET /api/v1/events`, a stream of server-sent events. An event only says that a topic changed. The page then reloads it through the normal routes, which check access again. If the stream is unavailable, pages refresh on a timer.

| Topic | Who may follow it |
|---|---|
| `sessions` | Anyone; the list itself is filtered by age group |
| `notifications` | The signed-in person, for their own notifications |
| `chat:{community}` | Members of the community |
| `messages:{community}:{person}` | The two people in the conversation |
| `circle:{room}` | People allowed in the Curiosity room |
| `session:{id}` | People in the live room |

## Study rooms

The host lets people in. Each pair of browsers then connects directly, and the server only passes on the setup messages. `frontend/src/lib/call.ts` handles changes from either side, reconnecting, and people who reload. Transcripts are saved only when everyone who attended has agreed. After the end, each person can still open the room to read their own notes and the transcripts from while they were there.

## The workspace

The look comes from a school exercise book: cool ruled paper, blue-black ink, a pink margin, and coloured covers. Each part of the workspace has a cover colour, and the current page is marked in highlighter yellow. Headings use Gabarito and text uses Atkinson Hyperlegible Next. Both fonts are served by the app. Colours and spacing are defined once, at the top of `frontend/src/styles/base.css`.

| Area | Screens |
|---|---|
| Learn (blue) | `/`, `/courses`, `/courses/:id`, `/tutor/:id`, `/answers`, `/curiosity/:tab` |
| Practise (green) | `/focus`, `/quizzes/:id`, `/labs/:tab`, `/labs/experiments/:id`, `/study-views`, `/notes/:id`, `/career/:id` |
| Together (plum) | `/communities/:id`, `/communities/:id/chat`, `/communities/:id/messages/:person`, `/rooms/:id` |
| You (slate) | `/goals`, `/account`, `/notifications`, `/feedback`, `/journeys`, `/staff/…` |

Addresses are under `/workspace`. Links from before screens had addresses, such as `/workspace?section=pdfs`, still work.

On a phone, a bar at the bottom holds the four most used screens and a menu with the rest. Every screen is checked for accessibility (WCAG 2.2 AA rules in axe) and sideways scrolling at 375 and 1280 pixels. Automated checks find only some problems, so test new screens with a keyboard and a screen reader too.

- `src/app/`: addresses, the page frame, and the signed-in person. Each screen's code loads when it is first opened.
- `src/features/`: one file for each screen or group of screens.
- `src/components/`: shared parts, such as dialogs, chat, and reporting.
- `src/api/`: every request. `schema.d.ts` is generated from the server, so a wrong address or field fails the type check.

Built files get a new name whenever they change, so browsers keep them for a year. Pages are always checked for a new version. The service worker keeps the pages and files someone has used, for offline use. It never stores answers from the API.

## The Windows app

PyInstaller packs the server and the built workspace. A small launcher makes a random secret on first start and keeps the data in `%LOCALAPPDATA%\LearnMate`. The installer is not signed, so Windows may warn about an unknown publisher.

## Not built

These were in the original plan and have no working feature: parent accounts and consent, educator classes, tutor booking, payments, text recognition for scanned PDFs, virus scanning, and rooms for more than six people. Some have unused tables from the first migration.
