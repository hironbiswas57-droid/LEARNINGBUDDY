# Data storage

LearnMate keeps its data in SQLite. The hosted app also keeps a durable copy in Firestore, because its disk is cleared whenever it restarts. The Windows app uses SQLite alone and works offline.

Everything here runs on free plans: one Render web service and the Firebase Spark plan.

## How it works

1. **SQLite answers every request.** Reading a page never uses Firestore quota.
2. **Triggers note which rows changed.** Every two seconds, if anything changed, a background thread writes those rows to a log in Firestore as one compressed entry.
3. **A snapshot replaces the log** after 300 entries and once a day. The last snapshot of each of the previous seven days is kept as a backup.
4. **A new server loads the snapshot and the log after it,** then starts answering requests.

| Firestore path | Holds |
|---|---|
| `learnmate/{namespace}` | Which server may write, the latest log entry, and the list of snapshots |
| `learnmate/{namespace}/log/{number}` | Changed rows |
| `learnmate/{namespace}/snapshots/{id}-{part}` | A complete copy, split into parts of up to 1 MB |
| `learnmate/{namespace}/files/{name}-{part}` | PDFs and community files, split the same way and loaded when someone opens them |

The code is in `learnmate/replica.py` and `learnmate/firestore.py`.

## Why not query Firestore directly?

The free plan allows 50,000 reads and 20,000 writes a day. Opening a community chat reads about 60 records, so a few hundred learners would use up the day's reads. Copying changes in batches uses almost no reads and lets the existing queries, search, and Windows app stay as they are.

The cost is that **only one server can run at a time**. Render's free plan has one server anyway. To run several, move to a shared database first.

## What is guaranteed

| Situation | Result |
|---|---|
| Normal restart, sleep, or deployment | Nothing is lost. The old server stops accepting changes, copies the last ones, and hands over |
| The server is killed without warning | Changes from about the last two seconds can be lost |
| Firestore cannot be reached | The app keeps working and tries again. Those changes are at risk if the server also restarts |
| Firestore cannot be read during startup | The server does not start, so it never shows an empty app |
| Most of the day's free writes are used | Copies are spaced out, so more than two seconds can be at risk |
| Two servers run at once | Only the newer one can save |

During a deployment, people may see "LearnMate is updating" for a few seconds when they save something.

Not copied: the study library, which is built into each release, plus call signals and web excerpts, which expire within minutes.

## Limits

- Firestore's free plan stores 1 GiB. Uploads stop at `FILE_STORAGE_MB`, 700 by default.
- Deleted data leaves the log and snapshots as they are replaced. Backups keep it for up to seven saved days.
- Request limits are kept in memory and start again after a restart.

## Set up

1. Create a Firebase project on the free Spark plan. In **Firestore Database**, create a database in production mode. Its region cannot be changed later.
2. In **Project settings → Service accounts**, generate a new private key.
3. In Render, set `FIRESTORE_CREDENTIALS` to the full contents of that JSON file. Keep the file out of the repository.
4. Deploy, then run `python -m learnmate.transfer status` with the same setting to see that a snapshot exists.
5. Publish the rules that refuse direct access: `firebase deploy --only firestore:rules --project your-project-id`.

Use a different `FIRESTORE_NAMESPACE`, such as `staging`, for each copy of the app that shares a project. It defaults to `LEARNMATE_ENV`.

## Back up and restore

```bash
python -m learnmate.transfer status
python -m learnmate.transfer export backup.db
python -m learnmate.transfer export monday.db --backup 2026-01-26
python -m learnmate.transfer import backup.db --replace
```

An export also saves the uploaded files beside the database. An import checks what it stored, keeps the replaced data as a backup, and never changes the file you give it. Restart the service after an import.

To move existing data from the Windows app or an older server into hosted storage, import its `learnmate.db`.

## Tests

`tests/test_replica.py` covers restarts, handover, outages, repeated writes, upgrades, backups, and quota use. CI also runs the main cases against the Firestore emulator. To do that locally:

```bash
npx firebase-tools emulators:exec --only firestore --project learnmate-local "python -m unittest tests.test_replica"
```
