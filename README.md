# LearnMate

A free study workspace for school and university learners aged 13 and over. Ask about the part you do not understand, practise it, and study with other people.

**Try it:** [learningbuddy-eight.vercel.app](https://learningbuddy-eight.vercel.app/) or [learnmate-ai-fullstack.onrender.com](https://learnmate-ai-fullstack.onrender.com/). The free server sleeps when nobody uses it, so the first visit can take about a minute.

## What it does

- **Learn:** short courses with certificates, a study assistant that shows its sources, an answer library, and curious research.
- **Practise:** focus timer, quizzes, labs, study views (mind maps, flashcards, summaries), private PDFs, and small career tasks.
- **Together:** communities with posts and chat, and video study rooms for up to six people. Teens and adults are kept apart.
- **You:** goals, notifications, data export, and account deletion.

Visitors can look around without an account. It works on phones and with a keyboard, and it can be installed.

## Run it

You need Python 3.11 or newer and Node.js 22 or newer.

```sh
pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
python -m learnmate
```

Open <http://127.0.0.1:8000/>. In development there is a sample account: `demo@learnmate.ai` with the password `LearnMate123!`.

Without an AI provider the study assistant gives sample answers marked as unverified. To connect one, copy `.env.example` to `.env` and fill in the AI settings.

With Docker:

```sh
docker build -t learnmate .
docker run --rm -p 10000:10000 -e JWT_SECRET='a-long-random-secret' -v learnmate-data:/app/data learnmate
```

There is also a Windows app that works offline. Its installers are on the [releases page](https://github.com/hironbiswas57-droid/LEARNINGBUDDY/releases).

## Put it online for free

1. In Render, choose **New → Blueprint** and pick this repository. [`render.yaml`](render.yaml) sets up one free web service that serves everything.
2. Create a free Firebase project and set `FIRESTORE_CREDENTIALS`. **Without it, every account is lost whenever the server restarts.** [Data storage](docs/data-model.md) has the steps.
3. Set `LEARNMATE_BOOTSTRAP_ADMIN_EMAIL` and `LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD` to create the first admin.
4. Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` for the study assistant.

[`TODO.md`](TODO.md) lists what is still open for the live site. [Running the service](docs/operations.md) covers releases, rollback, monitoring, and capacity.

## Documentation

| For | Read |
|---|---|
| Changing the code | [Contributing](CONTRIBUTING.md), [architecture](docs/architecture.md), [API](https://learnmate-ai-fullstack.onrender.com/docs) |
| Running the service | [Operations](docs/operations.md), [data storage](docs/data-model.md) |
| Moderators | [Moderation guide](docs/moderation.md) |
| Privacy and security | [Personal data and how long it is kept](docs/privacy.md), [reporting a security problem](SECURITY.md) |
| The study assistant | [How answers are made and measured](docs/ai-quality.md), [maths sources](docs/math-retrieval.md), [teaching guide](docs/stem-teaching-guide.md) |
| The research behind it | [Problem, personas, and journeys](docs/research/problem-and-personas.md), [research atlas](https://learnmate-ai-fullstack.onrender.com/research) |

## Limits to know about

- Ages are stated by each person and not checked.
- Uploaded files are checked for type and size, but not for viruses.
- Only one server can run at a time, and free plans allow about 40 new AI answers a day for everyone together.
- Video calls connect people directly. Some school and office networks block that unless a TURN server is set up.
- Tutor booking and payments do not exist.

## Forks

Please use **New issue → Fork permission request** before forking. GitHub cannot hold a fork for approval, so a workflow only tells the owner after one is made. See the [licence](LICENSE).
