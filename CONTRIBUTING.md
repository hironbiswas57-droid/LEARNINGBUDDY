# Contributing

## Make a change

1. Branch from `main`, or ask for a fork with **New issue → Fork permission request**.
2. Keep to one topic. Start a bug fix with a test that fails.
3. Run the checks below.
4. Open a pull request into `main`. Say what changed for the people who use LearnMate, and how you checked it.

Merging to `main` puts the change on the live site once every check passes.

Never commit keys, `.env` files, or anything about a real learner. If you find a security problem, follow [SECURITY.md](SECURITY.md) instead of opening an issue.

## Checks

```sh
pip install -r requirements-dev.txt
python -m unittest discover -s tests -t .
ruff check learnmate tests desktop tools

cd frontend
npm run check                      # types and lint
npm test                           # unit tests
npm run build && npm run budget    # build, and check the size of a first visit
npm run e2e                        # a real browser against a real server
```

While you work on the workspace, run `npm run dev --prefix frontend` next to `python -m learnmate`.

| If you change | Then |
|---|---|
| An API route or its fields | Run `npm run types --prefix frontend`, then `UPDATE_CONTRACT=1 python -m unittest tests.test_contract`, and review the difference |
| Python packages | Edit the `requirements*.in` files and run `sh scripts/lock.sh` |
| The database | Add the next numbered file in `learnmate/migrations/`. Only add things, so the previous release still works and can be put back |
| Security headers | Change `learnmate/api/headers.py` and `vercel.json` together. A test compares them |
| How answers are chosen | Run `python -m tests.evaluation.run --misses`. See [how answers are measured](docs/ai-quality.md) |
| Something that runs on most requests | Run `python -m tools.loadtest` before and after |

## House rules

- **Safety:** anything people share must go through `services/policy.py`, so that teens and adults stay apart and blocks work. It must also be reportable.
- **Privacy:** logs and counts never hold names, messages, questions, or addresses.
- **Pages:** no inline scripts or styles in HTML, and nothing loaded from other sites. The security policy blocks both.
- **Screens:** each works with a keyboard, at 375 pixels wide, and passes the accessibility checks. Add new ones to `frontend/e2e/look.spec.ts`.
- **Free plans only:** a feature that needs a paid service must be optional.
- **Words:** short, plain, and about what the person can do.
