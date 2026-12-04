# budget warning from harness - can it be given for all tool responses?

- archived_at: 2026-10-26T10:24:11Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750490

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-18T13:57:10.191Z
- Votes: 0

<p>Currently, there is an automatic budget warning appended to tool responses when 80% of the tool budget is consumed. This is a very thoughtful feature in the harness that helps agents to become time conscious. </p>
<p>However, the warning is based only on tools consumed and not time. For difficult issues, some times 80% of time is consumed in first 30% of the tool calls but agents does not get a budget warning.</p>
<p>This feature has a tremendous impact that we have to decide on the tool budget so that agents get warning at right time - this is not always easy or feasible or efficient. </p>
<p>Though get_status is available, even if agents are instructed to invoke get_status periodically, they ignore that instruction most of the time.</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, is it possible to make the harness give budget warning for every tool response from the very start OR provide also a time-based budget warning at 80% of time budget (apart from tool basis)? </p>

