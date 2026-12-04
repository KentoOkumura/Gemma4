# SFT / distillation LoRAs on Gemma 4 31B: loss falls a lot, solve rate doesn’t move. What would you try next?

- archived_at: 2026-10-29T22:02:53Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751596

- Author: Munal Singh
- Posted: 2026-10-22T05:40:02.089Z
- Votes: 3

<p>Hi all. We've trained several LoRAs for this harness and none beats our prompt-only baseline on paired local evals. We'd value advice from anyone who has worked on agent fine-tuning, trajectory distillation or preference optimization for SWE tasks.</p>
<h2>Setup and constraints</h2>
<ul>
<li><code>gemma-4-31b-it-qat-w4a16-ct</code>. Our agent v11 is a contract-first-style prompt plus a line-number edit skill; it's prompt and tools only, no training.</li>
<li>Per task: 28 tool calls and 8 minutes. Total: 12 hours for all hidden tasks.</li>
<li>Training: LoRA r16, alpha 32, lr 1e-4, 1 epoch, Keras on TPU v5e-8, exported to PEFT.</li>
<li>Serving cost: in our measurements, enabling any LoRA adds about 15-20% time per call (decode about 1.3x slower). An adapter therefore has to beat the baseline by enough to pay for a shorter per-task budget.</li>
<li>Eval: the official evaluator, paired on the same tasks. 73 gradable public tasks plus a 25-task held-out exam (98 total). A3 got 4 runs per task.</li>
<li>Noise: identical files have scored anywhere from 7 to 13 of 58 on the public leaderboard (public evidence notebook), so we judge by paired local tests, not leaderboard runs.</li>
</ul>
<h2>Results (98 held-out tasks; v11 solves 38)</h2>
<p><strong>A1:</strong> 314 Qwen3-Coder-480B runs (nebius SWE-rebench OpenHands), converted to our tools, with each step's reasoning rewritten by Gemma itself (845 trained steps).</p>
<ul>
<li>Solved 31. Vs v11: won 2, lost 9.</li>
</ul>
<p><strong>A2:</strong> A1 + 2,000 DeepSeek-V4-Flash runs (nvidia/Open-SWE-Traces), converted 1:1 with the teacher's own reasoning (19K trained steps, 5.3M tokens).</p>
<ul>
<li>Train loss 1.0 -&gt; 0.42. Solved 37. Vs v11: won 5, lost 6.</li>
</ul>
<p><strong>A3:</strong> DeepSeek only: 1,976 runs that fit 16K tokens <em>whole</em>, so every example ends with its edit and submit (1,538 tasks, 587 repos).</p>
<ul>
<li>Train loss 1.4 -&gt; 0.40 (base model 2.13 on the same rows). Solved 31 . Vs v11: won 3, lost 4.</li>
<li>Evaluated with a 7-minute cap (what it would ship with) vs v11's 8, so part of its gap may be the cap.</li>
</ul>
<p>Earlier LoRAs on Gemma's own solved runs (rejection sampling, one run per task) also tied or lost. Leaderboard: prompt-only agents 0.15-0.17; A2 0.12.</p>
<h2>What the failures actually are</h2>
<p>We matched v11's 41 failed runs on the 73 public tasks against gold edit locations (LocBench-129 labels by muhammedidris28, thanks!):</p>
<ul>
<li>Edited within 20 lines of the gold change, but the fix was wrong: <strong>18</strong></li>
<li>Opened the gold file, never edited (ran out of calls or time): <strong>11</strong></li>
<li>Edited only other files: <strong>7</strong></li>
<li>Edited the gold file, far from the change: <strong>3</strong></li>
<li>Never found the gold file: <strong>2</strong></li>
</ul>
<p>Median call at which the gold file first appears: <strong>2</strong>.</p>
<p>So localization is mostly solved. The failures are <strong>wrong fixes in the right place</strong> and <strong>never committing to an edit</strong>. Imitating a stronger model's successful runs on other repos lowers loss, but hasn't changed either one.</p>
<h2>Questions</h2>
<ol>
<li><strong>Has anyone gotten a held-out gain from SFT/LoRA on this harness?</strong> If so, what data: teacher runs, self-generated, synthetic? And how many examples?</li>
<li><strong>On-policy RFT/DPO.</strong> Our next plan is to sample v11 4-8 times per task on ~300 training tasks, keep the tasks it solves only sometimes, then train on its own wins (RFT) and on win/loss pairs from the same task (DPO). Is a few hundred pairs enough to matter for a 31B model?</li>
<li><strong>Pairs for a stateful agent.</strong> Would you compare whole trajectories, or branch several continuations from a shared prefix (same repo state) and prefer the one that ends in a passing patch? The second keeps pairs comparable, but costs more rollouts.</li>
<li><strong>Teacher data format.</strong> Did you train on the teacher's own reasoning or rewrite it in the student's voice? Did whole runs vs truncated runs matter for you?</li>
<li><strong>Hyperparameters vs data.</strong> Rank, epochs, learning rate, LoRA scale (alpha/r = 2 for us): has changing these ever turned a null result into a gain for you, or is data the bottleneck?</li>
</ol>
<p>Any pointers to papers or working recipes for preference optimization on tool-using coding agents are very welcome. Thanks!</p>

## Comment 3542584

- Author: Yurnero
- Posted: 2026-10-22T05:44:14.010Z
- Votes: 1

<p>Have you tried measuring how much time your model spend on locating vs actually editing?</p>

## Comment 3542590

- Author: Munal Singh
- Posted: 2026-10-22T05:51:44.627Z
- Votes: 0
- Reply to: 3542584

<p>Thanks! In our v11 runs (73 public tasks), the right file usually shows up by call 2, but the first edit doesn’t come until around call 12–13, so about 10 of our 28 calls go to reading before editing. In 11 of our 41 failures it found the right file and never edited at all, and about a third of runs hit the 8-minute cap. I haven’t timed it in seconds yet but will. Did you find most of the gain comes from editing earlier and spending the rest of the budget on edit/test loops?</p>

