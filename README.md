# LearnMate AI

LearnMate pairs its existing illustrated landing page with a React learning workspace and a Python API. The workspace brings together structured answers, curiosity discovery, study groups, guided practice, PDFs, quizzes, and five active-study views.

## The problem we are solving

### Detailed problem statement

College students preparing for semester or annual assessments often have to move among textbooks, PDFs, and class notes while keeping up with ongoing classes. The challenge is not syllabus length alone. Learners may have difficulty finding what they need, deciding what deserves attention, revising ideas coherently, and seeing how a concept applies outside an exam or textbook. When these tasks compete for time, students can experience a gap between book-based learning and the practical questions, decisions, and problems they encounter in everyday life. LearnMate treats this as a focused design opportunity: understand one student group in one recurring study situation before deciding what support would help.

The project is also concerned with relevance in a changing world. Students need opportunities to connect subject knowledge to familiar examples, experiments, current problems, and possible future skills. A definition or formula can feel remote when learners cannot see what it explains, where it is useful, or how it relates to another subject. Those connections should be selected carefully: begin with the subject that best explains the question, then add a supporting perspective only when it makes the idea clearer. Cross-subject references should make understanding more intuitive, not add technical detail for its own sake.

Attention and active thinking are further design considerations. The project’s starting hypothesis is that a stream of short, low-effort content—including AI-generated material that supplies answers without inviting thought—can make sustained academic engagement harder. Treat this as a hypothesis, not a finding about every student. The opportunity is to use technology in ways that ask learners to predict, brainstorm, test, explain, and reflect. AI should help make a topic approachable, provide a useful next step, or connect a learner to relevant material; it should not silently replace the learner’s reasoning or present uncertain information as established fact.

The available assignment material frames a narrow research starting point: college students managing study preparation around upcoming assessments while moving among books, PDFs, and notes. It also calls for direct observation, at least two participant interviews with permission, three evidence-based observations, and two short exact participant quotes. The video’s opening narration is research framing, not a participant statement; visual setups alone do not establish what interviewees said, did, or consented to. Therefore, the assignment evidence must be transcribed and checked before any specific difficulty, quote, or pattern is described as a finding. With a small interview sample, any emerging pattern remains preliminary and should not be generalized to all learners.

The problem statement should remain solution-neutral: **College students preparing for upcoming assessments need a manageable way to locate, organize, and make sense of their study materials during ongoing classes, because fragmented preparation can make it harder to revise with confidence and connect concepts to their use beyond the exam.** This wording is a research hypothesis until participant evidence verifies the need and its consequences. A guiding question is: **How might we help these students make assessment preparation clearer and more connected to real use, while preserving their time, attention, and ownership of the learning process?**

LearnMate’s product direction explores possible responses through short timed brainstorming, hands-on problem-based labs, interactive graphs and diagrams, quick quizzes, small achievement badges, supportive streaks, and live or offline group sessions. These are concept directions to investigate, not assumptions that one app or feature will solve the problem. Early concepts should be meaningfully different, sketched simply, and compared against what participants actually need. The goal is practical, engaging learning that strengthens a student’s ability to think and apply ideas—not more content for its own sake.


## Research collection

Explore the [interactive research atlas](docs/research/index.html) for the survey snapshot, anonymized persona synthesis, Assignment 1 themes, Assignment 2 interview guide, interactive problem mind map, proposed AI system design, empathy map, and ecosystem iceberg. The pack labels survey findings, participant-reported themes, and design hypotheses separately. It excludes raw persona PDFs and unverified quotations; four new Assignment 2 interview records were planned but were not present in the supplied materials. See [research evidence and privacy notes](docs/research/README.md).

### Survey and research assets

**Survey snapshot (46 responses)**

![LearnMate survey results: respondent mix, reported study-answer issues, and learning-tool feedback](docs/research/assets/survey-results.png)

[Open the original survey charts PDF](docs/research/assets/survey-charts-source.pdf) · [View the structured research data (JSON)](data/research-data.json) · [Read evidence and privacy notes](docs/research/README.md)

**Original team research boards**

<a href="docs/research/assets/source-problem-mind-map.webp"><img src="docs/research/assets/source-problem-mind-map.webp" width="48%" alt="Problem mind map: study friction and learning needs"></a>
<a href="docs/research/assets/source-system-design.webp"><img src="docs/research/assets/source-system-design.webp" width="48%" alt="LearnMate system design board"></a>
<a href="docs/research/assets/source-ecosystem-board.webp"><img src="docs/research/assets/source-ecosystem-board.webp" width="70%" alt="LearnMate ecosystem iceberg board"></a>

Select a board image to open it at full size. The [interactive research atlas](docs/research/index.html) includes interactive versions of the mind map, system design, anonymized empathy map, persona summaries, and ecosystem iceberg.

## LearnMate user journey and quick guide

[Open the editable flowchart in Figma FigJam](https://www.figma.com/board/8mAGUAPjo35mPszQVlaKPL). The flow below is also rendered here in the README for a quick overview.

1. **Start on the landing page.** Choose **Continue as guest** to explore public features, or create an account/sign in to save learning and use personal workspace features.
2. **Explore as a guest.** Browse curated answers, Curiosity articles, guides, labs, quizzes, and listed sessions. Sign in when prompted to save work or enter a restricted space.
3. **Choose a study goal in the learner workspace.** Ask the AI Study Buddy, then review its structured explanation and source links. Continue with a quiz, lab, or visual study tool, and save notes or progress.
4. **Use your study material.** In the PDF Vault, add a study PDF, review extracted notes, then build study views from that material.
5. **Learn with others.** Open a community or live session, check the account and age requirements, and join when eligible. Take notes and return to your learning workspace afterward.

```mermaid
flowchart LR
    start(["Open LearnMate"]) --> landing["Landing page"]
    landing --> entry{"Choose an entry path"}
    entry -->|"Explore first"| guest["Continue as guest"]
    entry -->|"Save learning"| signin["Create account or sign in"]
    guest --> guestSpace["Guest workspace"]
    guestSpace --> browse["Browse public features"]
    browse --> public["Answers, Curiosity, guides, labs, quizzes, sessions"]
    public --> access{"Need saved work or restricted access?"}
    access -->|"Keep browsing"| browse
    access -->|"Yes"| signin
    signin --> learner["Learner workspace"]
    learner --> goal{"Choose a study goal"}
    goal --> buddy["Ask the AI Study Buddy"]
    buddy --> answer["Review structured answer and sources"]
    answer --> practice["Try a quiz, lab, or visual tool"]
    practice --> progress["Save notes and progress"]
    progress --> learner
    goal --> vault["Open the PDF Vault"]
    vault --> upload["Add a study PDF"]
    upload --> views["Review extracted notes and study views"]
    views --> progress
    goal --> community["Open a community or live session"]
    community --> accessCheck{"Account and age eligible?"}
    accessCheck -->|"Yes"| join["Join discussion or session"]
    accessCheck -->|"Sign in needed"| signin
    accessCheck -->|"Not eligible"| browse
    join --> notes["Take notes and revisit learning"]
    notes --> learner
```

## Persona storyboards and the LearnMate idea flow

[Open the interactive FigJam board](https://www.figma.com/board/8mAGUAPjo35mPszQVlaKPL) to pan, zoom, and explore the editable diagrams. The persona stories below are illustrative paths based on four anonymized, team-prepared persona syntheses. They are not new interview findings, direct observations, or proven product outcomes.

### Persona identity cards

- **🙂 P1 · Catch-up and reliability seeker:** wants dependable explanations, a way to recover or organize missed notes, and a simple study flow.
- **🤔 P2 · Concept-first learner:** wants to understand a concept before attempting coursework, with clear steps that support their own reasoning.
- **🧐 P3 · Study and skill builder:** wants concise notes, faster discovery of relevant material, and fewer switches between study tools.
- **😊 P4 · Structure and peer-learning seeker:** wants reminders, group study, visible progress, and affordable access to helpful tools.

The emoji faces are symbolic profile markers, not participant likenesses or measured emotions. These profiles summarize the supplied persona documents; they are not the four planned new interviews.

### How each persona could use LearnMate

```mermaid
flowchart TB
    subgraph p1["P1 | Catch-up and reliability seeker"]
        direction LR
        p1Moment["Missed class; catching up"] --> p1Friction["Notes feel incomplete"] --> p1Features["Curated answers and PDF Vault"] --> p1Action["Organize notes; check sources"] --> p1Support["Designed support: study continuity"]
    end
    subgraph p2["P2 | Concept-first learner"]
        direction LR
        p2Moment["Mechanics coursework"] --> p2Friction["Dense answers; copying concern"] --> p2Features["AI Buddy structured answer"] --> p2Action["Try a quiz or guided lab"] --> p2Support["Designed support: concept understanding"]
    end
    subgraph p3["P3 | Study and skill builder"]
        direction LR
        p3Moment["Heavy workload; many materials"] --> p3Friction["Slow search; tool switching"] --> p3Features["PDF Vault and study views"] --> p3Action["Summarize; recall; practise"] --> p3Support["Designed support: manageable revision"]
    end
    subgraph p4["P4 | Structure and peer-learning seeker"]
        direction LR
        p4Moment["Competing tasks and goals"] --> p4Friction["Needs reminders and connection"] --> p4Features["Daily goals, communities, sessions"] --> p4Action["Plan; discuss; revisit"] --> p4Support["Designed support: steady participation"]
    end
```

### How the research ideas map to app features

This flow brings together the original problem mind map, system-design board, ecosystem board, and the team's learning directions. It marks the intended learner support; impact still needs to be tested with learners.

```mermaid
flowchart LR
    gap["Fragmented study; concepts feel distant from real use"] --> goal["LearnMate: relevant, active, learner-led learning"]
    goal --> understand["Understand"]
    goal --> organize["Organize"]
    goal --> apply["Apply"]
    goal --> collaborate["Collaborate"]
    goal --> continue["Continue"]
    understand --> answer["AI Study Buddy and curated answer library"]
    answer --> clarity["Structured explanations; visible sources and review status"]
    organize --> vault["PDF Vault and visual study tools"]
    vault --> revisit["Turn personal material into notes and recall views"]
    apply --> practice["Guided labs, quizzes, and interactive visuals"]
    practice --> test["Try a concept; observe and explain"]
    collaborate --> peers["Communities and live study sessions"]
    peers --> exchange["Discuss ideas and compare approaches"]
    continue --> rhythm["Daily goals and progress tracking"]
    rhythm --> smallSteps["Choose a manageable next study step"]
    clarity --> reflect["Reflect and choose what to revisit"]
    revisit --> reflect
    test --> reflect
    exchange --> reflect
    smallSteps --> reflect
    reflect --> feedback["Optional feedback for curator review"]
    feedback --> human["Human review can refine shared resources"]
    human -.-> goal
```

Feedback is routed for curator review; it does not automatically retrain the AI model. Badges, streaks, and some timed-activity ideas remain product directions to validate, not guaranteed app outcomes.

## Open the app

- **Live prototype:** [learnmate-ai-fullstack.onrender.com](https://learnmate-ai-fullstack.onrender.com/)
- **Public landing page:** `/`
- **Learner workspace:** `/workspace`
- **API reference:** `/docs`
- **Health check:** `/api/v1/health`
- **Science library:** 710 chemistry and 615 physics records are available to the AI tutor, assessments, resource library, and academic concept-map generator. They remain labeled unverified until reviewed. The supplied biology file is retained in the import status as needing normalization and is not used as a factual source.

The public landing page at `/` is retained. The React workspace and Python API are served from the same Render web service.

## Features

### Public landing experience

- Responsive illustrated LearnMate homepage with pointer and scroll motion, reduced-motion support, learning subject showcases, communities, Skill Studio, Idea Lab, and a front-end buddy preview.
- Existing community join controls, practice progress, thought wall, and the original landing-page chat remain browser-side demonstrations.
- Sign-in and account-creation links open the connected workspace without removing the landing experience.

### Connected learner workspace

- The workspace opens in guest mode. Visitors can browse public articles, curated answers, guides/labs, public quizzes, session listings, and feature previews; sign-in is requested when saving personal work or joining age-gated spaces.
- Learner registration and sign-in with access and rotating refresh tokens.
- Personalized learner overview, course catalog, enrollment, lessons, and saved lesson progress.
- Daily goals, focus sessions, weekly activity summary, profile, and AI study buddy.
- Curiosity articles, saved/read events, recommendation preferences, question history and solution decks, teen-only room messages, and message reports stored in SQLite.
- A dedicated Curiosity tab in the signed-in workspace, with a research shelf, saved question history, solution deck, and teen study-circle chat connected to the API and SQLite records.
- Teen room posts, reports, contact-detail holds, and opt-in learner-scoped topic suggestions use the same backend; conversation content is not used to train a shared model.
- Local mock tutor works without API credentials. Answers are marked **unverified** unless a configured reviewer approves them.
- Curated Answer Library with standard solution sections, evidence links, visible review labels, and per-learner helpful/review signals.
- Subject strategy guides, safe guided experiments with saved learner observations, age-eligible communities and discussions, and study-session listings with attendance records.
- Private PDF Vault with text extraction through `pypdf`, stored response notes, and recurring-keyword insights. PDF uploads are limited to 8 MB and 250 pages.
- Five interactive study views: mind maps, flashcards, summary notes, knowledge graphs, and a focus helper. Learner-provided material is transformed in the browser and saved as an unverified artifact.
- Seeded assessments, plus quizzes made from a learner's own notes. Every question is tied to a line in the notes. See [how answers and quizzes are made and measured](docs/ai-quality.md).

Live sessions now include small browser WebRTC rooms, host accept/decline controls, single-host and multi-host layouts, private session notes, and consent-gated transcript capture. Peer connections use browser signaling over authenticated Python APIs and STUN by default; set TURN credentials in production for users behind restrictive networks. This direct peer-to-peer prototype is capped at six participants and is not an SFU-scale conferencing service. Teacher/tutor discovery, booking, payments, and real-time community sockets remain future work. See [docs/architecture.md](docs/architecture.md) for details and boundaries.

## Run locally

Python 3.11 or newer runs the API. Node.js/npm are needed only to rebuild the React frontend bundle.

```sh
pip install -r requirements.txt
python -m learnmate
```

The committed workspace bundle is already served at `/workspace`. To edit the React frontend and rebuild its same-origin bundle:

```sh
npm ci --prefix frontend
npm run build --prefix frontend
```

The build writes to `static/react-build/`; include the generated files when deploying frontend changes.

Open <http://127.0.0.1:8000/>. Use `/workspace` for the account-based dashboard. In development, the seeded sample learner is:

- Email: `demo@learnmate.ai`
- Password: `LearnMate123!`

This sample account is only seeded in development. Register a learner account to use the production deployment.

### Tests

```sh
pip install -r requirements-dev.txt
python -m unittest discover -s tests
ruff check learnmate tests desktop
```

`tests/contract/routes.json` records the status, response shape, and sign-in rule of every route. After an intended API change, update it with `UPDATE_CONTRACT=1 python -m unittest tests.test_contract` and review the difference.

Dependencies are locked. Edit the `requirements*.in` files, then run `sh scripts/lock.sh`.

## Deploy the full-stack version to Render

The root [`render.yaml`](render.yaml) defines a Docker **Web Service** that serves the landing page, the React workspace, and the Python API from one origin. Use **New → Blueprint** in Render and select this repository. Review the proposed service settings, then apply the Blueprint.

Do not deploy this repository as a Render Static Site for the full app. The landing page at `/` is static, while `/workspace` and `/api/v1` are served by the Python application. A static-only service cannot run those routes.

### Build and deploy pipeline

- GitHub Actions runs on pull requests to `main`, pushes to `main`, and manual workflow dispatch.
- CI installs Python and Node dependencies, builds the React workspace, runs the Python test suite, and builds the Docker image.
- Render is configured with `autoDeployTrigger: checksPass`. After a change is merged or pushed to `main`, Render deploys the same Dockerfile only after repository checks pass.
- The Dockerfile uses Node 22 to compile `frontend/` into `static/react-build/`, then packages that output with the Python app. This keeps the deployed workspace bundle in sync with frontend source changes.
- The Docker build is the Render build command; the image starts with `python -m learnmate`. The Blueprint sets the health check to `/api/v1/health/ready`.

You can also create a Web Service manually by choosing the **Docker** runtime, the repository root as its context, and `./Dockerfile` as its Dockerfile. Use `/api/v1/health/ready` as the health check. Render uses the Dockerfile's `CMD`; no separate Python build or start command is needed.

After deployment, the public landing page is `/` and the workspace is `/workspace`. Check `/api/v1/health` for the API.

Render's free plan clears the disk on every restart. **Set `FIRESTORE_CREDENTIALS` before collecting real learner data.** The app then keeps a durable copy of accounts, study data, and files on the free Firebase plan, and restores it when it starts. [Data storage](docs/data-model.md) explains the setup, limits, and backups. Without this setting, data is lost on every restart.

### Moderation

Set `LEARNMATE_BOOTSTRAP_ADMIN_EMAIL` and `LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD` (at least 12 characters) before the first start. The app creates that admin once and never promotes an existing account. Admins and moderators see a **Safety desk** in the workspace, where they review reports and read the decision log. Admins can also make a confirmed adult account a moderator there.

Teen and adult accounts are kept apart in communities, messages, and live rooms, based on the age group each person states. Ages are not verified. Without `FIRESTORE_CREDENTIALS`, reports and decisions are lost on restart.

Outside development the app refuses to start with the default `JWT_SECRET`. Set `TRUSTED_PROXIES` when the app runs behind a proxy, so rate limits use the visitor's own address.

### Accounts and email

People can change their password, export their data, and delete their account through the API. Deleting an account also deletes its files. Safety reports are kept without a link to the person who left. The workspace screens for these actions are planned in [issue #54](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/issues/54).

Password reset by email stays off until `PUBLIC_URL`, `SMTP_HOST`, and `SMTP_FROM` are set. Slack and Airtable messages are queued and retried in the background.

`/api/v1/health/live` shows that the app is running. `/api/v1/health/ready` also checks the database.

## Optional tutor and reviewer configuration

The K–12 mathematics examples are indexed as unverified reference passages for topic-focused retrieval. See [mathematics retrieval and provider setup](docs/math-retrieval.md) for the import, review behavior, and Render configuration.

The [STEM teaching guide](docs/stem-teaching-guide.md) uses structural patterns from the tutoring examples and recurring answer feedback to tailor explanations.

For Cloudflare Workers AI, set `LLM_PROVIDER=cloudflare`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and `LLM_MODEL` in the deployment environment. `REVIEWER_MODEL` can select a separate reviewer and defaults to `LLM_MODEL`. Other OpenAI-compatible providers remain supported through `LLM_BASE_URL` and `LLM_API_KEY`. Unreviewed reference material remains labeled unverified. [AI limits and failures](docs/ai-quality.md#limits-and-failures) explains the daily allowance, time limit, and fallback model.

Curiosity questions and generated replies are retained in the learner's account. When an external compatible model is configured, the question is sent to that provider to generate a response. Reading and answer-feedback suggestions are off by default and can be enabled in the Curiosity section; the resulting topic summaries use only that learner's own article activity and do not update model weights or train a shared model. Curiosity rooms are restricted to teen accounts and posts are visible to signed-in teens. Avoid sharing identifying or sensitive information.

## Project structure

```text
LEARNINGBUDDY/
├── index.html                 Existing public landing page
├── assets/                    Optimized artwork used by the landing page
├── learnmate/                 Python API, security, database, and services
├── frontend/                  React + Tailwind source and Vite build
├── static/
│   ├── index.html             React workspace entry served at /workspace
│   └── react-build/           Same-origin deployable JS/CSS bundle
├── docs/                      Architecture and delivery roadmap
├── tests/                     Supplied backend test suite
├── Dockerfile
├── .env.example
└── render.yaml
```

## Prototype boundaries

Authentication, learner records, course progress, curation feedback, lab notes, PDFs/responses, generated artifacts, quiz attempts, community posts, tutor conversations, and Curiosity use the Python API. The landing page remains intact; its showcase interactions remain browser-side demonstrations. The service is a single-node MVP using SQLite and in-memory rate limiting. Hosted data needs `FIRESTORE_CREDENTIALS` to survive a restart; see [Data storage](docs/data-model.md). The full set of production requirements and incomplete boundaries are documented in `docs/architecture.md`.

### Repository forks and fork owners

GitHub currently reports **3 public forks** of LearnMate (checked 2026-12-10). The owners and names of those fork repositories are shown in GitHub’s live [fork list](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/forks). That page stays current as people create or remove forks; a fixed list copied into this README could quickly become outdated. Forking is separate from contributing changes upstream: proposed changes can be sent to this repository through a pull request.


## Fork permission requests

Use GitHub's **New issue → Fork permission request** form to ask the owner before forking. The form assigns the request to the repository owner, so GitHub sends its normal assignment notification (email delivery follows the owner's GitHub notification settings).

GitHub does not provide a workflow hook that can pause a fork attempt and request approval first. The `.github/workflows/fork-owner-notification.yml` workflow logs an issue assigned to the owner **after** a fork has been created; it is an audit alert, not pre-approval. To block forks entirely, the owner must turn off **Settings → General → Features → Allow forking**. GitHub applies that setting to everyone; it cannot selectively allow only approved contributors or collaborators to fork. Collaborators with write access can work on branches in the source repository instead.

## Docker

The supplied Dockerfile runs the same combined frontend and API:

```sh
docker build -t learnmate-ai .
docker run --rm -p 8000:8000 -e HOST=0.0.0.0 -e LEARNMATE_ENV=production -e JWT_SECRET='replace-with-a-long-random-secret' -v learnmate-data:/app/data learnmate-ai
```
