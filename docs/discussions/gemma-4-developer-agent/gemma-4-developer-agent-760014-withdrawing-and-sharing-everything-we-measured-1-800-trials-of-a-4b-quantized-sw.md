# Withdrawing, and sharing everything we measured: 1,800+ trials of a 4B quantized SWE agent (best custom 15/114 vs zero-think baseline 16/114)

- archived_at: 2026-11-28T02:29:20Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014

- Author: Japan OpenData Lab
- Posted: 2026-11-18T01:06:31.230Z
- Votes: 23

<p>Hi everyone — we're Japan Open Data Lab. After 1,800+ evaluation trials across 9 system generations, we've decided to withdraw from this competition, and we'd rather publish our measurements than let them sit in a drawer. Everything below is aggregate results and findings only — no task-level data, no patches, no submission code.</p>
<p><strong>Setup.</strong> Gemma 4 E4B (W4A16 quantized, instruction-tuned) as a single autonomous SWE agent in a fully offline, time-limited container (vLLM + Google ADK, 300–355s per task). Our internal sound evaluation set: 114 tasks (a 70-task development set from FastAPI/requests/httpx, plus a 44-task unseen holdout from Textualize/rich, kept fully isolated from tuning and training data).</p>
<h2>Score progression (solved out of 114)</h2>
<ul>
<li>Organizer reference, E2B zero-think: 5 (4.4%)</li>
<li>Organizer baseline, E4B think=4096: 10 (8.8%)</li>
<li>Organizer baseline, E4B zero-think: <strong>16 (14.0%)</strong></li>
<li>Sprint 2B, single LoRA, think=1024: 12 (10.5%)</li>
<li>Sprint 2B, multi-LoRA serial (Solver+Critic): 13 (11.4%)</li>
<li>Sprint 3, multi-LoRA serial + guards, 10-run mean: 12.90 (11.3%), range 11–15, SD 1.52</li>
<li>Sprint 4, pure base (no LoRA), serial + AST checks: 14 (12.3%), holdout 6/44 (13.6%, best on holdout)</li>
<li>Sprint 6, custom engine, zero-think single-stage: 12 (10.5%); zero-think serial: 13 (11.4%)</li>
<li>Sprint 7, balanced think 768/1024, serial, pure base: <strong>15 (13.2%) — our best custom system</strong></li>
<li>Sprint 8, calibrated (think 640/1024, output cap 2560): 14 (12.3%), zero timeouts, fewest empty patches (6), fastest (89.0s avg)</li>
<li>Sprint 9, 3-stage Arbiter: 13 (11.4%)</li>
</ul>
<h2>Six findings</h2>
<p><strong>1. Longer thinking actively hurts a 4B agent.</strong> The organizer's think=4096 baseline scored 10/114 vs 16/114 for zero-think (−37.5% relative). A mid-range budget (768–1024) was the sweet spot for our custom systems. But fully disabling thought output (<code>include_thoughts: false</code>) exploded tool-argument JSON errors from 3 to 132 — a small model needs a minimal planning space to emit structured tool calls. And cutting <code>max_output_tokens</code> 4096→2560 doubled file-edit errors (53→121) because edit JSON got truncated mid-argument. Rule we take home: keep thinking budgets small (0–1024), never shrink the output channel.</p>
<p><strong>2. LoRA distillation from a 31B teacher lost to the raw base model.</strong> We verified the LoRA/quantization math to near-perfection (logit cosine similarity 0.999986 after dequantization; tensor-parallel sharding exact). It still hurt: standard SFT dropped our 20-task dev subset 4/20 → 3/20 with 16/20 timeouts; adding DPO collapsed it to 1/20. Head-to-head on the same harness, pure base beat multi-LoRA 6.0 vs 4.5 (dev subset) and 14–15 vs 12.9 (full 114). Small trajectory sets (tens of examples) import the teacher's long, cautious exploration style, which a 4B model can't afford within the time budget, and narrow its generalization to unseen codebases.</p>
<p><strong>3. temperature=0.0 is not deterministic for agents.</strong> We ran one fixed configuration 10 times over all 114 tasks (1,140 trials, 13.16 hours): solved counts were 14, 14, 15, 11, 13, 14, 11, 12, 11, 14 — mean 12.90, SD 1.52, 95% CI [11.81, 13.99]. Continuous batching changes floating-point summation order, and tiny timing differences flip single tokens, which reroutes the whole multi-turn search tree. Meanwhile Pass@5 reached 26/114 (22.8%), and the union of solved tasks across all our generations reached 24/70 (34.3%) on the dev set: the capability is there, single-shot selection is the bottleneck. Never judge a ±1–2 task delta from a single run.</p>
<p><strong>4. The funnel collapses at verification — and existing tests are a double trap.</strong> In ~60% of tasks (67–70/114) the agent reached the correct file, yet only ~13% ended solved. Two structural reasons: (a) 32.9% of dev tasks require simultaneous multi-file edits, which a 4B agent almost never completes; (b) existing tests mislead in both directions. In ~65.7% of dev tasks the pre-existing test suite already passes on the unmodified code, so incomplete patches look "verified" (72–84% of our Critic's READY_TO_SUBMIT: YES verdicts were false positives). In ~34.3%, the task is a spec change: the old tests assert the <em>buggy</em> behavior, so a 100%-correct patch makes the visible suite fail — and any "prefer the patch that passes existing tests" logic actively destroys correct patches. Forcing the agent to write its own failing reproduction first also backfired (6.0 → 3.5 on the dev subset): a 4B model gets stuck writing the repro itself.</p>
<p><strong>5. Textbook multi-agent patterns break on small models in specific ways.</strong> (a) Wrapping standard tools in a custom nested tool multiplied argument-schema errors 1 → 29; keeping the model's familiar flat tool surface and putting guards (snapshots, AST syntax checks) invisibly behind the tool layer halved timeouts and cut empty patches ~40%. (b) Prompt-level budget instructions ("finish within 9 tool calls") were ignored in 61.4% of tasks (mean 17.7 calls, max 54); role budgets must be enforced in code at the tool layer. (c) Context compaction plus output discipline got us to zero context-overflow errors and zero timeouts in Sprint 8 — stability is achievable, it just doesn't add solves by itself.</p>
<p><strong>6. The honest summary.</strong> On the unseen holdout, our custom systems (5–6/44) consistently beat the organizer zero-think baseline (4/44), and Sprint 8 beat it on speed and stability too. But overall our best (15/114) finished one task behind the simplest organizer baseline (16/114) — within noise, yet never ahead. Every layer of custom machinery (second-stage critics, arbiters, verification gates) sometimes repaired failures and sometimes broke tasks the first stage had already solved, via the test traps in finding 4. For a 4B model, added harness complexity taxes the exact tool-calling distribution the base model is good at.</p>
<h2>What a 4B agent can and cannot solve (from the 10-run data)</h2>
<ul>
<li><strong>Reliably solvable (8–10/10 runs):</strong> single-file edits of ~1–12 lines where the issue names the function/exception or includes a repro snippet; typically 5–15 tool calls, 90–160s.</li>
<li><strong>Borderline (1–4/10):</strong> correct file reached, but multiple plausible implementations the visible tests can't distinguish, or exploration that runs into the 250–330s range.</li>
<li><strong>Effectively unsolvable for this setup (0/10):</strong> multi-file coordinated changes; spec-change fixes where old tests assert the buggy behavior (the agent either submits a false-positive early or loops rewriting a correct patch); broad design issues that send the agent wandering through grep results.</li>
</ul>
<h2>Seven principles we take to other projects</h2>
<ol>
<li>Route by task shape: single-file, small, well-specified maintenance tasks to the small model; multi-file spec changes to bigger models or humans.</li>
<li>Minimal thinking budget (0 for routine, 512–1024 for state-tracking tasks); never cap output below what tool-call JSON needs.</li>
<li>Prefer the raw base model + a good harness over small-data LoRA SFT/DPO.</li>
<li>Keep the tool surface exactly as the model learned it; put protection behind the tools, not in front of them.</li>
<li>Enforce agent role/call budgets in code, never in prompts.</li>
<li>Never treat "existing tests pass" as correct or "existing tests fail" as wrong; observe the before/after test delta.</li>
<li>Evaluate with repeated runs and statistics, not single-run deltas.</li>
</ol>
<h2>Infrastructure notes (outline only)</h2>
<p>Three reusable lessons from the plumbing: the E4B's non-uniform attention layout (7 of 42 layers with a larger global head dimension) needed a small compatibility shim for our vLLM/transformers versions; the 262k vocabulary makes naive cross-entropy spike VRAM (~17.5 GiB), which chunked CE loss plus exact W4A16 dequantization avoided; and a dynamic sandbox that resolves per-repo test dependencies from each project's own metadata kept 9 heterogeneous OSS repos reproducible offline.</p>
<p>Thanks to the organizers for a genuinely interesting problem — the zero-think baseline is embarrassingly strong, and that's a finding in itself. Good luck to everyone still in; we'll be watching the leaderboard.</p>
<p>— Japan Open Data Lab (<a href="https://jpopendata.jp" target="_blank">https://jpopendata.jp</a>)</p>

## Comment 3556313

- Author: Smart Manoj
- Posted: 2026-11-18T02:28:54.563Z
- Votes: 2

<ol>
<li>-</li>
<li>-</li>
<li><a href="https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference" target="_blank">Defeating Nondeterminism in LLM Inference</a></li>
</ol>

## Comment 3556344

- Author: Japan OpenData Lab
- Posted: 2026-11-18T05:14:20.673Z
- Votes: 1
- Reply to: 3556313

<p>Thanks for the pointer — yes, that post describes exactly the mechanism we ran into. With continuous batching, the reduction order changes run to run, and at temperature 0.0 that was enough to swing our solved count between 11 and 15 across identical configurations (SD 1.52 over 10 full runs). Batch invariance would have made our A/B comparisons much cheaper. Appreciate the reference.</p>

## Comment 3558669

- Author: AddyLifeapp
- Posted: 2026-11-23T20:46:55.000Z
- Votes: 0

<p>Thank you for publishing all 1,800 trials instead of walking away quietly. Most teams would have just withdrawn and said nothing. The part that stuck with me is that longer thinking actually hurt your 4B agent, the zero-think baseline beat your best custom system by one task. I build things where people need a fast, honest answer about what's happening right now, so that rings true to me. What surprised you most across those 9 generations?</p>

## Comment 3558587

- Author: Sherry
- Posted: 2026-11-23T17:41:00.723Z
- Votes: 0

<p>Great work and extremely useful insights. This helps a lot.</p>

## Comment 3557455

- Author: Adam Johnson
- Posted: 2026-11-20T15:08:11.347Z
- Votes: 0

<p>One caveat to the claim that multi-file work is effectively unsolvable: in our separate 129-task practice set, 38 tasks had reference fixes spanning multiple files. One of those tasks was solved in 183 of 211 runs. Of 17 saved passing patches for it, seven touched multiple files—four touched two, and three touched all three. That’s a counterexample to “0/10” as a universal claim, but the evidence is narrow: only one of the 38 distinct tasks was ever solved, and most passing patches for it changed just one file. Gold-patch file count may not reflect how much cross-file coordination the tests actually require.</p>
<p>Our infrastructure experience also differs. In our Kaggle E4B inference runs, vLLM 0.19.1 served the W4A16 model without the startup or VRAM failures described here; the observed failures were agent/task outcomes. We’ve had separate T4x2 resource and compatibility issues in other work, so I wouldn’t generalize that to every setup. It seems useful to distinguish those deployment-specific findings from the agent-performance results.</p>

## Comment 3557457

- Author: Adam Johnson
- Posted: 2026-11-20T15:10:49.790Z
- Votes: 0
- Reply to: 3557455

<p>I also ran E4B locally for weeks on a 16 GB RTX 5070 Ti, using llama.cpp for some runs and vLLM under WSL for others. The vLLM runs used Kaggle’s patched build and W4A16 checkpoint, so they show that inference fit on the card. right now I am mostly using Colab/Kaggle for runs. </p>

## Comment 3557637

- Author: Japan OpenData Lab
- Posted: 2026-11-20T23:43:30.287Z
- Votes: 0
- Reply to: 3557455

<p>We saw the same local-vs-leaderboard gap with E4B, and honestly we never got a clear answer on the exact serving setup either — which was part of our frustration. On the file-structure sensitivity: we hit similar flips from trivially small changes, and it's one reason we stopped trusting single-run comparisons entirely. Any config change needed full repeat runs before we believed a delta was real. On max-model-len and fairness, we share the concern — those are questions for the organizers, and we'd support a pinned, documented evaluation setup.</p>

## Comment 3557439

- Author: AddyLifeapp
- Posted: 2026-11-20T14:34:39.580Z
- Votes: 0

<p>Thanks for sharing all 1,800+ trials so openly — that honest comparison with the zero-think baseline is really helpful for beginners.</p>

## Comment 3557635

- Author: Japan OpenData Lab
- Posted: 2026-11-20T23:42:55.727Z
- Votes: 0
- Reply to: 3557439

<p>Thank you — that's exactly why we published it. Negative results only save other people time if they're shared with the numbers attached.</p>

## Comment 3557424

- Author: Vaibhav Nakrani
- Posted: 2026-11-20T13:40:03.017Z
- Votes: 0

<p>no wonder i cannot move the e4b. it is very very hard to do so and i tried sft, opd, rl, prompt engineering, custom skill tools still ain't giving up until my cash runs out lol.</p>

## Comment 3557426

- Author: Japan OpenData Lab
- Posted: 2026-11-20T13:45:52.593Z
- Votes: 0
- Reply to: 3557424

<p>Thanks for sharing this — it means a lot to hear the same wall from someone still fighting it. For what it's worth, our measurements suggested the ceiling wasn't effort or tuning budget; the base capability just wasn't there yet at this size. Rooting for you either way.</p>

## Comment 3557432

- Author: Nir Aberman
- Posted: 2026-11-20T14:22:31.630Z
- Votes: 0
- Reply to: 3557426

<p>Thank you very much for sharing all</p>

## Comment 3557636

- Author: Japan OpenData Lab
- Posted: 2026-11-20T23:43:14.123Z
- Votes: 0
- Reply to: 3557426

<p>Thank you for reading it — glad it was useful.</p>

