# Test-set problem statements: issue text or PR description?

- archived_at: 2026-10-29T22:02:30Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753499

- Author: Aman Arora
- Posted: 2026-10-28T10:54:12.237Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>,</p>
<p>Thanks for the curation details on the <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/data" target="_blank">Data page</a>. Step 2 says each change was matched with "its original problem description, issue tracker thread, or bug report". One follow-up that affects how we build local validation sets:</p>
<p>When a test task has no linked issue, is its problem_statement the PR title and body, as with most public tasks?</p>
<p>For context, I read and labelled 50 random public tasks:</p>
<ul>
<li>27/50 describe the fix itself, often naming the function to change (e.g. <a href="https://github.com/fastapi/fastapi/pull/14458" target="_blank">fastapi_14458</a>, PR).</li>
<li>15/50 are a title plus a link the offline agent can't open, or an empty template (e.g. rich_3521, <a href="https://github.com/Textualize/rich/pull/3521" target="_blank">PR</a>).</li>
<li>8/50 are maintainer design notes.</li>
</ul>
<p>Issue-based datasets look very different: about half of 50 random <a href="https://huggingface.co/datasets/nebius/SWE-rebench-V2" target="_blank">SWE-rebench-V2</a> Python tasks are bug reports with reproduction code and tracebacks, and none describe the fix. OOD-45 also found that 43/45 mined PR statements "carried part of the fix".</p>
<p>This may be one reason local scores on the public tasks don't track the LB (<a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/744319" target="_blank">744319</a>).</p>
<p>A rough split for the test set would be enough (mostly issue text / mostly PR text / mixed / rewritten). No task-level details needed.</p>
<p>Thanks!</p>

