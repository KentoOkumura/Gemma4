# Request: let skill scripts reach the code-graph data

- archived_at: 2026-10-26T10:25:03Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751560

- Author: Alan Chen
- Posted: 2026-10-22T01:16:43.894Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> and team,</p>
<p>Custom tools go in skill scripts (#743573), but those run in the air-gapped sandbox, while <code>search_similar_code</code>, <code>get_code_neighbors</code> and <code>get_code_subgraph</code> run on the host against <code>graphs/</code> and <code>embeddings/</code>, which the sandbox doesn't get (HARNESS_README §4, §6.3). The model can call the graph tools; nothing it writes can.</p>
<p>Letting code compose tools is now a standard feature of production agent harnesses, and it would answer a good share of the tool-feature requests on this forum: edge direction, filters, output size, name resolution (#744577, #745731) all become things a participant writes for themselves.</p>
<p>Could either of these be supported?</p>
<ol>
<li>Mount the task's graph <code>.json</code> and embedding <code>.npz</code> read-only in the sandbox, at a documented path or env var. Data only, no host code reachable.</li>
<li>Let skill scripts call the declared graph tools, budget-gated like the model's calls.</li>
</ol>
<p>The graph can be rebuilt from the workspace; the embeddings can't (#748801).</p>
<p>Thanks!</p>

