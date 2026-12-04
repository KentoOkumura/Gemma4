# Fine-tuning Gemma 4 31B on 1,500 agent trajectories: LoRA scaling, budgets, and why my adapter lost to the base model

- archived_at: 2026-10-29T22:02:58Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750713

- Author: icfoer
- Posted: 2026-10-19T16:32:03.309Z
- Votes: 6

<p><strong>Notebook with all runs, configs and adapter:</strong> [<a href="https://www.kaggle.com/code/icfoer/gemma4-developer-agent-lora-200-test" target="_blank">https://www.kaggle.com/code/icfoer/gemma4-developer-agent-lora-200-test</a>]</p>
<hr>
<p>I fine-tuned a LoRA on 1,500 trajectories from the reference agent. On Kaggle it scored 0.0: the model spent four minutes before its first tool call, then repeated the same <code>git log</code> command until the budget ran out, and submitted nothing. The cause was the LoRA scaling factor, not the data. The full path, including the part where I benchmarked the wrong model for four hours, is below.</p>
<h2>Why this exists</h2>
<p>The competition gives you a 31B Gemma 4 checkpoint, a set of repositories with hidden tests, and a harness that runs an agent against them. LoRA adapters are allowed, which makes the obvious move tempting: take a stronger agent, record what it does, and teach the smaller one to imitate it.</p>
<p>So I did that. This post is the result, including the part where the fine-tune turned out to be worse than the model it was supposed to improve.</p>
<p>If you are planning a LoRA for this competition, the short version is: check your adapter scaling before you check anything else.</p>
<h2>Data</h2>
<p>I started from the public tasks that ship with the competition, plus a set of extra tasks from the same repositories that I extracted separately and attached to the local harness. Each task comes with a repository snapshot pinned at the base commit, so a run is reproducible.</p>
<p>For every task I ran the reference agent from the sample submission at five sampling temperatures between 0.2 and 1.0. That produced roughly 1,500 transcripts. Most of them are not usable, and the filtering mattered more than the generation:</p>
<ul>
<li>I kept only runs the harness scored as resolved.</li>
<li>For each task I kept a single trajectory, the shortest by tool-call count. This keeps the context under 32k and, more importantly, avoids teaching the model to wander.</li>
<li>I dropped repositories where the harness itself misbehaved (networkx snapshots, urllib3, cmd2). Training on a broken verifier teaches noise.</li>
</ul>
<p>The result was 697 training examples from 99 tasks, plus 60 held-out examples from 11 tasks that do not appear in the training set. Same repositories, different tasks, so the held-out number is optimistic about unseen repositories but honest about unseen issues.</p>
<p>Every example is a message list plus the nine tool schemas. The system prompt is the exact 3,728-character prompt used at inference, not a rewritten one. And there are no thinking traces anywhere in the data: the reference agent's transcripts contain tool calls and short commentary, nothing else. That detail comes back later and bites.</p>
<h2>Training</h2>
<p>One practical problem first: PEFT cannot attach to the packaged <code>gemma-4-31b-it-qat-w4a16-ct</code> checkpoint. I trained on a dequantized bf16 copy of it instead, which is the closest thing to the scored model that accepts an adapter.</p>
<p>The model I fine-tuned is the full bf16 checkpoint, not a quantized one. The 4-bit setting below only describes how the frozen base was loaded into memory during training. Nothing inside the adapter is quantized.</p>
<p>The recipe:</p>
<ul>
<li>the frozen base loaded in 4-bit nf4 with nested quantization (QLoRA)</li>
<li>the adapter itself is plain bf16: 245 MB, 820 tensors</li>
<li>rank 16, alpha 32, dropout 0.05</li>
<li>all seven projections: q, k, v, o, gate, up, down, across all 60 layers</li>
<li>410 adapted modules, 122.4M trainable parameters</li>
<li>FFPA attention kernel, enabled through a small <code>sitecustomize</code> shim and <code>attn_implementation: "ffpa"</code></li>
<li>3 epochs, learning rate 1e-4 with cosine decay and 20 warmup steps</li>
<li>batch size 1, gradient accumulation 4, bf16, Liger kernel, packing disabled</li>
<li><code>max_length: 32768</code>, because a truncated trajectory teaches the model to stop mid-sentence</li>
</ul>
<p>The hardware was two ASUS GX10 boxes with one GPU each, training across both machines. The planned run was 264 optimizer steps; I stopped at 220 to free the GPUs, so the final learning-rate anneal never finished.</p>
<p>One detail worth spelling out, because it trips people up. TRL's <code>assistant_only_loss</code> needs <code>{% generation %}</code> markers around the assistant tokens in the chat template, and the stock Gemma 4 template has none. I made a copy of the template and inserted the markers. The token stream itself does not change; only the label mask does. I verified this later by rendering the same conversation with the stock template and with the patched one: 12,602 tokens in both cases, zero divergence. So the template is not a hidden variable here.</p>
<p>The loss curve on the held-out split: 0.6126, 0.5483, 0.5201, 0.5088. Monotone improvement, no sign of overfitting. This is the last number in this post that looks good.</p>
<h2>The adapter in the wild</h2>
<p>I deployed with vLLM. On Kaggle that is 4×L4 with vLLM 0.19.1 and the official <code>-ct</code> weights. Locally it is two GX10 machines with tensor parallelism 2, MTP speculative decoding and a 32k context, serving the same QAT checkpoint. In both cases the adapter sits on top as a separate bf16 LoRA.</p>
<p>The first submission scored zero. The log told a strange story. The model spent 257 seconds before its first tool call, then started issuing the same command over and over, swapping one keyword at a time:</p>
<pre><code>git log --all --oneline | grep -i "release_prep"
git log --all --oneline | grep -i "release_ready"
git log --all --oneline | grep -i "release_now"
</code></pre>
<p>It burned the entire 24-call budget that way, then emitted a long stream of empty tool calls that the harness rejected with <code>error (exit 0)</code>, and submitted nothing. It never made a single edit.</p>
<p>I assumed the harness was at fault. There are two well-known problems in this setup that look plausible: a tool-argument parser that can loop on malformed array arguments, and a context-overflow path that skips the fallback <code>git diff</code> capture. Neither applied. The commands were well-formed and the context never overflowed.</p>
<h2>Isolating the cause</h2>
<p>The same task, same budgets, same snapshots, run without the adapter: normal behaviour, patch in 15 calls, tests pass. With the adapter: the loop.</p>
<p>Then I went down the list. Chat template: identical rendering, ruled out. Tool schemas: identical to training, ruled out. NaN or infinity in the weights: none. Adapter shape: 410 modules across all 60 layers, exactly as trained. Parser: the array-argument case never fired.</p>
<p>What actually fixed it was the LoRA scaling factor.</p>
<h2>Alpha is a real knob, and it is not obvious</h2>
<p>LoRA adds one term to each adapted layer:</p>
<pre><code>h = W·x + (alpha / r) · B(A(x))
</code></pre>
<p>With rank 16 and alpha 32, the scale is 2.0. The adapter's correction is applied at double strength. That is legal, and it is what the training objective was optimized for, but it is also enough to push the model out of distribution.</p>
<p><strong>Alpha 32, scale 2.0.</strong> Degenerate. Repetition loops, four minutes before the first tool call, empty patches, score zero. Not a subtle degradation either: the model stops behaving like an agent and starts behaving like an n-gram model with a budget.</p>
<p><strong>Alpha 16, scale 1.0.</strong> The loops disappear entirely. This is the configuration I would call "the model the training intended": the full learnable correction at its nominal strength. The side effect is that it gets slower and more deliberate. Thinking blocks grow from a couple of hundred characters to 2,500–14,700 characters per step, and median time per task went from 163 seconds at alpha 8 to 290 seconds at alpha 16. It solved one task the base model could not, textual-3659, with a clean 1,727-character patch and 61 passing tests. But it also started timing out on tasks it used to finish, because thinking eats the wall clock.</p>
<p><strong>Alpha 8, scale 0.5.</strong> The safest setting. No loops, fastest of the three (median 163 seconds), and it produces a patch on every single task, even the ones it fails. But it only applies a quarter of the learned correction, so it is really an interpolation halfway between the base model and the fine-tune. It solves a few tasks the base misses and loses a few the base solves.</p>
<p>The important thing is that alpha is not baked into the weights. It is applied at inference, it is one line in <code>adapter_config.json</code>, and it requires only a server restart. If your fine-tune behaves like a broken model, sweep alpha from 8 to 32 before you conclude anything about your data. I lost a week because I did not.</p>
<h2>Numbers</h2>
<p>These are all on tasks from the training set, so treat them as a sanity check, not as a leaderboard estimate.</p>
<table>
<thead>
<tr>
<th>Configuration</th>
<th>Solved</th>
<th>Notes</th>
</tr>
</thead>
<tbody>
<tr>
<td>Base model, no adapter</td>
<td>8 / 11</td>
<td>Reference point</td>
</tr>
<tr>
<td>LoRA, alpha 32</td>
<td>0 / 1</td>
<td>Repetition loop, no patch</td>
</tr>
<tr>
<td>LoRA, alpha 8</td>
<td>6 / 11</td>
<td>Always patches, sometimes faster, loses some base wins</td>
</tr>
<tr>
<td>LoRA, alpha 16, 24 calls / 6 min</td>
<td>5 / 8</td>
<td>Loops gone, noticeably more thinking</td>
</tr>
<tr>
<td>LoRA, alpha 16, 32 calls / 8 min</td>
<td>7 / 11</td>
<td>One win the base misses, three losses that are budget artifacts</td>
</tr>
</tbody>
</table>
<p>Average time per task across all local runs was around 200 seconds, roughly 3.4 minutes at the looser budget. Extrapolated to 129 tasks, that is 7 to 9 hours depending on the machine, which fits the 12-hour GPU limit but without much margin.</p>
<h2>Two findings that generalize</h2>
<p><strong>The budget is part of the prompt.</strong> The system prompt contains a block that states the allowance explicitly:</p>
<pre><code>## Task Budget (Session terminates when any budget is exhausted)
- Tool calls allowance: 24 calls
- Time allowance: 6.0 minutes
</code></pre>
<p>And further down it says, more importantly:</p>
<pre><code>Plan by phases, not fixed numbers: locate &amp; read ≈ first third;
first SOURCE edit by ≈ the middle; verify, fix, git diff,
submit_patch in the last third.
</code></pre>
<p>The plan is proportional to the allowance. That means raising the cap from 24 to 32 does not give the model more room to finish; it gives it more room to explore, in proportion. I watched this happen twice on the same task: at 24 calls it tried to edit on call 24 and was refused, at 32 calls it tried on call 32 and was refused. The bug was found both times. The fix never landed.</p>
<p>If you want the model to edit earlier, the cap is the wrong lever. Either the training data needs shorter exploration phases, or the prompt needs a hard instruction with a fixed number in it, which then diverges from the data the adapter was trained on.</p>
<p><strong>My training data had no thinking, but inference had it on.</strong> Every training example ends the assistant turn with text and tool calls. There are zero thought tokens in 697 examples. At inference I was running with a thinking budget of 4,096. That is a mismatch I introduced myself, and at alpha 16 it shows up as enormous thought blocks and timeouts. If I retrain, I either generate the trajectories with thinking enabled or turn thinking off at inference. I would not mix.</p>
<p><strong>And one artifact worth naming:</strong> <code>error (exit 0)</code> in the harness log is not a tool failure. It is what the harness prints for tool calls made after the budget is exhausted. Every task where I saw a wall of empty tool calls had already spent its allowance.</p>
<h2>What I would do differently</h2>
<ul>
<li>Sweep alpha before writing a single line of new training code. It is a ten-minute experiment and it can invalidate an entire week of conclusions.</li>
<li>Verify the adapter is actually attached. My first local benchmark silently ran the base model for four hours, because <code>agent.yaml</code> did not reference the adapter. The submission directory had the weights; the resolver never saw them. Check the traces for the adapter name, not just the server logs: vLLM labels every request with the base model name, so <code>/metrics</code> will not tell you.</li>
<li>Evaluate on held-out tasks from day one. Training-set numbers are reassuring and meaningless.</li>
<li>Filter trajectories by more than length. The reference agent spends roughly two thirds of its calls exploring, and the adapter learned that habit faithfully. On a 24-call budget, two thirds of the budget is not enough to finish.</li>
<li>Do not trust the eval loss. 0.5088 is a beautiful number, and it produced a model that repeats itself until the budget runs out.</li>
</ul>
<h2>Closing</h2>
<p>The honest summary: in my setup the LoRA did not beat the base model. It is faster when it works, it always produces something, and it occasionally solves a task the base misses, but the aggregate is a wash. The useful output of this work is not the adapter, it is the diagnosis path: scoring factor first, template second, budget third, and only then the data.</p>
<p>I will be straight with you: I am a bit tired of this project, and I have a day job, so I am not going to keep grinding on it. If someone wants to take it further — retrain with thinking traces in the data, cut the exploration phase out of the trajectories, sweep alpha and rank properly, or throw the whole adapter away and just prompt the base model harder — you are welcome to it. The notebook reproduces every number in this post, including the runs that failed, so you can start from what I have instead of from zero.</p>
<h2>If you do find something that beats the base model, I would genuinely like to read about it.</h2>
<p><strong>Adapter here:</strong> [<a href="https://www.kaggle.com/code/icfoer/gemma4-developer-agent-lora-200-test" target="_blank">https://www.kaggle.com/code/icfoer/gemma4-developer-agent-lora-200-test</a>]</p>

## Comment 3541616

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-20T14:18:39.183Z
- Votes: 3

<p>I think LoRA training should focus less on agent trajectories and more on reinforcement learning across different bug-fixing contexts:</p>
<p>Example RL scenarios:</p>
<ol>
<li>Given the problem definition, root cause, and reproduction steps, fix the bug without using any exploration tools (only edit and submit_patch) </li>
<li>Given the problem definition, reproduce the bug without any further exploration.</li>
<li>Given the problem definition and sufficient localized evidence, identify the root cause without exploration</li>
<li>Given a proposed fix, validate it against the reproduction steps and relevant regression tests.</li>
</ol>
<p>The goal should be to train specialized capabilities for each context, rather than training on to a single end-to-end agent trajectory. This could make LoRA adapters more effective, composable, and adaptable to different levels of available context and tool access.</p>
<p>What is the basis of above claim? - Because I find Gemma struggling on those areas in my agent pipeline experiments!😀 This is also why skills are not of much use  - but it is not that they don't have these expertise but they dont know how to do it in a precise time constrained way. </p>

## Comment 3542026

- Author: RISHAV KUMAR
- Posted: 2026-10-21T08:17:22.963Z
- Votes: 0
- Reply to: 3541616

<p>I agree to this, currently the model is not tuned for these tasks in general, and lora will not help it as long as the dataset is small. </p>

## Comment 3541985

- Author: omkar_pavale
- Posted: 2026-10-21T06:02:23.227Z
- Votes: 0

<p>Have you checked the traces, are they clean and simple to reason? What were the hyperparameters? if you have bigger dataset then you need to increase the trainable parameter count with bigger Rank. There was a paper about how many parameters required for given datasets token count.
So if you train on big data with low parameters it won't be able to hold that information, you are trying to compress too much information in too little space.</p>

## Comment 3541291

- Author: RISHAV KUMAR
- Posted: 2026-10-19T21:01:52.193Z
- Votes: 0

<p>how did u generate the trajectories ?</p>

## Comment 3542203

- Author: jungter
- Posted: 2026-10-21T15:34:58.643Z
- Votes: 0
- Reply to: 3541291

<p>you can just get them from huggingface, data you use to train the model need to be publicly available anyways from the rules.</p>

## Comment 3542206

- Author: RISHAV KUMAR
- Posted: 2026-10-21T15:41:42.403Z
- Votes: 0
- Reply to: 3542203

<p>can we use closed source models to generate the data ? like gpt or claude ?</p>

## Comment 3542222

- Author: jungter
- Posted: 2026-10-21T15:57:59.287Z
- Votes: 0
- Reply to: 3542203

<p>it needs to be allowed by openai or anthropic by the rules "The use of external data and models is acceptable unless specifically prohibited by the Host."</p>

## Comment 3542278

- Author: RISHAV KUMAR
- Posted: 2026-10-21T17:44:20.927Z
- Votes: 0
- Reply to: 3542203

<p>can u share the dataset name of the hugging face repo?</p>

## Comment 3541205

- Author: VELVRIN
- Posted: 2026-10-19T17:48:53.417Z
- Votes: 0

<p>just don't train a LoRA rn bro</p>

## Comment 3542207

- Author: RISHAV KUMAR
- Posted: 2026-10-21T15:42:36.990Z
- Votes: 0
- Reply to: 3541205

<p>why is that ? <a href="/avioon" target="_blank">@avioon</a> </p>

