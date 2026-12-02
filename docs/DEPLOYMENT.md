# Deploying the prototype (Streamlit Community Cloud, free)

1. Make sure tests pass: `python -m pytest -q`
2. Push to `main` on GitHub (repo can stay private).
3. Go to https://share.streamlit.io, sign in with the GitHub account that owns the repo, allow access to private repos when it asks.
4. **Create app** -> repo `bhaveenthank/IMMUNEX`, branch `main`, main file `app.py`, Python 3.12 (Advanced settings).
5. Deploy. First build takes a few minutes (OR-Tools is big).
6. App settings -> Sharing -> make it public ("This app is public and searchable" off is fine, just "anyone with the link").
7. Open the link in a private/incognito window, not logged in. Click through: Simulation Lab -> inject hidden transfer -> +4 hours twice -> send order (A12, 50) -> Investigation Centre -> GIRA Planner -> start session -> count -> finish -> Reconciliation -> approve as supervisor.
8. Put the link in `SUBMISSION_README.md` and the report.
9. Free apps go to sleep when idle. Open it once right before the judging window and keep the video + source zip as fallback.

Notes
- Each browser session gets its own demo warehouse, nothing is shared between reviewers.
- Use the sidebar to move between pages. Reloading the browser starts a fresh demo warehouse (by design).
- Don't upload real warehouse data to the public app.
