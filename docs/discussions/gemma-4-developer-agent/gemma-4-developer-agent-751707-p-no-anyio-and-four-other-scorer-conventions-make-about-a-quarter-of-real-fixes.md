# -p no:anyio and four other scorer conventions make about a quarter of real fixes unpassable

- archived_at: 2026-10-29T22:02:41Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751707

- Author: Hersh Mittelman
- Posted: 2026-10-22T15:01:25.535Z
- Votes: 0

<p>While building an external validation set for this competition, I ran real post-release fixes from 38 Python libraries through the verification conventions swegemma 0.2.x uses (pytest.ini overwrite, root conftest header, <code>-p no:anyio</code>, every <code>.py</code> file in <code>test_patch</code> as a target, no network). In 277 of 1,143 cases (24%), the <strong>reference fix fails verification only because of one of those conventions</strong>. The other 111 reference fixes that fail, fail under the repository's own settings too, so they are not counted.</p>
<p>The five causes:</p>
<ul>
<li><strong><code>-p no:anyio</code> alone</strong> (79 cases): all 54 starlette fixes that pass natively, and 25 of 43 uvicorn fixes. Their test clients request the anyio plugin's fixtures (<code>anyio_backend</code>, <code>anyio_backend_name</code>). With that one flag removed and everything else unchanged, all 79 pass.</li>
<li><strong>The pytest.ini overwrite</strong> (101 cases): it drops repository settings such as <code>asyncio_mode = auto</code> and plugin registrations (anyio's own suite, litestar, strawberry, parsel). The same patches pass with the repository's pytest configuration.</li>
<li><strong>Non-test files as targets</strong> (65 cases): black adds test cases as <code>.py</code> data files under <code>tests/data/cases/</code>, and click and loguru add helper modules under <code>tests/</code>. Because every <code>.py</code> file in <code>test_patch</code> becomes a target, pytest imports them as test modules and collection fails or finds no tests.</li>
<li><strong>A required test skipped on Linux</strong> (24 cases): swegemma 0.2.11 counts a skipped required test as a failure, so a fix whose new test is platform-skipped can never pass.</li>
<li><strong>A JUnit report over 10 MiB</strong> (8 cases, python-multipart): the harness reads the report back through the sandbox's 10 MiB output cap, gets a truncated file and marks the task unresolved even when every test passed.</li>
</ul>
<p>What it means here: if the hidden tasks were checked with the same harness before release, tasks from codebases that test through anyio or rely on their own pytest configuration were filtered out of it; if any were not, no agent patch can pass them. For agents, the practical lesson is not to rely on a repository's pytest configuration or async plugins when writing a reproduction.</p>
<p>Per-task records and the audit script are in the FreshSWE-Py dataset (663 validated post-release tasks from 33 repositories, in this competition's file layout): <a href="https://www.kaggle.com/datasets/moshegolderson/freshswe-py" target="_blank">https://www.kaggle.com/datasets/moshegolderson/freshswe-py</a> · reproduction notebook: <a href="https://www.kaggle.com/code/moshegolderson/freshswe-py-reproduce" target="_blank">https://www.kaggle.com/code/moshegolderson/freshswe-py-reproduce</a> · score your own patches: <a href="https://www.kaggle.com/code/moshegolderson/freshswe-py-score-your-patches" target="_blank">https://www.kaggle.com/code/moshegolderson/freshswe-py-score-your-patches</a>. Happy to share the exact task list with the organizers if useful.</p>

## Comment 3546833

- Author: João Paulo
- Posted: 2026-10-29T20:04:22.753Z
- Votes: 0

<p>One more variant of the "skipped required test" issue, on the public task rich_3486: the gold patch is marked unresolved even though nothing fails (20 passed, 1 skipped). The test patch adds test_traceback_finely_grained (Python ≥ 3.11) and test_traceback_finely_grained_missing (skipped on ≥ 3.11). <em>node_matches_requirement also matches on short_node.startswith(req_base + '</em>'), so the skipped …_missing sibling counts as a non-passing match for the required test_traceback_finely_grained, and the task fails. This happens even with an explicit FAIL_TO_PASS. Exact matching first (prefix only for parametrized […] ids) would fix it.</p>

