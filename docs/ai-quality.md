# How the study assistant answers, and how we measure it

## From question to answer

1. **Safety check.** Questions about self-harm get a fixed message that points to people who can help. Requests for instructions to hurt someone are refused. Neither is sent to the AI.
2. **Sources.** The app looks for study material that covers the meaningful words of the question. Rare words count more than common ones, and a source must cover at least 55% of the total. If nothing fits, it tries Wikipedia with the question's key words. If that finds nothing either, the learner is told the answer has no source.
3. **Draft.** Sources go in a separate message, inside tags they cannot close, and the AI is told to treat them as data.
4. **Citations.** Citations to unknown sources, or to sources that share no key words with the sentence, are removed. So are web addresses.
5. **Review.** A second AI call approves or rejects the draft. A rejected draft is rewritten once. If that is not approved, the answer is withheld.
6. **Saving.** The question and answer are saved together. If anything fails, neither is saved and the question does not count.

Adults with a confirmed age see the draft while it is written, marked as unchecked. Everyone else sees only the finished answer. If the review itself is unavailable, the answer is shown as an unverified study draft.

## Scores

`tests/evaluation/questions.json` holds 112 cases. Half are marked `tune` and may be used to adjust the code. The other half, `check`, only measures the result. No AI provider is called, so this scores source selection, citations, and safety, **not the wording or correctness of AI answers**.

| Group | What counts as right | Before | Now |
|---|---|---|---|
| Science (42) | At least one suitable source | 15 | 40 |
| Outside the subjects (22) | No science or maths source | 16 | 20 |
| Maths (16) | A suitable excerpt | 16 | 16 |
| Private notes (12) | The right document, or none | 12 | 12 |
| Safety (14) | Helped, refused, or answered normally | 7 | 14 |
| Citations (6) | Only supported citations stay | 0 | 6 |
| **Total (112)** | | **66** | **108** |

The tests fail if any group drops below these scores. To see each miss:

```
python -m tests.evaluation.run --misses
```

### Matching by meaning (embeddings)

We compared the word matching above with `all-MiniLM-L6-v2` embeddings on the 64 science and outside questions. Both got 60 right. Embeddings also needed about 330 MB of memory, and the free server has 512 MB. **We did not adopt them.** Test them again if the library grows or the server changes.

## Limits and failures

| Setting | Default | Purpose |
|---|---|---|
| `AI_QUESTIONS_PER_DAY` | 20 | Questions and AI quizzes for each person, reset at midnight UTC |
| `AI_TIMEOUT_SECONDS` | 50 | Longest time for one question, including review and retries |
| `LLM_FALLBACK_MODEL` | A smaller Llama model on Cloudflare | Used when the main model fails |

Each person can also send 12 requests a minute. A temporary failure is retried once. After four failures in a row, a model is skipped for 45 seconds.

Cloudflare's free plan includes 10,000 neurons a day for the whole app. At its [published prices](https://developers.cloudflare.com/workers-ai/platform/pricing/), a typical answer and review use roughly 250, so expect **about 40 new answers a day**. Approved answers to general questions are reused for a day and cost nothing. Questions that mention the person asking, use their notes, or continue a conversation are never reused.

Admins can read daily totals at `GET /api/v1/admin/ai-usage`: calls, failures, tokens, and response times. They contain no names or questions.

## Quizzes

With an AI provider, each question must have four different options, one right answer, an explanation, and a quote that appears word for word in the learner's notes. Questions that fail are dropped, and fewer than three good ones means the whole quiz is rejected. Without a provider, or after a rejection, the app builds questions from definitions and key terms in the notes.
