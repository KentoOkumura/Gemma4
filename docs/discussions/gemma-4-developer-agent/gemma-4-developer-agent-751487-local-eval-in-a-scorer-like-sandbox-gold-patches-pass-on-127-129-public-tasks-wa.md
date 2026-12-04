# Local eval in a scorer-like sandbox: gold patches pass on 127/129 public tasks (was 52)

- archived_at: 2026-10-29T22:02:47Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751487

- Author: Zbigniew Kirchner
- Posted: 2026-10-21T20:32:20.000Z
- Votes: 13

<p>If you evaluate your agent in a Kaggle notebook, your local score may be much lower than it should be because of environment mismatches. I ran every reference (gold) patch through the official swegemma grader in a plain notebook, and only <strong>52 of 129</strong> tasks passed (fastapi: 10 of 67).</p>
<p>I rebuilt a scorer-like sandbox inside a notebook, based on the published Dockerfile.sandbox: a clean venv, pytest, the competition wheels, and the missing test packages. With this setup, gold patches now pass on <strong>127 of 129</strong> public tasks. The remaining 2 tasks appear internally inconsistent because their required tests have opposite skip conditions.</p>
<table>
<thead>
<tr>
<th></th>
<th>plain notebook</th>
<th>scorer-like</th>
</tr>
</thead>
<tbody>
<tr>
<td>fastapi</td>
<td>10 / 67</td>
<td>66 / 67</td>
</tr>
<tr>
<td>rich</td>
<td>39 / 48</td>
<td>47 / 48</td>
</tr>
<tr>
<td>requests</td>
<td>3 / 13</td>
<td>13 / 13</td>
</tr>
<tr>
<td>httpx</td>
<td>0 / 1</td>
<td>1 / 1</td>
</tr>
</tbody>
</table>
<p>Notebook: <strong>Gemma 4 Agent: Do Gold Patches Pass Locally?</strong> in <a href="https://www.kaggle.com/zbigniewkirchner/code" target="_blank">https://www.kaggle.com/zbigniewkirchner/code</a></p>
<p>Wheels: <a href="https://www.kaggle.com/datasets/zbigniewkirchner/gemma-4-agent-local-eval-wheels" target="_blank">https://www.kaggle.com/datasets/zbigniewkirchner/gemma-4-agent-local-eval-wheels</a></p>
<p>Pythons: <a href="https://www.kaggle.com/datasets/zbigniewkirchner/gemma-4-agent-local-eval-pythons" target="_blank">https://www.kaggle.com/datasets/zbigniewkirchner/gemma-4-agent-local-eval-pythons</a></p>
<p>A few old public tasks need period-correct versions (e.g. Pygments for 7 rich tasks). The CSV marks them, so the calibration stays transparent.</p>

## Comment 3545535

- Author: medoHamza95
- Posted: 2026-10-27T13:30:39.980Z
- Votes: 0

<p>Hi Zbigniew, thanks a lot for sharing this scorer-like sandbox, it's very useful. Could you tell us under which licence your two notebooks and the "gemma-4-agent-local-eval-wheels" / "gemma-4-agent-local-eval-pythons" datasets can be reused? We'd like to apply the same approach for local evaluation only (nothing from them goes into a submission). Also, were the wheels and Python builds taken unmodified from PyPI / python.org? Thanks!</p>

## Comment 3545548

- Author: Zbigniew Kirchner
- Posted: 2026-10-27T14:12:46.650Z
- Votes: 0
- Reply to: 3545535

<p>Thanks! My two notebooks are under Apache 2.0, and so is my own file in the datasets (<code>gold_patch_check.csv</code>). Everything else is unmodified and keeps the licence of its source. Wheels from PyPI, Python builds from <a href="https://github.com/astral-sh/python-build-standalone/releases/tag/20261013" target="_blank">https://github.com/astral-sh/python-build-standalone/releases/tag/20261013</a>.</p>

## Comment 3542601

- Author: Ahmed Awelkair
- Posted: 2026-10-22T06:06:22.807Z
- Votes: 0

<p>It was clear that subprocess (local) uses python 3.12.13 and the Docker image's used python 3.13. Docker was the default though according to the HARNESS_README.md.
So do you think our kaggle submissions are just using the subprocess as the sandbox?</p>

## Comment 3542900

- Author: Zbigniew Kirchner
- Posted: 2026-10-22T16:25:49.447Z
- Votes: 1
- Reply to: 3542601

<p>Good question. I don't know whether Kaggle submissions use Docker or subprocess as the sandbox.</p>
<p>My goal wasn't to claim an exact match with the scorer, but to make local evaluation more reliable. In a plain notebook only 52 of the 129 public gold patches pass, and in my calibrated scorer-like sandbox 127 do. That's why I changed my wording from "matches the scorer" to "scorer-like": I don't want to suggest I know which sandbox the official evaluator uses.</p>
<p>Either way, when the gold patches pass, a failure in your local run is about the agent, not the environment. That makes comparisons between agent configs much more trustworthy.</p>

## Comment 3542922

- Author: Ahmed Awelkair
- Posted: 2026-10-22T16:45:21.237Z
- Votes: 1
- Reply to: 3542900

<p>Cool thanks for sharing!!</p>

