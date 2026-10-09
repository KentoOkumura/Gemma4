# FastApi tasks fail even with the gold patch, typing_inspection seems to be missing

- archived_at: 2026-10-09T11:32:01Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/744370

- Author: Vivek K N
- Posted: 2026-09-29T15:39:00.921Z
- Votes: 3

<p>Hi all,</p>
<p>I was going through the tasks to see which ones can actually pass in the local harness. For each task I skipped the agent and used the local harness to apply the reference patch that's included in tasks.jsonl in the competition data, then ran the tests.</p>
<p>All <strong>19 fastapi</strong> tasks I have locally failed this way. The tests don't even start. They crash while loading, because <strong>pydantic 2.13.4</strong> is installed but <em>typing_inspection</em> (which pydantic 2 needs) isn't in the wheels folder. So <strong>importing pydantic fails, fastapi fails with it, and pytest stops at collection</strong>. As far as I can tell my wheels match the competition data, so I think it's the same on the Kaggle side.</p>
<p>If that's right, nobody can solve the fastapi tasks at the moment, even with a perfect fix. That's around half of the 129 tasks.</p>
<p>I also saw a few other tasks fail with the gold patch. Some of the requests tasks complain about a recursive httpbin fixture. Some rich tasks produce output that doesn't match the expected text in the tests, which looks like a pygments version difference.</p>
<p>A couple of questions for the team:</p>
<ol>
<li>Could you confirm whether the scoring environment has the same problem?  </li>
<li>If it does, is there a plan to fix it, or should we treat these tasks as unsolvable?
Also, if an agent notices the missing package and works around it by adding it into its own patch, would that be allowed, or would it count as breaking the rules? I'd rather ask now than find out at the end.</li>
</ol>
<p>Thanks!</p>

## Comment 3530179

- Author: Oleksii Zhukov
- Posted: 2026-09-29T17:57:31.170Z
- Votes: 1

<p>I see the same, and it matches what I found when I ran every gold patch through the official harness (<code>Evaluator.evaluate_task</code> with the agent replaced by the patch) on 2026-09-25. Might have been updated.</p>
<ul>
<li><p>In <strong>Docker</strong>: fastapi: 63 tasks fail at import, exactly as you describe: pydantic 2.13.4 arrives without <code>typing_inspection</code>. As far as I can tell, the harness unpacks the newest version of each small wheel straight into site-packages without resolving dependencies, which is how pydantic loses one. <code>dirty_equals</code> and <code>inline_snapshot</code>, which many fastapi tests import, are missing too.</p></li>
<li><p>In <strong>Kaggle's notebook image</strong> with the subprocess sandbox behaves differently. It ships pydantic 2.12.3 with typing-inspection 0.4.2, so fastapi imports work there, and 71 tasks pass with their gold patch (42 rich, 29 fastapi). The remaining fastapi failures there are the missing <code>inline_snapshot</code> and <code>dirty_equals</code> helpers. requests and httpx can't be tested there because of their src layout.</p></li>
</ul>
<p>The leaderboard tasks come from private repositories, so this mainly distorts local CV. But if the scorer stages dependencies the same way, some hidden tasks could fail for the same reason whatever the agent does. It would be great if the hosts could confirm how dependencies are installed for the hidden tasks.</p>

## Comment 3530187

- Author: Ryan Holbrook
- Posted: 2026-09-29T18:25:19.877Z
- Votes: 1
- Reply to: 3530179

<p>I can confirm that the hidden tasks validate at 100% with a "gold patch" submission.</p>

## Comment 3530263

- Author: Ritwika Kancharla
- Posted: 2026-09-29T20:56:51.750Z
- Votes: 2
- Reply to: 3530187

<p>Could you please fix the training data, inline snapshots are missing in a lot of the fastapi tasks. </p>

## Comment 3533848

- Author: Yuankun Zou
- Posted: 2026-10-06T22:17:37.503Z
- Votes: 0
- Reply to: 3530187

<p>Could you please also verify that the "gold patch" are deducible locally? </p>
<p>It seems like in the training data, some tests anticipate the model to write function/module under name that is never mentioned, or other edits that are completely not even hinted in the repo or the problem statement.</p>
<p>Also there are cases where the model is given an issue link, but the sandbox is offline.</p>

