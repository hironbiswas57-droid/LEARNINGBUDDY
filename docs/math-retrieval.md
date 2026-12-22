# Mathematics retrieval

The supplied `data/math_k12_to_college.json` contains generated prompt and completion pairs. LearnMate indexes eligible passages as **unverified reference material**. The original examples are not treated as authoritative facts or used to update model weights.

On startup, a content digest avoids reimporting an unchanged file. The importer splits examples into bounded passages and builds a SQLite FTS5 index. Mathematics queries are routed by topic, and retrieval requires a topical match in the passage itself. A focused excerpt is supplied to the tutor, with unrelated passages omitted. If no passage matches, the configured model can answer from its own knowledge and the response remains unverified.

The tutor asks the model to answer the specific question, check calculations and assumptions, and distinguish uncertainty. A reviewer checks the draft for relevance, factual and mathematical consistency. A rejected draft is revised once and withheld if the reviewer rejects it again. A missing or unavailable reviewer leaves the answer unverified. The default reviewer uses the same configured model, so this is a second model pass rather than independent proof of correctness.

The existing dataset-status endpoint reports the import. Conversation retrieval history records the selected mathematics record and passage numbers. The tutor requires a configured provider for generated answers. In mock mode it can show an unverified study excerpt.

## Provider setup

In Render, set these environment variables to use Cloudflare Workers AI. The [Cloudflare REST guide](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) explains how to obtain the account ID and token.

```text
CLOUDFLARE_ACCOUNT_ID=your Cloudflare account ID
CLOUDFLARE_API_TOKEN=your Workers AI API token
LLM_PROVIDER=cloudflare
LLM_MODEL=@cf/meta/llama-3.3-70b-instruct-fp8-fast
REVIEWER_MODEL=@cf/meta/llama-3.3-70b-instruct-fp8-fast
```

The token can also be supplied as `Learnmate_AI_API_key`. In Cloudflare mode the app constructs the account endpoint automatically and ignores `LLM_BASE_URL` and `LLM_API_KEY`. If the account ID or token is missing, the app serves its preview instead of making a provider request. Cloudflare's [free allocation](https://developers.cloudflare.com/workers-ai/platform/pricing/) has a daily limit. The review pass also consumes quota. Set `REVIEWER_MODEL` to a different compatible model if available.
