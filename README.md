# LearnMate AI

LearnMate pairs its existing illustrated landing page with a React learning workspace and a Python API. The workspace brings together structured answers, curiosity discovery, study groups, guided practice, PDFs, quizzes, and five active-study views.

## The problem we are solving

Many students struggle to connect what they learn in books with how it works and matters in real life. The challenge is not simply the length of a syllabus; it is whether what students learn feels relevant in a fast-changing world. Sustained attention is also harder to protect when learners are surrounded by constant, low-effort content—including AI-generated material that can replace a student’s own thinking instead of strengthening it.

AI can be part of the solution when it is used practically. LearnMate aims to turn concepts into clear explanations, relatable examples, interactive visuals, experiments, and guided practice—helping students connect classroom ideas to the world around them and use AI as a tool for thinking, not a substitute for it.

## Our solution approach

LearnMate makes learning active, social, and connected to everyday life:

1. **Timed idea sprints:** turn theory into short, energetic brainstorming tasks that invite learners to generate and compare ideas.
2. **Problem-based lab sessions:** give learners a practical challenge, then let them predict, experiment, build or solve by hand, observe what happens, and explain their results.
3. **Interactive visuals:** use explorable graphs, diagrams, concept maps, and presentation boards to make relationships easier to see.
4. **Short quiz sessions:** offer quick checks for understanding, with feedback that helps learners see what to revisit.
5. **Small-win recognition:** award badges and milestones for meaningful steps such as finishing an activity, explaining an idea, or helping a peer.
6. **Learning streaks:** encourage steady practice over time while keeping progress supportive rather than punitive.
7. **Live and in-person learning:** support hosted online sessions and collaborative offline meetups where learners can discuss, practise, and work through real problems together.

These are the product direction: some building blocks, including quizzes, practical labs, visual study tools, communities, and live-session workflows, are already represented in the app; richer timed activities, achievement systems, and in-person session coordination can be developed around them.

<p align="center">
  <a href="https://learnmate-ai-fullstack.onrender.com/">
    <img src="assets/learnmate-qr.png" width="190" alt="Scan to open LearnMate">
  </a><br>
  <strong>Scan to explore LearnMate</strong>
</p>

## Open the app

- **Live prototype:** [learnmate-ai-fullstack.onrender.com](https://learnmate-ai-fullstack.onrender.com/)
- **Public landing page:** `/`
- **Learner workspace:** `/workspace`
- **API reference:** `/docs`
- **Health check:** `/api/v1/health`
- **Science library:** 710 chemistry and 615 physics records are available to the AI tutor, assessments, resource library, and academic concept-map generator. They remain labeled unverified until reviewed. The supplied biology file is retained in the import status as needing normalization and is not used as a factual source.

The public landing page at `/` is retained. The React workspace and Python API are served from the same Render web service. Opening either page makes the browser request the API health endpoint; on Render’s free plan, the first request also wakes the shared sleeping service and can take a short while.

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
- The Curiosity “Untangle it” box uses `POST /api/v1/curiosity/untangle`, separate from the general tutor endpoint. It returns a focused solution deck and reading links, and it can carry only clear short follow-ups forward.
- Teen room posts, reports, contact-detail holds, and opt-in learner-scoped topic suggestions use the same backend; conversation content is not used to train a shared model.
- The tutor retrieves relevant entries from the science library and presents explanations as a short answer with vivid bullets, steps, and a takeaway. Answers are marked **unverified** unless a configured reviewer approves them. Page visits do not train the model; this avoids silently using guest traffic or private learner data as training material.
- Cross-subject intent planning ranks a primary significance and relevant supporting subjects. Biology-first processes lead with why they matter to living things; physics-led questions stay physics-led, and unrelated subjects are left out. Learners can rate whether the subject order helped; that feedback is saved for curator review, not automatic retraining.
- PDF owners can explicitly opt in to share extracted notes for LearnMate refinement. They remain private until an admin reviewer approves them for shared retrieval. With consent, later question-and-response notes can become pending supervised examples; only separately approved examples appear in the admin JSONL export. Contributors can withdraw, which disables shared retrieval and removes pending/exportable examples from the database.
- Curated Answer Library with standard solution sections, evidence links, visible review labels, and per-learner helpful/review signals.
- Tutor responses start with a plain-language idea and brief theory, then explain the reasoning, relevant equations and symbols, a familiar example, and a takeaway. If the local science material has no strong match, the tutor can look up up to three Wikipedia references; short extracts are stored in `training_temp` for at most 24 hours, reused for relevant follow-ups, and pruned automatically. Learner questions are sent to Wikipedia only for that fallback lookup. This is temporary retrieval context, not model training; retrieved web material remains unverified and links are shown as optional further reading.
- Subject strategy guides, safe guided experiments with saved learner observations, and social learning servers with group posts, member profiles, @mentions, one-to-one DMs, and polling chat.
- Community uploads support images, audio, video, PDF, and text. HTTPS uploads are checked against a P-256 browser-device signing key and SHA-256 content hash; private signing keys stay in the browser's non-extractable IndexedDB key store. Files live outside the public web root and are served only to eligible server members. The Render MVP uses its authenticated HTTPS API instead of a separate FTP/FTPS daemon.
- Private PDF Vault with text extraction through `pypdf`, stored response notes, and recurring-keyword insights. PDF uploads are limited to 8 MB and 250 pages.
- Five interactive study views: mind maps, flashcards, summary notes, knowledge graphs, and a focus helper. Learner-provided material is transformed in the browser and saved as an unverified artifact.
- Seeded assessments plus a source-order draft quiz generator built from a learner's own notes. This generator is extractive and deterministic; it does not claim AI question quality.

Live sessions now include small browser WebRTC rooms, host accept/decline controls, single-host and multi-host layouts, private session notes, and consent-gated transcript capture. Peer connections use browser signaling over authenticated Python APIs and STUN by default; set TURN credentials in production for users behind restrictive networks. This direct peer-to-peer prototype is capped at six participants and is not an SFU-scale conferencing service. Teacher/tutor discovery, booking, payments, staffed moderation, and real-time community sockets remain future work. See [docs/architecture.md](docs/architecture.md) for details and boundaries.

## Run locally

Python 3.9 or newer runs the API. Node.js/npm are needed only to rebuild the React frontend bundle.

```sh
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

## Deploy the full-stack version to Render

The root [`render.yaml`](render.yaml) defines a Docker **Web Service** that serves the landing page, the React workspace, and the Python API from one origin. Use **New → Blueprint** in Render and select this repository. Review the proposed service settings, then apply the Blueprint.

Do not deploy this repository as a Render Static Site for the full app. The landing page at `/` is static, while `/workspace` and `/api/v1` are served by the Python application. A static-only service cannot run those routes.

### Build and deploy pipeline

- GitHub Actions runs on pull requests to `main`, pushes to `main`, and manual workflow dispatch.
- CI installs Python and Node dependencies, builds the React workspace, runs the Python test suite, and builds the Docker image.
- Render is configured with `autoDeployTrigger: checksPass`. After a change is merged or pushed to `main`, Render deploys the same Dockerfile only after repository checks pass.
- The Dockerfile uses Node 22 to compile `frontend/` into `static/react-build/`, then packages that output with the Python app. This keeps the deployed workspace bundle in sync with frontend source changes.
- The Docker build is the Render build command; the image starts with `python -m learnmate`. The Blueprint sets the health check to `/api/v1/health`.

You can also create a Web Service manually by choosing the **Docker** runtime, the repository root as its context, and `./Dockerfile` as its Dockerfile. Use `/api/v1/health` as the health check. Render uses the Dockerfile's `CMD`; no separate Python build or start command is needed.

After deployment, the public landing page is `/` and the workspace is `/workspace`. Check `/api/v1/health` for the API.

Render free web services use ephemeral storage and can spin down when idle. This version uses SQLite, so its data may be lost on restarts or redeploys. Use a persistent database before relying on learner records.

The GitHub Actions workflow checks Python compilation and builds the React workspace for pull requests and pushes to `main`. Render can continue deploying merged changes from `main`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch, pull request, review, and collaborator-access workflow. Add people to the GitHub repository through **Settings → Collaborators**; repository access cannot be granted from a code change. Protect `main` and require the **Validate LearnMate / validate** check before merging.

## Hugging Face tutor configuration

The tutor uses Hugging Face Inference Providers through their OpenAI-compatible chat endpoint. Create a fine-grained token at [Hugging Face token settings](https://huggingface.co/settings/tokens) and grant it **Make calls to Inference Providers**. In Render, open the LearnMate service's **Environment** page and set:

| Variable | Value |
| --- | --- |
| `LLM_PROVIDER` | `openai_compatible` |
| `LLM_API_KEY` | Your Hugging Face token (keep it private) |
| `LLM_BASE_URL` | `https://router.huggingface.co/v1` |
| `LLM_MODEL` | A chat model ID enabled for Inference Providers, optionally suffixed with `:cheapest` |

Find compatible models in the [Hugging Face model catalog](https://huggingface.co/models?inference_provider=all); model availability, provider, and price vary. The token authenticates requests but does not itself provide free inference: current Hugging Face documentation says free accounts have no included Inference Provider credits. Check the [current pricing and credits](https://huggingface.co/docs/inference-providers/pricing) before enabling usage. Render Blueprint `sync: false` placeholders are not applied to an already-created service, so add these variables manually in the dashboard. Then save the environment changes to restart the service. Do not commit the token or put it in chat.

`REVIEWER_MODEL` is optional. Until a reviewer model is configured and approves an answer, the API labels the answer unverified.

Curiosity questions and generated replies are retained in the learner's account. When an external compatible model is configured, the question is sent to that provider to generate a response. Reading and answer-feedback suggestions are off by default and can be enabled in the Curiosity section; the resulting topic summaries use only that learner's own article activity and do not update model weights or train a shared model. Curiosity rooms are restricted to teen accounts and posts are visible to signed-in teens. Avoid sharing identifying or sensitive information.

The upload contribution flow is separate from a user's private PDF vault. Explicit consent, a review queue, approval, and withdrawal control any shared use. Admin-only endpoints are under `/api/v1/admin/ai-training/`; learner contribution status and withdrawal are under `/api/v1/ai/training/contributions`. Approved chat examples can be exported as JSONL, but LearnMate does not start a fine-tuning job or send those examples to Hugging Face automatically. The Hugging Face Inference Providers endpoint used by the tutor is for chat inference; fine-tuning requires a separate compatible training service and a deliberate admin action.

Users with a provisioned `ADMIN` role see the **AI review** workspace tab for contribution, example, and topic-order review. Public registration cannot assign this role; a repository/service owner must provision trusted reviewers.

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

Authentication, learner records, course progress, curation feedback, lab notes, PDFs/responses, generated artifacts, quiz attempts, community posts, tutor conversations, and Curiosity use the Python API. The landing page remains intact; its showcase interactions remain browser-side demonstrations. The service is a single-node MVP using SQLite and in-memory rate limiting. Render's free service has ephemeral storage, so learner records and PDF bytes can disappear on restart/redeploy; use managed PostgreSQL and private object storage before collecting real learner data. The full set of production requirements and incomplete boundaries are documented in `docs/architecture.md`.

## Docker

The supplied Dockerfile runs the same combined frontend and API:

```sh
docker build -t learnmate-ai .
docker run --rm -p 8000:8000 -e HOST=0.0.0.0 -e LEARNMATE_ENV=production -e JWT_SECRET='replace-with-a-long-random-secret' -v learnmate-data:/app/data learnmate-ai
```
