# LearnMate AI — Architecture and Delivery Roadmap

## 1. Architecture decisions

This implementation picks a small local stack because the supplied prompt left all framework and infrastructure placeholders open:

| Concern | First version | Replaceable target |
|---|---|---|
| HTTP API | Python standard-library threaded HTTP server | ASGI framework behind the same service modules |
| Database | SQLite with numbered SQL migrations | PostgreSQL for multi-instance operation |
| Authentication | PBKDF2-SHA256 passwords, signed HS256 access/refresh tokens | Managed identity or OAuth adapters |
| Web client | Static HTML, CSS, and JavaScript | Independent frontend deployment |
| AI | Mock provider by default; OpenAI-compatible adapter | Provider interface for LLM and reviewer |
| Jobs, cache, vectors, files | Interfaces and relational records only | Queue, cache, vector store, and object storage adapters |

The local server is intentionally single-node. SQLite, in-memory rate limits, and a threaded HTTP server are not presented as a horizontally scalable production topology. Shared science retrieval uses the `learning_materials_fts` FTS5 index with BM25 ranking, combined through reciprocal-rank fusion with field-weighted lexical matches. Subject intent filters candidates before ranking. The selected records' summaries, explanations, and structured equations/examples are passed to the answer model as untrusted evidence, and the query-to-record ranks are logged. Migration `013_science_full_text_search.sql` builds and maintains the index as materials are inserted, updated, or withdrawn. This is sparse hybrid RAG; it does not require an embedding API or fine-tune model weights. The tutor can optionally search relevant excerpts from the signed-in learner's own PDF vault. That owner-scoped chunk retrieval is disabled unless the learner turns on “Search my PDF vault”; relevant excerpts are sent with that question to the configured AI provider and are logged by chunk ID. Private uploads are never added to the shared science library by this path. The tutor can also fall back to Wikipedia's public API when local science retrieval is weak and no relevant private PDF excerpt is available. It caches only short article extracts in `training_temp` for 24 hours, deletes expired rows during lookups, and can reuse matching extracts. Learner questions are sent to Wikipedia for this lookup; excerpts are untrusted, marked unverified, and are never used to fine-tune model weights.

`data/science_definitions.json` is a separate, originally authored glossary for middle/high-school Biology, Chemistry, and Physics. Each entry carries standard subject keywords, equations where useful, and common concept checks. Startup seeds its entries into the existing `learning_materials` catalog with `original_glossary_unverified` status. The FTS5 and field-weighted ranks use its terms, definitions, structured content, and explanations. This glossary is not copied from the local textbook folder and should receive editorial fact-checking before its status is upgraded. The RAG evaluation set is a benchmark, not a source corpus, and the Biology SQL-generation prompts are held out until normalized and fact-checked.

## 2. Component diagram

```mermaid
flowchart LR
  Browser[LearnMate web app] --> HTTP[Versioned REST API]
  HTTP --> Auth[Identity and session service]
  HTTP --> Learning[Learner and progress service]
  HTTP --> Curiosity[Research and teen circles]
  HTTP --> Tutor[Tutor orchestration service]
  Tutor --> Provider[Tutor provider adapter]
  Tutor --> Reviewer[Reviewer provider adapter]
  Auth --> DB[(Relational database)]
  Learning --> DB
  Tutor --> DB
  Curiosity --> DB
  HTTP --> Audit[Audit and rate limit middleware]
  Learning -. future .-> Jobs[Async workers]
  Jobs -. future .-> Vector[(Vector retrieval)]
  Jobs -. future .-> Storage[(Object storage)]
  HTTP -. future .-> Socket[Authenticated real-time gateway]
  HTTP -. future .-> Integrations[Meet, Zoom, email, payment]
```

## 3. Tutor and reviewer sequence

```mermaid
sequenceDiagram
  participant L as Learner
  participant API as REST API
  participant T as Tutor adapter
  participant R as Reviewer adapter
  participant DB as Conversation store
  L->>API: POST /ai/tutor/messages
  API->>DB: Validate ownership and store learner message
  API->>T: Generate hint-first draft
  T-->>API: Proposed answer
  API->>R: Check correctness, age fit, and evidence
  alt Reviewer approves
    R-->>API: approved
    API->>DB: Store answer as verified and log review
    API-->>L: Answer + verified status
  else Rejected once or unavailable
    R-->>API: rejected / unavailable
    opt Rejected
      API->>T: Revise once with reviewer note
      T-->>API: Revised draft
      API->>R: Review revised draft
    end
    API->>DB: Store answer as unverified and log status
    API-->>L: Answer + unverified status
  end
```

The mock tutor is deliberately not an answer verifier. The browser and API preserve `unverified` status unless a configured reviewer model explicitly approves the response. Retrieved science excerpts are included in generation and reviewer context; private PDF excerpts are only included when the learner explicitly enables their private search.

## 4. Data model and ER diagram

This section describes the current SQLite schema. [The planned Firestore data model](data-model.md) replaces it for hosted deployments in Phase 3.

The initial migration creates normalized relational tables across all requested domains. The app actively reads and writes identity, learner profiles, courses, lessons, enrollments, lesson completions, goals, study sessions, AI conversations/messages/review logs, daily activity, audit records, research articles and per-learner reading events/preferences, curiosity question/solution history, and teen room messages/reports. Other ESD domain tables remain groundwork without public workflows.

```mermaid
erDiagram
  USERS ||--o| LEARNER_PROFILES : has
  USERS ||--o{ SESSIONS : opens
  USERS ||--o{ CONSENT_RECORDS : grants
  USERS ||--o{ GUARDIAN_RELATIONSHIPS : guardian_or_learner
  SUBJECTS ||--o{ COURSES : groups
  COURSES ||--o{ LESSONS : contains
  USERS ||--o{ COURSE_ENROLLMENTS : enrolls
  COURSES ||--o{ COURSE_ENROLLMENTS : has_learners
  LESSONS ||--o{ LESSON_COMPLETIONS : tracks
  USERS ||--o{ LESSON_COMPLETIONS : completes
  USERS ||--o{ LEARNING_GOALS : sets
  USERS ||--o{ STUDY_SESSIONS : focuses
  USERS ||--o{ AI_CONVERSATIONS : owns
  AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
  AI_MESSAGES ||--o{ AI_VERIFICATION_LOGS : reviewed_by
  USERS ||--o| CURIOSITY_PREFERENCES : configures
  USERS ||--o{ RESEARCH_ARTICLE_EVENTS : reads_or_saves
  RESEARCH_ARTICLES ||--o{ RESEARCH_ARTICLE_EVENTS : tracks
  USERS ||--o{ CURIOSITY_QUESTIONS : asks
  RESEARCH_ARTICLES ||--o{ CURIOSITY_QUESTIONS : inspires
  CURIOSITY_ROOMS ||--o{ CURIOSITY_ROOM_MESSAGES : hosts
  USERS ||--o{ CURIOSITY_ROOM_MESSAGES : writes
  CURIOSITY_ROOM_MESSAGES ||--o{ CURIOSITY_MESSAGE_REPORTS : reported
  ASSESSMENTS ||--o{ QUESTIONS : contains
  USERS ||--o{ QUIZ_ATTEMPTS : takes
  ASSESSMENTS ||--o{ QUIZ_ATTEMPTS : attempted
  QUIZ_ATTEMPTS ||--o{ QUIZ_RESPONSES : records
  USERS ||--o{ COMMUNITY_MEMBERSHIPS : joins
  COMMUNITIES ||--o{ COMMUNITY_MEMBERSHIPS : has
  COMMUNITIES ||--o{ DISCUSSIONS : hosts
  LIVE_SESSIONS ||--o{ ATTENDANCE_RECORDS : records
  LIVE_SESSIONS ||--o{ TRANSCRIPTS : produces
  TRANSCRIPTS ||--o{ GENERATED_SUMMARIES : summarizes
  USERS ||--o{ CERTIFICATES : earns
  USERS ||--o{ PROJECTS : creates
  USERS ||--o{ MARKETPLACE_LISTINGS : sells
  MARKETPLACE_LISTINGS ||--o{ TRANSACTIONS : purchased
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ AUDIT_LOGS : acts
```

Numbered migrations define foreign keys, cascade behavior for user-owned records, uniqueness constraints, role/state checks, and indexes for sessions, goals, conversations, reading events, curiosity history, room messages, audit lookup, and the expiring `training_temp` web-reference cache. Curiosity question text and generated answers are retained against the learner account. Temporary web extracts expire after 24 hours; the local database still needs a persistent-store and broader user-data deletion policy before production use.

## 5. Authentication and permission matrix

| Capability | Learner | Parent/guardian | Educator | Mentor | Moderator | Admin |
|---|---:|---:|---:|---:|---:|---:|
| Public registration | Yes | Not yet | No | No | No | No |
| Read own learner profile | Yes | No | No | No | No | Operational access only |
| Own courses, goals, focus, tutor | Yes | No | No | No | No | Operational access only |
| Curiosity questions and preferences | Own records | No | No | No | No | Operational access only |
| Teen room messages | Teen accounts only; visible to signed-in teen learners | No | No | No | No | Operational access only |
| Link child / grant consent | Not yet | Not yet | — | — | — | Not yet |
| Manage classes / assignments | — | — | Not yet | — | — | Not yet |
| Report content, block people | Yes | No | No | No | Yes | Yes |
| Moderate reports, read the decision log | — | — | — | — | Yes | Yes |
| Change roles, set answer verification | — | — | — | — | No | Yes |

Role escalation is blocked at public registration. The first admin is created at startup from the `LEARNMATE_BOOTSTRAP_ADMIN_*` secrets, and admins can make confirmed adult accounts moderators. Educator and mentor accounts have no provisioning path yet. Each implemented learner resource is scoped to the authenticated learner ID. Public signup blocks toddler and child age brackets until consent is available. This is a conservative product gate, not a complete child privacy workflow.

The Curiosity community's age gate uses the account's self-selected teen/adult bracket and is not identity- or age-verified. Every social feature checks the same policy (`learnmate/services/policy.py`): teen and adult accounts do not see or contact each other, and blocks apply both ways. A report about threats, self-harm, sexual content, or a young person's safety hides the content until a moderator decides; other reports do so after three people report it. Decisions are recorded in `audit_logs`. Teen posts containing contact details are refused with a reason. The contents of uploaded files are not scanned. The preference toggle for recommendations starts off; enabled suggestions use that same learner's article activity and article-specific answer feedback. No cross-user profiling or shared-model training is implemented.

Access tokens are short-lived and signed. Refresh tokens are stored only as SHA-256 digests in `sessions`, rotated on use, and revoked on sign-out. The browser keeps tokens in `sessionStorage`. The app uses local HTTP for development; a deployment must terminate TLS in front of it.

## 6. REST API specification

Base path: `/api/v1`. Responses use `{ "data": ..., "meta": ... }`; errors use `{ "error": { "code": ..., "message": ... } }`. Authenticated routes require `Authorization: Bearer <access_token>`.

| Method | Path | Access | State |
|---|---|---|---|
| GET | `/health` | Public | Implemented |
| POST | `/auth/register` | Public | Implemented; learner role, teen/adult only |
| POST | `/auth/login` | Public | Implemented |
| POST | `/auth/refresh` | Refresh token | Implemented with rotation |
| POST | `/auth/logout` | Signed-in user | Implemented; revokes current session |
| GET | `/auth/me` | Signed-in user | Implemented |
| GET, PATCH | `/learners/me` | Learner | Implemented |
| GET | `/analytics/overview` | Learner | Implemented; weekly summary |
| GET | `/courses` | Signed-in user | Implemented; age-filtered catalog |
| POST | `/courses/{course_id}/enroll` | Learner | Implemented; idempotent enrollment |
| GET | `/courses/{course_id}/lessons` | Enrolled learner | Implemented |
| POST | `/lessons/{lesson_id}/complete` | Enrolled learner | Implemented; awards XP once |
| GET, POST | `/goals` | Learner | Implemented |
| PATCH | `/goals/{goal_id}` | Goal owner | Implemented; completion toggle |
| POST | `/focus/sessions` | Learner | Implemented |
| PATCH | `/focus/sessions/{session_id}` | Session owner | Implemented |
| POST | `/ai/tutor/messages` | Learner | Implemented; verification status included |
| POST | `/ai/tutor/messages/{message_id}/subject-feedback` | Assistant-answer owner | Stores a curator signal about significance ordering; does not automatically train the model |
| GET | `/ai/tutor/conversations/{conversation_id}/retrievals` | Conversation owner | Implemented; exact query-to-source provenance |
| GET, DELETE | `/ai/training/contributions[/{id}]` | Learner | Own opt-in contribution status and withdrawal |
| GET, PATCH | `/admin/ai-training/contributions[/{id}]` | Admin | Review queue, source inspection, approve for shared retrieval, or reject |
| GET, PATCH | `/admin/ai-training/examples[/{id}]` | Admin | Review contributed prompt/response pairs |
| GET | `/admin/ai-training/export`, `/admin/ai-training/subject-feedback` | Admin | Export only approved JSONL candidates and inspect hierarchy feedback |
| GET | `/learning/resources`, `/learning/resources/{material_id}` | Public catalog | Implemented; subject/topic-filtered dataset library |
| GET | `/learning/dataset-status` | Public catalog | Implemented; reports imported and held-for-review records |
| GET | `/learning/illustrations` | Public catalog | Implemented; source-linked diagram board listing |
| POST | `/learning/illustrations/generate` | Optional learner account | Implemented; preview or saved academic concept map |
| GET | `/curiosity/articles` | Public; saved state when signed in | Implemented; catalog seeded from cited research |
| POST | `/curiosity/articles/{article_id}/events` | Learner | Implemented; view/save/unsave |
| GET, PATCH | `/curiosity/preferences` | Learner | Implemented; personal recommendations default off |
| GET, POST | `/curiosity/questions` | Learner | Implemented; asks, history, and solution deck |
| POST | `/curiosity/untangle` | Learner | Dedicated Curiosity answer API; direct-question tutoring and relevant follow-up context |
| POST | `/curiosity/questions/{question_id}/feedback` | Question owner | Implemented |
| GET | `/communities` | Public; age-filtered when signed in | General and subject servers |
| POST | `/communities/{community_id}/join` | Learner | Join an age-eligible server |
| GET, POST | `/communities/{community_id}/discussions` | Server member | Group posts with @mentions and signed attachments |
| GET | `/communities/{community_id}/members` | Server member | Age-compartmented list with public profiles |
| GET, POST | `/communities/{community_id}/chat` | Server member | Group chat, refreshed by the browser every 3 seconds |
| GET, POST | `/communities/{community_id}/direct-messages/{user_id}` | Same age-group members | Private one-to-one messages within a shared server |
| GET, PATCH | `/community/profile` | Learner | Own public community handle and bio |
| GET | `/community/profiles/{user_id}` | Learner sharing a server | Public profile without email or login data |
| GET, POST | `/community/devices` | Learner | Register a browser device's P-256 signing key |
| DELETE | `/community/devices/{device_id}` | Device owner | Revoke a device signing key |
| POST | `/community/files` | Server member | HTTPS upload with signature, type, size, and hash checks |
| GET | `/community/files/{file_id}` | Eligible server member or DM participant | Verify content hash, then return attachment data |
| GET | `/communities/rooms` | Public; age-filtered when signed in | Implemented |
| GET, POST | `/communities/rooms/{room_id}/messages` | Age-eligible learner | Implemented; persisted room conversation |
| POST | `/communities/messages/{message_id}/report` | Signed-in learner | Implemented; hides post pending review |
| `/career/simulations`, `/career/simulations/{id}/attempts`, `/career/portfolio`, `/career/credentials/{id}` | Public scenario catalog; optional guest practice; signed-in attempts, XP, skill portfolio, and learner-owned practice badges | Implemented in SQLite migration 014 |
| `/guardians`, `/educators`, `/subjects`, `/assessments`, `/quizzes`, `/challenges`, `/live-sessions`, `/transcripts`, `/certificates`, `/marketplace`, `/notifications` | Role/resource policies | Planned |

Validation, request size limits, JSON envelopes, and per-account and per-address rate limiting are in the HTTP adapter. Cursor pagination, filtering/sorting conventions, idempotency keys for payment-like actions, OpenAPI generation, and granular resource policy middleware remain to be added before a larger catalog or multi-service deployment.

## 7. Real-time event contract (planned)

The Curiosity chat currently reloads messages through ordinary API requests; no WebSocket server or live-presence signal is enabled. A future gateway should authenticate the same signed session at connection time and validate room eligibility and moderation state on every event. Proposed names from the prompt:

| Event | Direction | Authorization check |
|---|---|---|
| `tutor:message`, `tutor:token`, `tutor:completed`, `tutor:verification` | Client ↔ server | Conversation owner; approved response status comes from reviewer service |
| `community:message`, `community:typing` | Client ↔ server | Active membership, moderation state, age compartment |
| `studyroom:join`, `studyroom:leave` | Client → server | Room membership and age policy |
| `focus:started`, `focus:paused`, `focus:completed` | Server → client | Session owner |
| `progress:updated`, `notification:new` | Server → client | User ID matches the subscription |

## 8. Background pipelines (planned)

```mermaid
flowchart LR
  Upload[Owned course document] --> Scan[Malware and file-type scan]
  Scan --> Extract[PDF/text extraction]
  Extract --> Clean[Normalize and redact]
  Clean --> Chunk[Permission-tagged chunks]
  Chunk --> Embed[Embedding adapter]
  Embed --> Vector[(Vector database)]
  Question[ Learner question ] --> ACL[Age, enrollment, and ownership filter]
  Vector --> ACL
  ACL --> Tutor[Tutor model]
  Tutor --> Review[Separate reviewer model]
  Review --> Store[Conversation + verification audit]
```

Queue consumers for AI generation, verification, document ingestion, PDF processing, transcript notes, quiz generation, challenge scheduling, reminders, aggregation, certificates, marketplace moderation, and notifications remain roadmap work. A production worker system should add retries, dead-letter handling, deduplication, monitoring, and alerting.

## 9. Environment and deployment

The app reads `.env` or process environment values. `.env.example` documents the current local settings and reserved integration variables. Never commit credentials. Outside development, `JWT_SECRET` must be replaced. The Dockerfile uses an unprivileged account, persistent `/app/data`, and port 8000. For production, replace the local threaded server and SQLite, terminate TLS, use a managed secret store, add backups and deletion/retention jobs, and configure monitoring.

## 10. Delivery roadmap

| Phase | Scope | State |
|---|---|---|
| 1. Foundation | Auth, profile preferences, RBAC checks, relational migration, core API | Core local slice shipped; consent and recovery are open |
| 2. Learning core | Tutor/reviewer adapters, catalog, lessons, progress | Basic tutor flow and lesson progress shipped; RAG and assessments open |
| 3. Engagement | Daily goals, focus history, streak and achievements | Goals and focus records shipped; challenge scheduler and streak automation open |
| 4. Collaboration | Communities, safe messaging, Meet/Zoom | Age separation, reports, blocks, and a moderation queue are implemented; WebSockets and video integrations remain open |
| 5. Automation | Transcripts, summaries, notes, RAG | Planned |
| 6. Professional ecosystem | Skills, projects, certificates, job simulations | Schema groundwork only |
| 7. Marketplace and analytics | Listings, payments, advanced reporting | Schema groundwork only |

Before a child-facing release, implement guardian verification and consent, age-appropriate moderation, abuse reporting, data minimization, account/data deletion, restricted contact flows, and a jurisdiction-specific privacy review. The current app blocks under-13 public registration and does not claim broader compliance.

---

## 11. Product specification: answers learners can trust

### Curation and ranking

An answer is a versioned learning object, not an unranked chat reply. The workspace puts reviewed entries first, keeps their sources next to the claim, and makes the review state visible on every card. A useful production ranking score is:

```text
score = 0.35 × evidence_quality
      + 0.25 × reviewer_confidence
      + 0.20 × community_helpfulness
      + 0.10 × curriculum_fit
      + 0.10 × freshness
      - contradiction_penalty
```

Apply access and age filters before ranking. Within a topic, show the highest scoring current answer first, then a concise “other reviewed perspectives” group when evidence genuinely differs. Do not merge conflicting claims into false consensus. Record who or what assigned every signal, when it was assigned, and which answer revision it applies to. A user vote is feedback, not proof; only a distinct educator or moderator review should grant expert status. The current prototype orders seeded `expert_verified`, `community_verified`, `ai_reviewed`, then unverified entries and uses confidence/helpful counts as tie-breakers. Its three-positive-vote community threshold is a prototype rule and needs abuse resistance, identity weighting, and a review queue before production.

### Standard answer contract

Persist structured fields and render them in the same order:

```json
{
  "question": "Learner wording",
  "restatement": "The precise question being answered",
  "prerequisites": ["Ideas needed first"],
  "assumptions": ["Scope and conditions"],
  "steps": ["One claim or operation per step"],
  "final_takeaway": "A short answer the learner can recall",
  "pitfalls": ["Likely misconception or edge case"],
  "sources": [{"label": "Source title", "url": "https://…", "supports": "Claim supported"}],
  "verification": {"status": "unverified", "reviewer": null, "reviewed_at": null}
}
```

The current curation library stores this structure in `curated_answers`; the curiosity tutor stores its more conversational `solution_deck` separately. Do not present a generated draft as verified just because it is fluent. If there is no suitable source, show a “needs a source” state and invite a human review.

### AI curation workflow

1. Validate the learner prompt, age policy, request size, and resource ownership.
2. Retrieve only permitted course excerpts, vetted public references, and the learner's explicitly selected material; keep source IDs and excerpts attached to the draft.
3. Ask the generation model for the answer contract, citation mapping, reading level, tags, and confidence rationale using schema-constrained output.
4. Run deterministic checks: required fields, source URL allowlist/validity, quote overlap, citation coverage, contradictions with retrieved material, unsafe instructions, and age-level language.
5. Run a separate reviewer against the sources and contract. Retry one bounded correction when useful; retain the original and revision in the audit trail.
6. Publish as `ai_reviewed` only when the configured reviewer passes its explicit threshold. Otherwise publish as `unverified` or hold for a human. AI review is distinct from educator verification.
7. Collect a learner helpful/needs-work signal and a reason. Aggregate with abuse controls, never silently overwrite a human label, and open a review task for disagreement or a material source change.
8. Recheck high-use answers on source change, curriculum change, or a scheduled freshness interval. Keep prior revisions and label dates.

The implemented API currently provides the structured library, rank ordering, source display, and a feedback endpoint. It does not yet implement citation retrieval, immutable revision history, a moderator work queue, or weighted production ranking. Those are explicit next steps, not capabilities implied by the prototype UI.

## 12. Curiosity, subject guides, and practical learning

The Curiosity page has three paths: **Field notes** (a short hook, accessible summary, and primary source), **Ask & untangle** (a learner question and a three-part solution deck), and **Study circles** (persisted room messages and report controls). Article reads/saves and opt-in recommendations belong to the individual learner. The question, answer, feedback, and verification state are stored in that account. They are not used to train a shared model.

Subject guides should have a stable template: how to preview a topic, prerequisites, how to work through a typical problem, what to prioritize, a practice loop, and a self-check. Practical labs use `predict → change one variable → observe → explain → reflect`; each lab includes a materials list, age-appropriate safety note, and an observation journal. Current catalog seeds three subject guides and three low-risk experiments, and `lab_runs` stores learner predictions, observations, and conclusions. A production lab catalog needs educator review, a hazard taxonomy, and accessibility alternatives before adding activities involving heat, chemicals, tools, animals, or outdoor collection.

## 13. Communities, educator services, and sessions

Social communities use age compartments, explicit membership, group posts, server chat, public handles, profiles, @mentions, and one-to-one DMs. Community files stay outside the public web root and use authenticated HTTPS. Each upload includes an ECDSA P-256 device signature over its metadata and SHA-256 hash; the API verifies it at upload and rechecks the file hash when it is read. This establishes integrity and browser-key continuity, not hardware-backed device identity or malware scanning. Unattached uploads expire after one hour. Render's filesystem is ephemeral; use durable private object storage and malware scanning before treating this as production file storage. Plain FTP/FTPS is not exposed because it would require a separately managed file-transfer service; the same HTTPS API enforces account and server membership. Chat currently polls instead of using WebSockets. Curiosity chat rooms are a separate teen-only feature with message reporting and a basic contact-detail hold. A production community should add block/mute controls, staffed moderation, member rate limits, and deletion controls. Never use community content to train a shared model without separate, revocable consent and a privacy review.

Teacher/tutor discovery should be a verified directory: educator credentials and subjects, learner level, availability, language, price if applicable, guardian visibility for minors, booking request, cancellation, and post-session feedback. The present schema has role and marketplace groundwork but no tutor directory, verification workflow, booking, payment, or tutor messaging product. Keep those views feature-gated until those services exist.

Live sessions now support small browser WebRTC rooms. `session_participants` tracks join requests and host decisions; the host accepts or declines; admitted learners explicitly join. `session_signals` provides authenticated offer/answer/ICE exchange by short-polling the Python API, while `session_notes` stores private per-learner notes and `session_transcripts` stores room transcripts only after a participant confirms consent. The UI offers one-host presentation and multi-host peer modes, mic/camera controls, screen share, transcript export, and a six-person room limit. Speech recognition is an explicit browser feature; support and processing vary by browser, and users can edit or type transcript text manually.

This is a peer-to-peer mesh prototype, not an SFU or managed video service. It includes a public STUN default; configure `WEBRTC_TURN_URL` and a private `WEBRTC_TURN_SHARED_SECRET` for coturn REST-style one-hour credentials. The API derives per-user credentials and never sends the shared secret to the browser. TURN is needed for dependable calls across restrictive NATs/firewalls. For larger rooms or production reliability, replace the mesh with a managed SFU (such as LiveKit or equivalent), apply host/moderator controls, provide recording/transcript deletion and retention settings, and establish consent before capture. Do not persist permanent meeting secrets in `provider_meeting_id`.

## 14. PDF Vault, notes, and response insights

`learning_documents` holds owner, title, subject, tags, size, page count, extraction state, storage key, and bounded extracted text. `document_responses` records the learner's response, prompt, page/selection context, and derived insight JSON. The UI accepts PDF files up to 8 MB/250 pages, runs text extraction through `pypdf`, and currently computes recurring terms from the learner's responses. This is lexical aggregation, not semantic diagnosis or a claim about understanding. Scanned/image PDFs need OCR and should report “no selectable text” rather than silently presenting an empty result.

The first implementation writes PDF bytes beside the configured SQLite file and scopes document and response queries by owner. It has no virus scanning, encrypted object store, signed-download flow, deletion endpoint, retention scheduler, OCR worker, or production backup. Render's free filesystem is ephemeral; do not use this deployment to promise durable private document storage. A production rollout should use PostgreSQL for metadata plus a private object bucket, short-lived signed URLs, encryption, malware/type validation, quotas, per-user deletion, retention jobs, and a queue for extraction. The app currently has upload and insights APIs, but no API for downloading the original PDF or listing extracted page chunks.

## 15. Quizzes, activities, and progression

Quiz attempts use `assessments`, `questions`, `quiz_attempts`, and `quiz_responses`; scoring is server-side and returns per-question explanations. A seeded assessment is currently available. Study views provide the interactive activity layer: flashcard flip/retrieval, mind-map branches, summary checks, relationship graph, and a 10-minute focus helper. Generated artifacts are stored per learner with `unverified` status. Current generation is a deterministic browser-side transformation of learner-provided topic/notes and then saved to the API; it is not a model-generated quiz or AI-verified visual. Next: an API-backed quiz-generation job using approved sources, a draft preview, question review, randomized variants, spaced-repetition scheduling, accessible keyboard interaction, and progress event analytics. Game cues should reward effort and recall without public rankings, streak shame, or exposing teen activity to peers.

## 16. Frontend layout and screen map

The public landing page at `/` remains the original static experience and its assets are preserved. `/workspace` mounts the React 18/Vite application; Tailwind provides utility classes and the authored stylesheet supplies the editorial component system. The React workspace retains the existing artwork (`mind-garden`, `hero-wide`, `astronaut-generated`, and `collective-thinking`) and pointer-position spotlight/tilt, while respecting `prefers-reduced-motion`.

| View | Desktop composition | Mobile behavior | Main state and action |
|---|---|---|---|
| Overview | Sidebar, weekly stat row, illustrated learning hero, active courses and Curiosity entry | Sidebar becomes a slide-in drawer; stats become two columns | Continue a lesson, start a curiosity question, open study tools |
| My learning | Course cards and lesson panel with progress | One-column course cards and inline lesson list | Enroll, complete lesson, refresh progress |
| Curiosity | Warm illustrated banner, three bright sub-tabs, research cards, solution deck, chat | Tabs wrap; discovery cards and chat stack | Read/save source, ask, submit helpful feedback, post to eligible room |
| Answer library | Search/filter, verification label, full structured solution and citations | Filters stack; answer details remain expandable | Search, inspect evidence, vote helpful/needs work |
| Guides & labs | Guide cards and experiment deck; guided-lab dialog | Cards stack; dialog scrolls within viewport | Read strategy, record prediction/observations/conclusion |
| PDF Vault | Upload/shelf beside response notebook and insight summary | Shelf then response panel | Upload, select PDF, save response, inspect recurring terms |
| Study tools | Source/topic editor, retained artwork, bright five-tab bar, generation board, saved artifacts | Generation tabs wrap, artwork and board stack | Build/switch view, flip cards, run focus timer, save artifact |
| Assessments | Quiz cards, question form, result/explanations | Full-width question flow | Submit answers and review explanations |
| Communities | Group cards, joined discussion composer and feed | Feed follows group selection | Join, post, inspect community discussions |
| Live sessions | Host form and upcoming room list, then in-page WebRTC room dialog | Room video, controls, admission, notes, transcript stack for narrow screens | Schedule, request entry, accept/decline, join, camera/mic/screen-share controls, private notes, consent-gated transcript capture/export |
| AI study buddy | Tutor chat beside hint starters | Chat and starters stack | Ask, receive answer and verification status |

Visual system: warm off-white reading surfaces, deep green ink, blue learning canvases, and controlled yellow/red accent cards. The five generator tabs use distinct blue, coral, yellow, teal, and violet backgrounds. Use Manrope for display text and DM Sans for interface/body copy; all actions have visible focus states, labeled inputs, and reduced-motion fallbacks. Pointer motion is decorative and never carries information.

## 17. React/Tailwind implementation and API boundary

The frontend source is in `frontend/src/main.jsx`, `frontend/src/api.js`, and `frontend/src/styles.css`. `npm run build --prefix frontend` writes the deployable same-origin bundle to `static/react-build/`; `/workspace` loads that bundle. The Python API remains the only runtime application server. The current Render build installs Python requirements and compiles the Python package; the generated frontend bundle is checked in so Render does not need a Node runtime. Rebuild the bundle whenever frontend source changes.

## Imported academic science datasets

The deployed reference catalog is generated from `dataset/chemistry_educational_qa.json` and `dataset/physics_edu_instructions.json` with `tools/build_science_library.py`. Only structured completion objects with a title, summary, and substantive explanation are normalized into `data/science_library.json` (710 chemistry and 615 physics records). The importer deliberately drops companion instructions and unrelated metadata. Every record is tagged `dataset_unverified`; a listed source URL is provenance supplied by the dataset, not an independently checked citation.

The supplied `k12_biology_sql_dataset.json` contains 1,000 prompt/completion examples, mostly schema-generation instructions and generated SQL/database blueprints rather than consistent biology lesson records. Its import status is exposed by the API as `needs_review`, and those examples are excluded from tutor retrieval, resources, and quiz sources until they can be normalized and reviewed. The older curated Biology answer and existing guide/lab catalog remain available separately.

### Cross-subject intent and contribution refinement

Tutor queries run through a versioned significance planner before retrieval. It ranks Biology, Chemistry, and Physics from explicit cues and a learner's optional subject selection, retrieves in that order, and asks the tutor to explain the primary subject first in plain language. A biological process can lead with biological purpose and then its relevant chemical or physical mechanism. Physics questions such as quantum mechanics remain physics-led; the planner omits a domain that the question marks as unrelated. The ranked plan and retrieval method are stored with the tutor trace. Learners can rate the order; these ratings are a curator signal and do not change model weights or automatically rewrite the classifier.

PDFs stay private by default. An owner may opt in to a specific PDF and future response notes; the API records that consent in `ai_training_contributions`. Until an admin reviewer approves a contribution, it is not part of shared retrieval. Approval adds a reviewed, source-attributed record to `learning_materials`; withdrawal disables that record and scrubs its pending fine-tuning candidates. Consented question-and-response notes are stored as pending rows in `ai_training_examples` and need separate admin review before appearing in the JSONL export. These are candidate supervised examples, not automatic model training. Admin-only review/export endpoints and the **AI review** workspace tab use the `ADMIN` role; public registration cannot assign this role. Learner status and withdrawal endpoints are user-scoped.

`learning_materials` stores normalized subject/topic, explanation, key terms, equations, worked examples, misconceptions, comprehension checks, safety notes, and source metadata. Tutor retrieval ranks topic/title/summary matches and returns the matching references with an unverified label. Dataset-backed quiz preparation loads the selected resource into the existing source-note quiz flow; generated choices are still drafts. `POST /learning/illustrations/generate` creates a stored, declarative concept map from a selected resource or learner notes and does not generate or validate new scientific claims. Resources and dataset import status are exposed through `GET /learning/resources`, `GET /learning/resources/{id}`, and `GET /learning/dataset-status`.

Tutor retrieval is linked to the learner’s exact question and assistant message by `ai_retrieval_queries`, with ranked `learning_materials` in `ai_retrieval_sources`. `GET /ai/tutor/conversations/{id}/retrievals` is user-scoped and returns this history, including the original question, retrieval text, rank, relevance score, method version, and source status. This keeps answer provenance durable even if the UI is refreshed. The diagram board is served by `GET /learning/illustrations` and presents source-linked cards in the existing Study Studio.

The current service keeps the same-origin REST API: its small set of screens has direct resource operations, so GraphQL would add a schema and another execution layer without a current client need. The AI provider/reviewer key and model placeholders are already in `.env.example` (`LLM_API_KEY`, `LLM_MODEL`, `REVIEWER_MODEL`). Small WebRTC rooms currently exchange signals through the Python API and database polling; a WebSocket gateway or webhook signing secret should be added only when persistent low-latency room events or a real external event consumer is connected. Until then those adapters are documented as future scale points, not enabled integrations.

Guest access starts at the workspace overview and exposes public catalogs and reading surfaces: curiosity field notes, curated answers, subject guides/labs, seeded public quizzes, community directory cards, and study-session listings. Guests can try seeded quizzes without storing attempts and preview generated study views locally. Sign-in is required for saved progress, lab journals, PDF uploads/responses, saved artifacts, generated quizzes, answer feedback, personal Curiosity questions/preferences, teen chat, community membership/discussions, hosting/joining sessions, and the AI tutor. The backend checks those writes independently of the UI; public quiz attempts are deliberately not stored. Age-eligible room membership is still checked after sign-in.

| API group | Current routes | Persistent records |
|---|---|---|
| Answer curation | `GET /curation/answers`, `POST /curation/answers/{id}/feedback` | curated answer and per-user feedback |
| Guides/labs | `GET /learning/guides`, `GET /learning/labs`, `POST /learning/labs/{id}/runs` | guides, labs, learner lab runs |
| PDF vault | `GET/POST /documents`, `POST /documents/{id}/responses`, `GET /documents/{id}/insights` | private document metadata, response and extracted insights |
| Study views | `GET/POST /learning/artifacts` | per-user mind maps/cards/notes/graph/tools |
| Assessments | `GET /learning/quizzes`, `POST /learning/quizzes/generate`, `GET /learning/quizzes/{id}/questions`, `POST /learning/quizzes/{id}/attempts` | shared assessments plus learner-owned source-note drafts, questions, attempts, responses |
| Communities | `GET /communities`, `POST /communities/{id}/join`, `GET/POST /communities/{id}/discussions` | membership and discussions |
| Sessions | `GET/POST /live-sessions`, `POST /live-sessions/{id}/join`, `/participants/{user_id}/decision`, `/enter`, `/leave`, `GET /room-state`, `POST /signals`, `GET/PUT /notes`, `POST /transcripts`, `GET /ice-config` | join/admission state, WebRTC signaling, attendance, private notes, consented transcripts |
| Curiosity | `/curiosity/articles`, `/curiosity/questions`, `/curiosity/preferences`, `/communities/rooms` and message subroutes | user-owned question/feedback, article events, room messages/reports |

### Core entity ownership

| Entity | Owner / relationship | Purpose |
|---|---|---|
| `curated_answers` | Shared catalog; `answer_feedback` unique per learner/answer | Structured solution, evidence status, confidence and review signals |
| `subject_guides`, `practical_labs` | Shared educator-curated catalog | Reusable strategy and safe experiment instructions |
| `lab_runs` | One learner and one lab | Prediction, observation, explanation journal |
| `learning_documents` | One learner | PDF metadata, private storage key and extracted text/status |
| `document_responses` | One learner and owned document | Page/prompt context, response, lexical insight payload |
| `ai_training_contributions` | One learner and owned document | Explicit consent, review state, and optional shared-retrieval pointer |
| `ai_training_examples` | One consented contribution and response | Pending/approved prompt-completion examples for future supervised fine-tuning |
| `ai_tutor_plan_feedback` | One learner and assistant message | Learner's significance-order feedback for curator review |
| `generated_artifacts` | One learner | Five saved learning-view types and verification state |
| `assessments`, `questions` | Shared assessment catalog | Quiz definitions and server-side answer keys |
| `quiz_attempts`, `quiz_responses` | One learner attempt | Score and submitted response history |
| `communities`, `community_memberships`, `discussions` | Shared group, per-learner membership/posts | Group access and audited discussion starter records |
| `live_sessions`, `attendance_records`, `session_participants` | Host plus requesting/admitted learners | Scheduled room, host mode, admission state and attendance |
| `session_signals` | Sender/recipient must both be joined | Time-ordered WebRTC offer, answer and ICE messages |
| `session_notes` | One learner per room | Private room notes |
| `session_transcripts` | Current participant; explicit consent required | Transcript text and consent evidence |
| `curiosity_questions`, room messages, reports | User-owned question; room-scoped messages | Curiosity solution deck and moderated community exchange |

### Production AI and data pipeline

Keep the HTTP request path small. Upload/API handlers validate and write a job record, then a worker scans/extracts, chunks by page, attaches owner/course ACL metadata, stores embeddings and source offsets, and marks extraction status. Tutor generation retrieves only ACL-filtered chunks, returns citations with each claim, and sends the draft plus retrieved excerpts to an independent reviewer. Store prompt/model version, source IDs, reviewer outcome, and answer revision; do not store hidden chain-of-thought. Return a transparent status and citations to the client. Quiz/artifact jobs follow the same draft → deterministic validation → reviewer → learner preview flow. Community verification remains a separate human/community signal.

Recommended production services: React static hosting or CDN; Python ASGI API; PostgreSQL; private object storage; Redis-backed rate limiting/cache; background queue and workers; managed secrets; observability and audit log; optional WebSocket gateway; vector search behind row-level/ACL filters. Migrate in that order only when traffic and product ownership justify the operational cost. Local SQLite is appropriate for the current single-instance prototype.

## 18. Installation and release pipeline

The Android path is an installable same-origin PWA at `/workspace`. `static/manifest.webmanifest` sets the standalone launch surface and feature shortcuts. The service worker caches the app shell and static bundles only; all `/api/` calls remain network-only so private learner and account data are not silently cached on shared devices. PWA install and icons are served by the existing Python static handler.

The Windows path packages `desktop/launcher.py` and the Python API into a self-contained x64 PyInstaller directory, then builds a per-user Inno Setup executable. The PowerShell launcher provisions a random local JWT secret and stores SQLite under `%LOCALAPPDATA%\LearnMate`; application source and user data remain separate. Windows releases are built from tags by `.github/workflows/installers.yml`; `scripts/build-windows.ps1` is the local equivalent and `scripts/install.ps1` / `scripts/install.sh` are source checkout setup helpers. The portable ZIP accompanies each installer. Signed code-signing credentials are not configured, so Windows SmartScreen may show the standard publisher warning until the owner adds a signing certificate to CI.

GitHub Actions validates the React build, Python syntax, PWA manifest/service worker, and installer source. Tagged Windows release builds run on Windows with pinned major language runtimes and publish their artifacts to GitHub Releases. Render continues deploying the hosted web application from `main`; local Windows installs use a bundled server instead. The PWA, local desktop package, and Render service share the same React workspace and Python route handlers.
