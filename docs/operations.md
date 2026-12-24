# Running LearnMate

Everything here works on free plans: Render, Firebase Spark, Cloudflare Workers AI, Vercel, and GitHub Actions.

## How a release happens

1. A pull request runs the tests, the browser tests, and a check that the container starts and works. That container is built the same way as the live one, so it does the job of a staging site.
2. Merging to `main` runs the same checks again. Render then builds and starts the new version.
3. The new server loads the stored data. The old one stops accepting changes and hands over. For a few seconds, people who save something may see "LearnMate is updating".
4. Render tells GitHub, and **Check the live site** tests the new version. If something fails, it opens an issue.

To test any copy yourself:

```sh
python tools/smoke.py https://learnmate-ai-fullstack.onrender.com
```

### A separate staging site

Optional. Create a second free Render service from the same repository, with its own `JWT_SECRET` and `FIRESTORE_NAMESPACE=staging`. All free services in a Render workspace share 750 hours a month, so suspend it when you are done.

## Go back to an earlier version

1. In Render, open the service, then **Events**. Choose the last good deployment and **Rollback**.
2. Rolling back turns off automatic deployments. Turn them on again after the fix is merged.
3. Run the smoke test.

This was rehearsed for the current release: the previous version ran on a database that the new one had used, saved a change, and the new version read it afterwards.

It works only while the database version is the same. **If a release added a file to `learnmate/migrations/`, the older version refuses to start on the stored data.** Then either fix the problem in a new release, or restore a copy from before it ([how](data-model.md#back-up-and-restore)), which loses what people saved since.

The newest file there is `022_notification_links.sql`. Versions from before it cannot be rolled back to.

## When something is wrong

**Check the live site** runs after each release and every six hours. It opens an issue called "The live site needs attention" and closes it once all is well. GitHub turns off scheduled runs after 60 days without activity in the repository.

Admins can open **Service** in the workspace to see the last hour. The numbers are in memory, so they start again when the server sleeps or restarts.

| Reported | Look at | Likely cause |
|---|---|---|
| Not ready | Render's **Logs** | A missing setting (the log names it), or Firestore cannot be reached |
| `errors` | **Service → Where requests failed** | A bug in the newest release. Roll back |
| `slow` | **Service**, then Render's **Metrics** | More people than one free server can serve |
| `ai` | **AI review → AI use** | A wrong key, or the day's free allowance is used up. It resets at midnight UTC |
| `storage` | Render's logs, then Firebase's **Usage** | A wrong key, or the day's free quota is used up. **Do not restart the server:** it holds the only copy of the newest changes |

## How many people it can serve

`python -m tools.loadtest` simulates learners who open a screen every few seconds, save, chat, and ask questions of a stand-in AI.

With 200 people on a laptop, 95% of requests took 11 ms or less, against a goal of 500 ms, and nothing failed. The server used 28% of one processor, or about 3 ms for each request.

**Render's free server gets about a tenth of a processor.** By that measure it can handle roughly 30 requests a second, or about 70 people clicking around at once. That is an estimate, because the test did not run on Render, whose processor may be slower. Look at the times on the **Service** screen as use grows.

Other limits are reached sooner:

| Limit | Free allowance |
|---|---|
| New AI answers | About 40 a day for everyone |
| Saved changes | 18,000 batches a day. Copies slow down after half |
| Files | 700 MB for everyone, 60 MB for each person |
| Servers | One. More would need a shared database first |

## Settings

`.env.example` explains every setting. On Render they are under **Environment**.

| Setting | Needed for |
|---|---|
| `JWT_SECRET` | Starting at all. Render makes one. Changing it signs everyone out |
| `FIRESTORE_CREDENTIALS` | Keeping data after a restart |
| `LEARNMATE_BOOTSTRAP_ADMIN_EMAIL`, `…_PASSWORD` | The first admin. The password needs 12 characters. Existing accounts are never promoted, so use a new address. Once data is kept after a restart, sign in, change the password on the **Account** screen, and remove both settings |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | The study assistant |
| `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | Password reset emails |
| `WEBRTC_TURN_URL`, `WEBRTC_TURN_SHARED_SECRET` | Calls on strict networks |
| `TRUSTED_PROXIES` | Limits for each visitor. `private,cloudflare` is right for Render |
| `VAPI_PUBLIC_KEY`, `VAPI_ASSISTANT_ID` | The voice guide. It works only on the Render address, and loosens the page security policy |
| `FILE_STORAGE_MB`, `FILE_STORAGE_PER_PERSON_MB` | Changing how much space files may take: 700 for everyone and 60 for each person |

If a key leaks, make a new one at its service, update Render, then delete the old one.

## Windows releases

Push a tag such as `v1.2.0`. GitHub builds the installer and publishes it. To try a build without publishing, run **Build LearnMate installers** by hand.
