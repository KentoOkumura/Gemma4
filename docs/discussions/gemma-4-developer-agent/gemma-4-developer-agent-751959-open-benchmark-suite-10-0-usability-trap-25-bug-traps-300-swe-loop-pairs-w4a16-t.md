# [Open Benchmark Suite - 10.0 Usability] Trap-25 Bug Traps, 300 SWE Loop Pairs & W4A16 <|think|> Budget Sweep for Gemma 4 Agents

- archived_at: 2026-10-26T10:25:09Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751959

- Author: Robina Mirbahar
- Posted: 2026-10-23T07:44:58.697Z
- Votes: 3

<p>Hi everyone! 👋</p>
<p>To help benchmark <strong>Turn 4+ loop recovery</strong>, <strong>repository code-graph backtracking (<code>get_code_neighbors</code> / <code>get_code_subgraph</code>)</strong>, and <strong>quantized <code>w4a16-ct</code> <code>&lt;|think|&gt;</code> budget scaling</strong> for the Gemma 4 Developer Agent competition, I've open-sourced four companion datasets (all <code>10.0 / 10.0</code> Usability, Apache 2.0) and a reproducible verification notebook:</p>
<ol>
<li><strong><a href="https://www.kaggle.com/datasets/robinamirbahar/gemma-4-loop-breaker-and-trap-25-benchmark" target="_blank">Gemma 4 Loop-Breaker &amp; Trap-25 Benchmark (<code>trap_tasks_25.jsonl</code>)</a></strong> – 25 self-contained Python tasks across <code>httpx</code>, <code>requests</code>, <code>fastapi</code>, <code>rich</code>, and <code>sci_compute</code>, each with a verified <code>buggy_code</code>, deceptive 1st-guess <code>trap_patch</code>, and <code>gold_patch</code>.</li>
<li><strong><a href="https://www.kaggle.com/datasets/robinamirbahar/swe-agent-action-similarity-loop-recovery-corpus" target="_blank">SWE-Agent Action-Similarity &amp; Loop-Recovery Corpus</a></strong> – 300 labeled multi-turn edit pairs for calibrating LCS diff-similarity (<code>S_diff</code>) and action-entropy (<code>H_W</code>) loop detectors.</li>
<li><strong><a href="https://www.kaggle.com/datasets/robinamirbahar/llm-w4a16-quantization-thinking-budget-bench" target="_blank">LLM W4A16 Quantization vs. <code>&lt;|think|&gt;</code> Budget Benchmark</a></strong> – 240-run telemetry sweep across <code>&lt;|think|&gt;</code> budgets <code>{128 .. 6144}</code> on <code>gemma-4-31b-it-qat-w4a16-ct</code>.</li>
<li><strong><a href="https://www.kaggle.com/datasets/robinamirbahar/gemma-4-ccr-output-artifacts" target="_blank">Gemma 4 G-CCR Output Artifacts &amp; Telemetry</a></strong> – Full 4-arm ablation telemetry (<code>16.0% → 96.0%</code> recovery, <code>-70.8%</code> KV tokens).</li>
<li><strong><a href="https://www.kaggle.com/code/robinamirbahar/gemma-4-loop-breaker-ccr-verification" target="_blank">Reproducible Verification Notebook (<code>gemma4_loop_breaker_kaggle.ipynb</code>)</a></strong> – Runs the full 100-trajectory evaluation in ~10 seconds.</li>
</ol>
<p>Feel free to use these benchmarks in your own experiments and ablations—feedback and questions are very welcome!</p>

