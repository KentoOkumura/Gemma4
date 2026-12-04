# Reference patches failing in the starter notebook — is this expected?

- archived_at: 2026-10-17T09:07:43Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749439

- Author: baharak Al
- Posted: 2026-10-14T22:03:09.752Z
- Votes: 1

<p>I've been working on my agent and testing it using the official starter notebook and swegemma evaluator. I noticed some unexpected failures and wanted to check whether I'm missing something in the setup.</p>
<p>To investigate, I ran 12 training tasks using their reference patches , without changing the evaluator or test logic.</p>
<p><strong>Only 4 out of 12 reference patches passed.</strong> The other 8 failed for reasons that seem related to the evaluation environment rather than the solutions themselves.</p>
<p>Here's findings:</p>
<ul>
<li><strong>FastAPI (2 tasks):</strong> Missing <code>inline_snapshot</code> dependency.</li>
<li><strong>Requests (2 tasks):</strong> Missing <code>pytest-httpbin</code> dependency.</li>
<li><strong>Requests (2 tasks):</strong> Tests import the system-installed <code>requests</code> instead of the repository code.</li>
<li><strong>HTTPX (1 task):</strong> Tests import the system-installed <code>httpx</code> instead of the repository code.</li>
<li><strong>Rich (1 task):</strong> The installed IPython/Pygments packages affect the expected test result.</li>
</ul>
<p>I'm using the same subprocess sandbox, Kaggle image and wheelhouse as the official starter notebook. From looking at the swegemma code, it seems the subprocess sandbox skips some package and dependency installation steps that the Docker version handles.</p>
<p>I have a few questions:</p>
<ol>
<li>Does the actual competition scoring use the same environment as the starter notebook?</li>
<li>Is it expected that some training tasks fail even with their reference patches?</li>
<li>Is there a recommended way to handle these dependency and package import issues while keeping evaluation consistent with official scoring?</li>
<li>I also noticed a reference to gemma4swe-wheelhouses but I can't access. Is that dataset supposed to be available to participants?</li>
</ol>
<p>I want to make sure I'm evaluating my agent correctly rather than spending time trying to fix issues that might just be related to the environment.</p>
<p>Happy to share my diagnostic notebook and logs if that helps.</p>
<p>Thanks</p>

