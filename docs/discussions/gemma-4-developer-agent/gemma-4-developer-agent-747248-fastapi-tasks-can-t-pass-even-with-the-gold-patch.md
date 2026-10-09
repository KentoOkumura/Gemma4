#  fastapi tasks can't pass even with the gold patch

- archived_at: 2026-10-09T11:32:02Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747248

- Author: Nur
- Posted: 2026-10-08T12:29:23.347Z
- Votes: 4

<h1>Scoring environment: pydantic fails to import (no <code>typing-inspection</code> wheel), so fastapi tasks can't pass even with the gold patch</h1>
<p>Hi all, and a question for the hosts.</p>
<p>While reproducing the scoring pipeline locally I found that the evaluation container, as defined by the public
harness, can't import pydantic. If I'm reading it right, almost every fastapi task is unsolvable, even with the
reference patch. That would also explain why the public LB is so compressed </p>
<h2>What the harness does (swegemma 0.2.7)</h2>
<ul>
<li>Verification runs in <code>docker/Dockerfile.public</code>, which is <code>python:3.13-slim</code> plus pytest and a few build backends.</li>
<li><code>container_setup._ensure_container_site_packages</code> → <code>_inspect_wheels_dir</code> → <code>_deduplicate_wheels</code> keeps the
<strong>highest py3.13-compatible version of each package</strong> in <code>wheels/</code> and unpacks those into
<code>/usr/local/lib/python3.13/site-packages</code>. That happens once, with the same set for every task.</li>
<li><code>sandbox/setup.py --fast-path</code> then adds the workspace through a <code>.pth</code> file. No dependencies are resolved per task.</li>
</ul>
<h2>The problem</h2>
<p><code>wheels/</code> contains <code>pydantic-2.13.4</code> and <code>pydantic_core-2.46.4</code>, but <strong>no <code>typing_inspection</code> wheel</strong>. pydantic ≥ 2.11
requires it, so any test that imports fastapi fails at collection:</p>
<pre><code>tests/test_x.py:1: in &lt;module&gt;
    from fastapi import FastAPI
fastapi/exceptions.py:5: in &lt;module&gt;
    from pydantic import BaseModel, create_model
.../site-packages/pydantic/errors.py:9: in &lt;module&gt;
    from typing_inspection.introspection import Qualifier
E   ModuleNotFoundError: No module named 'typing_inspection'
</code></pre>
<p>A second, smaller effect: <code>wheels/</code> also contains releases of the repos under test (fastapi, requests, httpx, rich).
Because those are unpacked into site-packages, which comes before the <code>.pth</code>-added <code>/workspace</code> on <code>sys.path</code>, some
tests import the bundled release instead of the patched repo (<code>src/</code>-layout requests, and httpx). A gold patch can
then have no effect (e.g. httpx_3672: <code>module 'httpx' has no attribute 'Stream'</code>).</p>
<h2>Gold-patch check on the 129 public tasks</h2>
<p>I applied each task's reference <code>patch</code> in a local copy of this setup (Python 3.13, newest wheel per package from the
provided <code>wheels/</code>, the harness's own setup and verification code):</p>
<table>
<thead>
<tr>
<th>repo</th>
<th>tasks</th>
<th>resolved with the gold patch</th>
</tr>
</thead>
<tbody>
<tr>
<td>fastapi</td>
<td>67</td>
<td>1</td>
</tr>
<tr>
<td>rich</td>
<td>48</td>
<td>39</td>
</tr>
<tr>
<td>requests</td>
<td>13</td>
<td>3</td>
</tr>
<tr>
<td>httpx</td>
<td>1</td>
<td>0</td>
</tr>
<tr>
<td><strong>total</strong></td>
<td><strong>129</strong></td>
<td><strong>43 (33%)</strong></td>
</tr>
</tbody>
</table>
<p>The one fastapi task that passes (fastapi_15661) is the one whose test doesn't import pydantic. Re-scoring my own
agent's patches in this setup gives ~12%, which matches my public LB score. So I believe this reflects what the real
scorer does, though I can't see it directly.</p>
<h2>Questions for the hosts</h2>
<ol>
<li>Is this intended?</li>
<li>If not, could <code>typing_inspection</code> be added to <code>wheels/</code>? Could the repo-under-test's own wheel be excluded from injection, or <code>/workspace</code> be put ahead of site-packages? Those two fixes would let gold patches pass again.</li>
<li>Will the private split be scored in the same environment as the public one, and will any fix be applied before the final deadline (and to already-submitted entries)?</li>
</ol>
<p>Happy to share more details or the exact reproduction steps. Thanks!</p>

## Comment 3535315

- Author: Haoyu Wang
- Posted: 2026-10-08T15:54:55.130Z
- Votes: 1

<p>Thank you for sharing this. I also have the same issue.
<a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, could you help with the questions? Many thanks…</p>

## Comment 3535279

- Author: Ahmad Hassan
- Posted: 2026-10-08T15:19:13.840Z
- Votes: 1

<p>I think this notebook can help you: </p>
<p><a href="https://www.kaggle.com/code/busyaprime/119-of-129-sound-the-gemma-4-grader-rebuilt" target="_blank">https://www.kaggle.com/code/busyaprime/119-of-129-sound-the-gemma-4-grader-rebuilt</a></p>

## Comment 3535419

- Author: Nur
- Posted: 2026-10-08T17:39:33.137Z
- Votes: 0
- Reply to: 3535279

<p>thank you! i also created a similar env but its still a problem if they use unknown environment for scoring. It's important to create a local gym before getting into the juicy stuff.</p>

## Comment 3535421

- Author: Nur
- Posted: 2026-10-08T17:42:07.910Z
- Votes: 0

<p>We need the exact wheel where all of the tests pass with a gold patch, or else we will moving kinda blind. 
Thank you regardless <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> I love this competition!</p>

