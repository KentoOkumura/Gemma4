# Local eval kit: 124/129 gold patches resolve locally, plus a one-cell fix for Kaggle notebooks (74 -> 105/129)

- archived_at: 2026-11-28T02:28:13Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762302

- Author: Yusuke Togashi
- Posted: 2026-11-27T13:24:07.407Z
- Votes: 0

<p>If you evaluate configs offline, check your gold patches first. In a plain Kaggle notebook only 74 of the 129 public gold patches resolve, because several test dependencies are missing there, so a correct agent patch can be scored as a failure.</p>
<p>I published the setup we used during the competition:
<a href="https://www.kaggle.com/datasets/yusuketogashi/gemma4-developer-agent-local-eval-kit" target="_blank">https://www.kaggle.com/datasets/yusuketogashi/gemma4-developer-agent-local-eval-kit</a></p>
<p>What is in it:</p>
<ul>
<li><p>kaggle/envfix_cell.py: one cell for Kaggle evaluation notebooks that installs the missing test dependencies offline. With it, 105/129 gold patches resolve on a CPU notebook. kaggle/demo_gold_check.ipynb runs all 129 with and without the cell (per-task results in kaggle/gold_check_results.csv). Kaggle keeps notebooks that use the competition data private until the end, so the notebook is in the dataset instead of the Code tab.</p></li>
<li><p>A local Docker setup where 124/129 gold patches resolve: per-task wheel selection from each snapshot's lock file, a "blackhole" network for requests' timeout tests, pinned flask/werkzeug, and a few more fixes. The README lists the 8 pitfalls.</p></li>
<li><p>A resumable task runner and an A/B comparison script.</p></li>
</ul>
<p>Two numbers that may save you submissions: the same zip scored between 8 and 12 of 58 on the public LB across our resubmissions, and the same local config resolved 7/30 and 4/30 on the same tasks. A 0.02 difference is one task.</p>
<p>No competition data, model weights or harness wheels are included. Feedback and corrections are welcome.</p>

