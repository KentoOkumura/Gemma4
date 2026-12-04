# Problem statements with PR descriptions without issue detail

- archived_at: 2026-10-17T09:08:11Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748919

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-13T15:19:05.242Z
- Votes: 0

<p>I have noticed that some of the tasks in the tasks.jsonl contain problem statement from the github's Pull Request page that closed the issue instead of the actual github issue page. In some cases, it is impossible to get the actual problem based on such PR description. Since the cloned repository at the <code>base_commit</code> does not have the GitHub issue data, the agent has no way of knowing what the real problem actually is.</p>
<p>**An Example: Task <code>rich_3944**</code></p>
<p>In the dataset, the problem statement for <code>rich_3944</code> is literally just this:</p>
<pre><code>fix fonts #3944

Fixes https://github.com/Textualize/rich/issues/3943
</code></pre>
<p>The actual issue (#3943) is about character cell width calculations for Nerd Fonts and Unicode codepoints, which requires a fix in <code>rich/cells.py</code>.</p>
<p>However, because the agent only sees "fix fonts" and cannot access the URL, it will likely search the codebase for the word "fonts" and fall into a trap—such as modifying Windows legacy "raster font" settings in <code>table.py</code> or <code>box.py</code>. There is absolutely zero context provided to help the offline agent zero in on the real issue. </p>
<p>Is this a mistake on how the dataset was scraped, or is there some expected way for the agent to solve these kinds of issues completely offline? Are there other tasks in the dataset that are described in terms of the PR rather than the original issue, in such a way that the issue to be fixed cannot be derived?</p>

## Comment 3538188

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-13T20:02:17.400Z
- Votes: 0

<p>Oh, I forgot - even the first task (fastapi_15661) is of that type!😀 (But elsewhere competition hosts has assured that teh private dataset has been fully validated..so, Lets hope tasks are not of this type in private dataset)</p>

