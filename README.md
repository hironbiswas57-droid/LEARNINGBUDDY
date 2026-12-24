<div align="center">

<img src="assets/learnmate-app-icon.svg" width="88" alt="">

# LearnMate

**Start with the part you don’t get.**

A free study workspace for school and university learners aged 13 and over.<br>
Ask about one confusing thing, practise it until it sticks, and study with other people.

[Open LearnMate](https://learningbuddy-eight.vercel.app/) &nbsp;|&nbsp; [Backup address](https://learnmate-ai-fullstack.onrender.com/) &nbsp;|&nbsp; [API](https://learnmate-ai-fullstack.onrender.com/docs) &nbsp;|&nbsp; [Research](https://learnmate-ai-fullstack.onrender.com/research)

[![Verify and build](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/actions/workflows/verify-and-build.yml/badge.svg?branch=main)](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/actions/workflows/verify-and-build.yml)
[![Check the live site](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/actions/workflows/check-live-site.yml/badge.svg)](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/actions/workflows/check-live-site.yml)

<img src="docs/images/landing.webp" width="800" alt="The LearnMate start page, with a box to type a question and three exercise books: Learn, Practise and Together">

</div>

The free server sleeps when nobody uses it, so the first visit can take about a minute.

## Contents

- **For everyone:** [What you can do](#what-you-can-do) and [a learner’s journey](#a-learners-journey)
- **For developers:** [Run it](#run-it), [architecture](#architecture), [how it works](#how-it-works), [data](#data), [tests](#tests), [project layout](#project-layout)
- **For the people running it:** [Safety](#safety), [put it online for free](#put-it-online-for-free), [releases](#releases), [limits](#limits)

## What you can do

```mermaid
mindmap
  root((LearnMate))
    Learn
      Short courses with certificates
      Study assistant with sources
      Answer library
      Curiosity articles
    Practise
      Focus timer
      Quizzes from your own notes
      Labs and guides
      Mind maps and flashcards
      Private PDFs
      Career tasks
    Together
      Communities and chat
      Private messages
      Video rooms for six
      Report and block
    You
      Goals and streaks
      Notifications
      Download your data
      Delete your account
```

Visitors can look around without an account, and need one to open a lesson or join a group. LearnMate works on phones and with a keyboard. It can be installed, and pages you have opened also open offline.

<table>
<tr>
<td width="50%"><img src="docs/images/courses.webp" alt="The courses screen, with courses shown as exercise books"></td>
<td width="50%"><img src="docs/images/today.webp" alt="The Today screen, with a question box, a to-do list, courses, and study time this week"></td>
</tr>
<tr>
<td align="center">Courses</td>
<td align="center">Today</td>
</tr>
</table>

## A learner’s journey

```mermaid
flowchart TD
  start([Something is confusing]) --> open[Open LearnMate]
  open --> look{Have an account?}
  look -->|Not yet| browse[Browse courses, answers,<br>labs and quizzes]
  browse --> keep{Want to save work<br>or ask a question?}
  keep -->|No| browse
  keep -->|Yes| signup[Create a free account<br>and state your age group]
  look -->|Yes| today[Today: goals, streak<br>and what is next]
  signup --> today
  today --> ask[Ask the study assistant]
  today --> own[Add a PDF of your notes]
  today --> people[Join people of your age group]
  ask --> check[Read the answer<br>and open its sources]
  own --> make[Make a quiz, mind map<br>or flashcards]
  people --> room[Chat, or study together<br>in a video room]
  check --> practise[Practise until it sticks]
  make --> practise
  room --> practise
  practise --> again{Clear now?}
  again -->|Not yet| ask
  again -->|Yes| goal([Tick off the goal])
  goal --> today
```

## Run it

You need Python 3.11 or newer and Node.js 22 or newer.

```sh
git clone https://github.com/hironbiswas57-droid/LEARNINGBUDDY.git
cd LEARNINGBUDDY
pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
python -m learnmate
```

Open <http://127.0.0.1:8000/>. In development there is a sample account: `demo@learnmate.ai` with the password `LearnMate123!`.

Without an AI provider, the study assistant gives sample answers marked as unverified. To connect one, copy `.env.example` to `.env` and fill in the AI settings.

<details>
<summary>With Docker</summary>

```sh
docker build -t learnmate .
docker run --rm -p 10000:10000 -e JWT_SECRET='a-long-random-secret' -v learnmate-data:/app/data learnmate
```

Open <http://127.0.0.1:10000/>.

</details>

<details>
<summary>On Windows, without any tools</summary>

The Windows app works offline and keeps its data on your computer. If a version has been published, its installer is on the [releases page](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/releases). The installer is not signed, so Windows may show a warning.

</details>

## Architecture

One Python server answers everything. SQLite makes it fast, and a copy in Firestore makes it safe to restart. All of it fits free plans.

```mermaid
flowchart TB
  subgraph people[People]
    web[Browser or installed app]
    win[Windows app, offline]
  end

  subgraph vercel[Vercel]
    static[Pages and built workspace]
  end

  subgraph render[Render: one free server]
    gateway[Gateway<br>limits, security headers, timing]
    routers[Routers<br>check input and sign-in]
    services[Services<br>the rules]
    policy[Policy<br>who can see whom]
    sqlite[(SQLite<br>answers every request)]
    copier[Copier<br>every 2 seconds]
    outbox[Outbox<br>retries deliveries]
  end

  subgraph outside[Outside services]
    firestore[(Firestore<br>lasting copy)]
    ai[Cloudflare Workers AI]
    wiki[Wikipedia]
    optional[Optional: email, Slack,<br>Airtable, Tally, Vapi]
  end

  web --> static
  web --> gateway
  static -->|passes on /api| gateway
  gateway --> routers --> services
  services --> policy
  services --> sqlite
  sqlite --> copier --> firestore
  services --> ai
  services --> wiki
  services --> outbox --> optional
  web <-->|video calls go directly| friend[Another browser]
  win --- own[Its own copy of the server<br>and SQLite, no cloud]
```

| Part | Made with |
|---|---|
| Workspace | React 19, TypeScript, React Router, TanStack Query, Vite |
| Server | Python, FastAPI, Uvicorn, Pydantic |
| Data | SQLite with full-text search, copied to Firestore |
| Live updates and calls | Server-sent events, WebRTC |
| Checks | unittest, Vitest, Playwright, axe, Ruff, ESLint |

[The architecture guide](docs/architecture.md) explains each choice and what it costs.

## How it works

### Asking a question

Every answer goes through a second check before it counts as an answer.

```mermaid
sequenceDiagram
  autonumber
  actor L as Learner
  participant W as Workspace
  participant S as Server
  participant K as Study library
  participant A as AI provider

  L->>W: Why does ice float?
  W->>S: Question
  S->>S: Safety check and daily allowance
  alt Someone may be in danger
    S-->>W: Fixed message with real help, no AI
  else Ordinary question
    S->>K: Find sources that really match
    K-->>S: Excerpts, or nothing
    opt Nothing found
      S->>S: Try Wikipedia with the key words only
    end
    S->>A: Write a draft from these sources
    A-->>S: Draft
    Note over W,S: Adults see the draft, marked as unchecked.<br/>Teens wait for the finished answer.
    S->>S: Remove citations that do not hold up
    S->>A: Review the draft
    alt Approved
      A-->>S: Yes
    else Rejected
      S->>A: Rewrite once, then review again
      A-->>S: Approved, or the answer is withheld
    end
    S->>S: Save question and answer together
    S-->>W: Answer, sources, and how it was checked
  end
  W-->>L: Read it, open the sources, ask on
```

If the review itself is down, the answer appears as an unverified draft. [How answers are made and measured](docs/ai-quality.md) has the scores.

### Signing in and staying signed in

Scripts on the page can never read the long-lived token.

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant S as Server

  B->>S: Email and password
  S-->>B: Access token, for 20 minutes, kept in memory
  S-->>B: Refresh token, in a cookie scripts cannot read
  B->>S: Requests with the access token
  S-->>B: Data
  Note over B,S: 20 minutes later, or after a reload
  B->>S: Refresh, with the cookie and our own header
  S->>S: Swap the refresh token for a new one
  S-->>B: New access token and new cookie
  opt An old refresh token turns up later
    S->>S: Someone has a copy, so end the session
    S-->>B: Sign in again
  end
```

### Meeting in a study room

The server introduces people to each other. Sound and pictures never pass through it.

```mermaid
sequenceDiagram
  autonumber
  actor H as Host
  participant S as Server
  actor G as Guest

  H->>S: Plan a room and share its link
  G->>S: Ask to join
  S->>S: Same age group? Not blocked? Space left?
  S-->>H: Someone is waiting
  H->>S: Let them in
  S-->>G: You can come in
  G->>S: Enter
  G->>S: Call setup for the host
  S-->>H: Pass it on
  H->>S: Reply
  S-->>G: Pass it on
  H-->>G: Sound, picture and shared screen, directly
  G-->>H: Sound, picture and shared screen, directly
  opt Everyone who attended agrees
    G->>S: Save a transcript
  end
  H->>S: End the room
  S-->>G: The room has ended. Your notes are kept
```

A room moves through these states:

```mermaid
stateDiagram-v2
  [*] --> Scheduled: someone plans it
  Scheduled --> Live: the first person enters
  Live --> Completed: the host ends it
  Live --> Completed: empty for 15 minutes
  Scheduled --> Completed: the host cancels it
  Scheduled --> Completed: nobody comes for 24 hours
  Completed --> [*]
```

## Data

The main records and how they belong together. There are more tables than these, all in [`learnmate/migrations`](learnmate/migrations).

**Learning**

```mermaid
erDiagram
  direction LR
  USERS ||--o{ COURSE_ENROLLMENTS : starts
  COURSES ||--o{ COURSE_ENROLLMENTS : has
  COURSES ||--o{ LESSONS : contains
  USERS ||--o{ AI_CONVERSATIONS : owns
  AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
  USERS ||--o{ LEARNING_DOCUMENTS : uploads
  USERS ||--o{ LEARNING_GOALS : sets
  USERS ||--o{ QUIZ_ATTEMPTS : takes
  ASSESSMENTS ||--o{ QUIZ_ATTEMPTS : records
  ASSESSMENTS ||--o{ QUESTIONS : contains
```

**People**

```mermaid
erDiagram
  direction LR
  USERS ||--o{ SESSIONS : "signs in with"
  USERS ||--o{ COMMUNITY_MEMBERSHIPS : joins
  COMMUNITIES ||--o{ COMMUNITY_MEMBERSHIPS : has
  COMMUNITIES ||--o{ DISCUSSIONS : holds
  DISCUSSIONS ||--o{ COMMUNITY_POST_COMMENTS : gets
  COMMUNITIES ||--o{ COMMUNITY_CHAT_MESSAGES : holds
  USERS ||--o{ LIVE_SESSIONS : hosts
  LIVE_SESSIONS ||--o{ SESSION_PARTICIPANTS : admits
  USERS ||--o{ MODERATION_REPORTS : makes
  USERS ||--o{ USER_BLOCKS : makes
```

### Why a restart loses nothing

The free server’s disk is cleared on every restart, so a new server first loads the copy. This needs `FIRESTORE_CREDENTIALS`. **Without it, every account is lost whenever the server restarts.**

```mermaid
sequenceDiagram
  autonumber
  actor P as People
  participant O as Old server
  participant F as Firestore
  participant N as New server

  P->>O: Save something
  O->>O: Write to SQLite at once
  loop Every 2 seconds, if anything changed
    O->>F: Add the changed rows to the log
  end
  Note over N: A new version starts
  N->>F: I would like to take over
  F-->>O: Someone is waiting
  O->>F: Last changes, then hand over
  P->>O: Save something
  O-->>P: LearnMate is updating, try again in a moment
  N->>F: Load the last snapshot and the log
  N-->>P: Ready
```

[Data storage](docs/data-model.md) covers setup, backups, restore, and limits.

## Safety

Teens and adults never see or contact each other, based on the age each person states. Anything people share can be reported, and anyone can be blocked.

```mermaid
flowchart TD
  see[Someone sees a problem] --> report[Report it]
  report --> kind{What is it about?}
  kind -->|Threats, self-harm, sexual content<br>or a young person’s safety| hide[Hidden at once<br>and first in the queue]
  kind -->|Anything else| stay[Stays visible]
  stay -->|Three people report it| wait[Hidden until reviewed]
  stay --> queue
  hide --> queue[Safety desk]
  wait --> queue
  queue --> decide{A moderator decides}
  decide -->|Fine| dismiss[Dismiss: it comes back]
  decide -->|Breaks the rules| remove[Hide it and tell the author]
  decide -->|First time, not serious| warn[Send a warning]
  decide -->|Serious or repeated| suspend[Pause community access<br>Learning tools stay]
  dismiss --> log[(Decision log)]
  remove --> log
  warn --> log
  suspend --> log
```

See the [moderation guide](docs/moderation.md), [what data is kept and for how long](docs/privacy.md), and [how to report a security problem](SECURITY.md).

## Put it online for free

1. In Render, choose **New → Blueprint** and pick this repository. [`render.yaml`](render.yaml) sets up one free web service that serves everything.
2. Create a free Firebase project and set `FIRESTORE_CREDENTIALS`. [Here is how](docs/data-model.md#set-up).
3. Set `LEARNMATE_BOOTSTRAP_ADMIN_EMAIL` and `LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD` to create the first admin.
4. Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` for the study assistant.

[Running LearnMate](docs/operations.md) explains every setting. [TODO.md](TODO.md) lists what is still open for the live site.

## Releases

```mermaid
flowchart TB
  pr[Pull request] --> t1[Python tests<br>and Firestore emulator]
  pr --> t2[Types, unit tests<br>and page size]
  pr --> t3[Browser tests<br>and accessibility]
  pr --> t4[Container starts<br>and passes a smoke test]
  t1 & t2 & t3 & t4 --> main[All pass: merge to main]
  main --> again[Same checks again]
  main --> pages[Vercel publishes the pages]
  again --> deploy[Render deploys<br>and takes over the data]
  deploy --> smoke{Smoke test<br>on the live site}
  smoke -->|Works| done([Done])
  smoke -->|Broken| issue[An issue opens]
  issue --> back[Roll back in Render]
```

The live site is also tested every six hours. Pushing a tag such as `v1.2.0` builds and publishes the Windows app.

## Tests

```sh
pip install -r requirements-dev.txt
python -m unittest discover -s tests -t .    # server
npm run check --prefix frontend              # types and lint
npm test --prefix frontend                   # unit tests
npm run e2e --prefix frontend                # a real browser against a real server
python -m tools.loadtest                     # 200 simulated learners
```

Every screen is checked for accessibility on a desktop and a phone size. [Contributing](CONTRIBUTING.md) explains what else to run after each kind of change.

## Project layout

```text
index.html            Start page
assets/               Fonts, icons, timer scenes, and start page styles
frontend/             The workspace
  src/app/            Addresses, page frame, and the signed-in person
  src/features/       One file for each screen or group of screens
  src/components/     Shared parts
  src/api/            Every request, typed from the server
learnmate/            The server
  api/                Gateway, security headers, pages, and routers
  services/           The rules
  migrations/         Numbered database changes
  replica.py          The copy in Firestore
static/               Reference pages and the service worker
data/                 Study library sources
desktop/              Windows app
tools/                Smoke test, load test, and importers
tests/                Server tests and answer scores
docs/                 Guides and research
```

## Limits

- Ages are stated by each person and not checked.
- Uploaded files are checked for type and size, but not for viruses.
- Free plans allow about 40 new AI answers a day for everyone together.
- Only one server can run at a time. We estimate it can serve about 70 active people at once.
- Some school and office networks block video calls unless a TURN server is set up.
- Parent accounts, classes for teachers, tutor booking, and payments do not exist.

## More to read

| Topic | Guide |
|---|---|
| How the parts fit together | [Architecture](docs/architecture.md) |
| Releases, rollback, monitoring, capacity | [Running LearnMate](docs/operations.md) |
| Storage, backups, restore | [Data storage](docs/data-model.md) |
| Answers and their scores | [Study assistant](docs/ai-quality.md), [maths sources](docs/math-retrieval.md), [teaching guide](docs/stem-teaching-guide.md) |
| Looking after communities | [Moderation](docs/moderation.md) |
| Personal data | [Privacy and retention](docs/privacy.md) |
| Why LearnMate exists | [Problem, personas, and journeys](docs/research/problem-and-personas.md) |

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Please use **New issue → Fork permission request** before forking. GitHub cannot hold a fork for approval, so the owner is only told after one is made.

See the [licence](LICENSE) for what you may do with the code.
