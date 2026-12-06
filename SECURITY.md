# Security and privacy

Use your own Last.fm API key locally. Do not send keys, shared secrets, passwords, session tokens or listening histories in issues, pull requests, screenshots or commits. The GUI masks the API key and does not persist it. Local settings retain the username and file paths outside the source tree. Results contain personal listening data and are not encrypted by the app.

If a key or shared secret is exposed, invalidate or replace it through your Last.fm API account (contact Last.fm support if needed). Removing a secret from the latest Git commit does not remove it from repository history.

For a security issue, use GitHub's private vulnerability reporting feature if enabled; otherwise request a private contact channel without posting exploit details or personal data publicly. Do not open a public issue containing credentials or raw personal data.

Before publishing, review `git status`, `git diff --cached` and all files selected for upload. `.gitignore` is a safeguard, not a guarantee: it does not protect files already tracked, renamed exports, or personal data pasted into source files.
