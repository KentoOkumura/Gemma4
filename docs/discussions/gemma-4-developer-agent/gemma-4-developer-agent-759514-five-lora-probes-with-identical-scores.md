# five LoRA probes with identical scores 

- archived_at: 2026-11-28T02:28:21Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/759514

- Author: xz
- Posted: 2026-11-16T02:20:29.262Z
- Votes: 9

<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F17460940%2F2059df27f1f0cfc135102d74cb395be3%2FScreenshot%202026-11-15%20at%209.14.45PM.png?generation=1794795370565838&amp;alt=media" alt=""></p>
<p>So I did nothing except submitting the public notebook using LoRA adapter with weights zeros to test and see if it is working. I submitted 5 times and every time I get 0.15. This seems a bit odd. What is your variance like with the public notebook?</p>

## Comment 3558859

- Author: pomcho555
- Posted: 2026-11-24T08:11:42.543Z
- Votes: 2

<p><a href="/xiaoz259" target="_blank">@xiaoz259</a> Thanks for starting this thread. Could you share a few more details about your zero-weight LoRA probe? We are trying to find which setting makes repeated LoRA submissions return exactly the same score.</p>
<p>What we have seen so far:</p>
<ul>
<li>Our team's LoRA submission with two rank-16 adapters (--max-loras 2): 0.15 three times in a row. A single-adapter variant scored 0.13 (one run).</li>
<li>On the other hand, Ayush's LoRA notebook (<a href="https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor" target="_blank">https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor</a>) scored 0.22 with an adapter, and its description mentions a usual range of 0.12 to 0.22. So LoRA submissions do not always land on 0.15, and some combination of settings may be involved.</li>
</ul>
<p>Could you share the notebook you submitted? If you can't share it, your adapter_config.json alone would already help a lot.</p>

## Comment 3559269

- Author: xz
- Posted: 2026-11-25T03:19:55.563Z
- Votes: 3
- Reply to: 3558859

<p>It is just the starter notebook with a rank 16 LoRA where A and B are both zero.</p>

## Comment 3559755

- Author: Ankith Savio
- Posted: 2026-11-26T08:43:37.087Z
- Votes: 0
- Reply to: 3559269

<p>Can you share what budget you used in the config for max turns and max calls?</p>

## Comment 3556794

- Author: pomcho555
- Posted: 2026-11-19T05:38:46.973Z
- Votes: 1

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> </p>
<p>Could you look into this issue? Given the bug affecting the highest score (0.29), I suspect another bug may be causing scores to get stuck at the same value when LoRA is used under certain conditions.</p>
<p>Reference: <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760126#3556508" target="_blank">https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760126#3556508</a></p>
<p>We also encountered this issue with our LoRA submissions (N=2).</p>
<p>Based on the launch logic in adk-submission, our two 0.15 runs used two rank-16 adapters (vLLM --enable-lora --max-loras 2 --max-lora-rank 16). Our other LoRA submission used a single rank-16 adapter (--max-loras 1 --max-lora-rank 16) and scored 0.13. On 4x L4, vLLM also logs "Using default LoRA kernel configs". Could you check whether the scorer behaves differently with multiple adapters, or changes anything else when LoRA is enabled?</p>

## Comment 3555899

- Author: tammamalasha
- Posted: 2026-11-17T00:58:30.423Z
- Votes: 1

<p>what temperature ?”</p>

## Comment 3556218

- Author: xz
- Posted: 2026-11-17T20:02:47.100Z
- Votes: 0
- Reply to: 3555899

<p>0.2, the same as in the public notebook.</p>

## Comment 3556822

- Author: pardival
- Posted: 2026-11-19T07:41:27.210Z
- Votes: 0

<p>try evaluating locally and observing performance with a fixed seed, LB scores fluctuate too much to be reliable.</p>

## Comment 3556121

- Author: VELVRIN
- Posted: 2026-11-17T16:23:54.437Z
- Votes: 0

<p>same here i tried with different different and same score 0.15</p>

## Comment 3556217

- Author: xz
- Posted: 2026-11-17T20:02:17.620Z
- Votes: 0
- Reply to: 3556121

<p>May I ask how many submissions scored 0.15?</p>

## Comment 3557786

- Author: VELVRIN
- Posted: 2026-11-21T12:43:41.697Z
- Votes: 2
- Reply to: 3556217

<p>Around 10 submissions on my side—though mine were all base 31B (no LoRA), with different prompt/config tweaks, and my overall variance across similar public-lineage runs has been roughly [0.15–0.18].</p>
<p>Getting 0.15 five times straight on a zero-weight LoRA while Budget-Aware v2 swung 0.13 → 0.18 is really interesting. Quick check: did LoRA Probe use temperature: 0.0 (while Budget-Aware v2 used &gt; 0), and did the LoRA runs take noticeably longer to evaluate? Even zero-weight LoRA adds vLLM overhead, so if runtime didn't increase at all—or if temp was 0.0—that might explain why it locked onto 0.15.</p>

## Comment 3555844

- Author: Son Pham
- Posted: 2026-11-16T20:53:58.620Z
- Votes: 0

<p>Maybe they learn from ARC-AGI 3 and decided to implement a hash table to return the same results for same notebook submission? 😄</p>

## Comment 3555598

- Author: Ankith Savio
- Posted: 2026-11-16T09:14:22.957Z
- Votes: 0

<p>Same public notebook : 0.13 - 0.20
The variance is quite high.</p>

