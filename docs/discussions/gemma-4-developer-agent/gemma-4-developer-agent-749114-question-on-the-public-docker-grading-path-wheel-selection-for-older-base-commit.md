# Question on the public Docker grading path: wheel selection for older base commits

- archived_at: 2026-10-17T09:08:05Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749114

- Author: Sylvite
- Posted: 2026-10-14T00:55:57.440Z
- Votes: 1

<p>Rebuilding the public setup (Dockerfile.public + wheels/ + swegemma’s Docker path) and grading a public fastapi task’s gold patch, the wheel injection picks the newest starlette in wheels/ (1.6.0). At the task’s base commit, FastAPI() then fails with Router.<strong>init</strong>() got an unexpected keyword argument 'on_startup'. Does the scorer pin per-task dependency versions (or use prebuilt per-task images), or is the newest-version selection what the scorer actually uses? Asking mainly to understand how well local grading matches the scorer.  <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> </p>

