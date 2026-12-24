# Data model

This document describes how LearnMate will store user data from Phase 3 onwards. Hosted deployments will use Firestore. The Windows app will keep SQLite, so it works offline.

Nothing here is live yet. The app still uses the SQLite tables in `learnmate/migrations/`.

## Storage interface

Services will use one small document interface instead of SQL:

| Operation | Purpose |
|---|---|
| `get(path)` | Read one document |
| `create(path, data)` | Write a document that must not exist yet |
| `set`, `update`, `delete` | Change one document |
| `query(collection, filters, order, limit, after)` | Read one page of a collection |
| `count(collection, filters)` | Count matches |
| `transaction(function)` | Make several reads and writes that succeed or fail together |

Two adapters implement it, one for SQLite and one for Firestore. The same contract tests run against both. The SQLite adapter also applies Firestore's stricter rules, so code that works on a desktop cannot fail when hosted.

The science, maths and STEM libraries are read-only. They stay in a SQLite search index that ships with the app.

## What the trial showed

The trial used the Firestore emulator 1.19.8 and `google-cloud-firestore` 2.34.3.

| Question | Result | What it means here |
|---|---|---|
| Can two people register the same email at once? | No. In a race of 10, one account was created | Unique values use a lookup document |
| Can a room go over capacity? | No. 3 of 10 joined a room with 3 places, but the race took 12 seconds | Avoid many people writing to one document |
| Can a transaction read after it writes? | No, it raises an error | Do every read first, in both adapters |
| Do cursor pages skip or repeat items? | No | Keep the cursors from Phase 2 |
| How fast do listeners report a change? | 4 to 13 ms on the emulator | Listeners can replace polling |
| Can a document exceed 1 MiB? | No, the write is refused | Store files and extracted text elsewhere |
| Does deleting a document delete what is under it? | Only with a recursive delete | Delete child records explicitly |

The client and its dependencies take up to 88 MB, so the Windows app will leave them out.

The emulator does not show real network delay, cost, or missing indexes. Those need checking on a staging project before launch.

## Collections

| Path | Holds |
|---|---|
| `users/{user}` | Account, profile, preferences, age group, role |
| `users/{user}/…` | `goals`, `focus`, `days` (streaks), `enrolments`, `lessons`, `artifacts`, `questions`, `notifications`, `blocks`, `devices`, `attempts`, `credentials` |
| `unique/{kind}:{value}` | Lookup for emails, handles and device keys |
| `sessions/{session}` | Sign-in sessions |
| `password_resets/{hash}` | Reset links |
| `conversations/{conversation}/messages/{message}` | Tutor messages with their sources |
| `documents/{document}/chunks/{number}` | PDF details and extracted text |
| `quizzes/{quiz}` | Quiz and its questions |
| `communities/{community}/{members,posts,chat,files}` | Community content |
| `communities/{community}/posts/{post}/{comments,likes,reposts}` | Activity on a post |
| `dm_threads/{community}:{person}:{person}/messages/{message}` | Private messages, with the two people in sorted order |
| `study_rooms/{room}/messages/{message}` | Study circles |
| `live_sessions/{session}/{participants,signals,notes,transcripts}` | Video rooms |
| `reports/{report}`, `moderation/{type}:{id}` | Reports and the visibility of reported content |
| `audit_log/{entry}`, `outbox/{job}`, `feedback/{item}` | Operations |
| `training/{contribution}/examples/{example}` | Contributed study material |

## Rules

1. **Audience is stored on every social record.** Age separation is then part of the query and cannot be forgotten later.
2. **Blocks are applied after reading.** Firestore cannot check a block list inside a query. The server loads the blocks in both directions, filters the page, and reads more if the page came up short.
3. **Repeatable actions have fixed IDs.** A like is stored under the person's ID, so liking twice changes nothing.
4. **Order uses time and then a unique ID.** IDs increase over time, so items saved in the same moment keep their order.
5. **Display names are copied** next to messages and posts. Changing a name updates the copies in the background.
6. **Counts are stored only where a list shows them,** and change in the same transaction as the item. Large community totals use a count query.
7. **Only the server reads or writes data.** Firestore rules refuse every direct client request.
8. **Temporary records carry `expires_at`.** The server ignores expired records and does not rely on them having been deleted, because automatic deletion can lag.

## Before launch

- [ ] List every composite index in `firestore.indexes.json` and check it on staging
- [ ] Measure reads per screen and set a budget alert
- [ ] Import a copy of real data and compare counts and checksums
