# How much of the submission runtime is excluded as patch validation?

- archived_at: 2026-10-09T11:32:04Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743663

- Author: Łukasz Wodniakowski
- Posted: 2026-09-26T10:43:31.500Z
- Votes: 2

<p>I understand that the runtime shown for a Kaggle submission is the total wall-clock time, while the 12-hour agent limit includes sandbox setup but excludes patch validation.<br>
Is there any estimate of how much time patch validation typically takes across the full test set? I’m trying to understand roughly how much of the total submission runtime does not count toward the 12-hour limit, so I can estimate what total wall-clock runtime is still safe.</p>

## Comment 3528731

- Author: Ryan Holbrook
- Posted: 2026-09-26T11:24:41.307Z
- Votes: 1

<p>IIRC, patch validation takes around two hours if a patch is submitted for every task. If no patch is submitted for a task, then validation is skipped and that task just scores 0. A "no patch" submission only takes about ten minutes.</p>

## Comment 3528734

- Author: Łukasz Wodniakowski
- Posted: 2026-09-26T11:29:27.233Z
- Votes: 0
- Reply to: 3528731

<p>Thanks, that’s very helpful!</p>

