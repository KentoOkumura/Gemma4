# Practical lessons: keeping a Gemma 4 agent inside time and tool-call budgets (what we changed after a timeout)

- archived_at: 2026-10-26T10:24:22Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752511

- Author: Ali Hassan
- Posted: 2026-10-25T06:54:50.314Z
- Votes: 0

<p>Our first full run of the agent timed out, so we spent a day tightening it. Sharing the general lessons in case they save someone else a submission. None of this is specific to our entry.</p>
<ol>
<li><p>Budget for the slowest case, not the average. A run that usually finishes in a few minutes will still hit the limit on a hard task. Set the agent's own time limit comfortably below the scorer's charged limit, so it stops and returns a result instead of being killed.</p></li>
<li><p>Cap tool calls explicitly. Long exploratory loops are the usual cause of timeouts. A hard cap forces the agent to commit to an answer.</p></li>
<li><p>Drop moving parts you cannot afford. We removed a sub-agent because each hand-off cost time and added another place for a run to stall. If a component does not clearly pay for its latency, take it out.</p></li>
<li><p>Make the stopping rule part of the prompt. Tell the agent what a good-enough answer looks like and when to stop searching. Without that it keeps exploring.</p></li>
<li><p>Test the failure path. Run one deliberately slow task locally and confirm the agent returns something valid when it runs out of budget. A partial answer scores better than a timeout.</p></li>
<li><p>Change one thing at a time. When a run times out it is tempting to change several settings at once, but then you cannot tell which change helped.</p></li>
</ol>
<p>Thanks to the people sharing their experiments in the other threads here, they were useful. What budget settings and stopping rules have worked for others?</p>

## Comment 3544294

- Author: Ali Hassan
- Posted: 2026-10-25T06:58:25.353Z
- Votes: 0

<p>Free learning resources for the topics above:</p>
<p>Text:</p>
<ul>
<li>Anthropic, "Building effective agents": <a href="https://www.anthropic.com/engineering/building-effective-agents" target="_blank">https://www.anthropic.com/engineering/building-effective-agents</a> (simple, composable patterns versus complex frameworks)</li>
<li>Gemma 4 function calling with Hugging Face Transformers: <a href="https://ai.google.dev/gemma/docs/capabilities/text/function-calling-gemma4" target="_blank">https://ai.google.dev/gemma/docs/capabilities/text/function-calling-gemma4</a> (tool definitions, parsing tool calls, returning results)</li>
<li>Hugging Face Agents Course (free, hands-on): <a href="https://huggingface.co/learn/agents-course/en/unit0/introduction" target="_blank">https://huggingface.co/learn/agents-course/en/unit0/introduction</a></li>
</ul>
<p>Video:</p>
<ul>
<li>DeepLearning.AI, "Build agentic design patterns: reflection, tool use, planning, and multi-agent workflows": <a href="https://www.deeplearning.ai/courses/agentic-ai/" target="_blank">https://www.deeplearning.ai/courses/agentic-ai/</a> (the video lessons can be audited for free; quizzes and labs need a paid plan)</li>
</ul>
<p>If you know other good free resources on agent budgets, stopping rules or evaluation, please add them.</p>

