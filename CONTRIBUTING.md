# Contributing to LearnMate

Thanks for helping improve a learning platform built around curiosity, clear explanations, and active study.

## Development flow

1. Fork the repository or ask a maintainer for collaborator access.
2. Create a branch for one focused change.
3. Keep API keys, learner data, `.env` files, and private meeting details out of commits.
4. Open a pull request into `main` and describe the change and how you checked it.
5. Wait for the **Validate LearnMate / validate** build check and maintainer review before merging.

The pull request workflow compiles the Python API, installs the frontend from its lockfile, and builds the React workspace. Merges into `main` can trigger the connected Render deployment.

## Repository access and merge protection

Repository owners can invite collaborators in GitHub under **Settings → Collaborators** and assign the least access needed. Contributors without write access can use forks and pull requests. To require the CI gate, protect `main` in **Settings → Rules → Rulesets** (or **Branches**) and require pull requests plus the **Validate LearnMate / validate** status check. GitHub account invitations and repository rules are managed in GitHub; they cannot be granted by a source-code change.

## Local commands

```sh
python -m compileall -q learnmate
npm ci --prefix frontend
npm run build --prefix frontend
```
