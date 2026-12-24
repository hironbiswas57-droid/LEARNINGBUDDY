# Security

## Report a problem

Please do not open a public issue. Use **Security → Report a vulnerability** on GitHub. If that button is missing, open an issue that says only that you have a security report, and the owner will arrange a private way to send it.

Say what you did, what happened, and what someone could do with it. Use only accounts you made yourself, and do not open other people's data, overload the site, or keep anything you come across.

Only the version on the live site and the newest Windows release get fixes. This is a small volunteer project, so there is no reward and no promised response time.

## What protects people

- **Sessions:** the long-lived token is in a cookie that scripts cannot read. It changes on every use, and a copy that is used later ends the session.
- **Passwords:** stored as salted PBKDF2 hashes. Sign-in attempts are limited.
- **Pages:** only LearnMate's own scripts and styles run. Pages cannot be put inside other sites.
- **Teens and adults** cannot see or contact each other, based on the age each person states.
- **AI:** notes and web text are given to the model as data, and its answers cannot add links.
- **Dependencies** are locked and checked for known problems on every change.

## Known limits

- Uploaded files are not scanned for viruses.
- People in a video call can learn each other's network address, because calls connect them directly.
- Request limits are kept in memory and start again after a restart.
- The Windows installer is not signed.
