# Personal data and how long it is kept

What LearnMate stores, who else receives it, and when it goes. This describes the software. It is not a legal privacy notice, and nobody has reviewed it as one.

## What is stored

| Data | Kept until |
|---|---|
| Email, name, password hash, age group | The account is deleted |
| Courses, goals, focus time, quizzes, labs, study views | The account is deleted |
| Study assistant conversations | The person deletes them, or the account |
| PDFs and their text | The person deletes them, or the account |
| Posts, comments, messages, and shared files | The account is deleted |
| Sessions | They expire, after 14 days without use |
| Password reset links | 30 minutes |
| Files uploaded but never shared | One hour |
| Call setup messages | 10 minutes. Sound and video are never stored |
| Notes from study rooms | The account is deleted. Only the person who wrote them can read them |
| Room transcripts | The account is deleted. Everyone in the room must agree first. People who were there can read them after the room ends |
| Questions asked per day, as a number | 30 days |
| Read notifications | 90 days |
| Safety reports and decisions | No limit yet |
| Daily copies of the database | Up to seven saved days |

**So deleted data can remain in the daily copies for about a week, or longer if the app is hardly used.**

People can download everything their account holds, and delete the account, on the **Account** screen. Safety reports about them stay, without a link to them. The copy of what was reported stays too.

## In the browser

One cookie keeps people signed in. Scripts cannot read it. It ends with the browser session unless the person chose **Keep me signed in**. The browser also stores the person's name and email until they sign out or close the tab, pages for offline use, and a key that signs shared files. There is no advertising or tracking.

## Who else receives data

| Service | What it gets | When |
|---|---|---|
| Render | All traffic and the running database | Always. It hosts the server |
| Google Firebase | A copy of the database and files | When `FIRESTORE_CREDENTIALS` is set |
| Vercel | Traffic to its address | When people use the Vercel address |
| Cloudflare Workers AI, or another AI provider | The question, earlier messages in that conversation, and excerpts from sources. Private notes only if the learner includes them. No name or email | When someone asks a question or makes an AI quiz |
| Wikipedia | A few key words of a question | When the study library has no match |
| Google STUN | The person's network address | During video calls |
| Others in a call | The person's network address, sound, and picture | During video calls |
| Tally | What is typed in its form | Only if the feedback form is used |
| Slack, Airtable | Slack: that feedback arrived. Airtable: feedback text, and PDF titles and topics | Only if set up |
| Vapi | Voice | Only if the voice guide is set up and used |

## In the logs

One line for each request: its kind, result, and time. No names, addresses, questions, or messages. Error counts for admins name the kind of error and the screen. Render and Vercel keep their own logs, which may include network addresses.

## Before many teens use it

Decide these with someone qualified in the countries where learners live:

- whether parents must agree, and from what age
- a privacy notice that learners can understand
- how long to keep safety reports
- agreements with the services above
- who answers requests about personal data
