# Has anyone achieved reliable gains from LoRA trajectory SFT on Gemma 4 coding agents?

- archived_at: 2026-10-29T22:03:03Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750961

- Author: TTX
- Posted: 2026-10-20T09:47:41.170Z
- Votes: 7

<p>I’ve been experimenting with trajectory-based LoRA SFT for Gemma 4, but haven’t seen improved autonomous issue resolution so far. Looking through related work, I noticed that several prominent success stories use full-parameter fine-tuning for their main agent policies:</p>
<ul>
<li>SWE-Gym: the OpenHands policy experiments use full fine-tuning for the 7B, 14B and 32B models.</li>
<li>SWE-smith: its main trajectory-training recipe uses full fine-tuning.</li>
<li>SWE-Lego: explicitly uses full-parameter SFT.</li>
<li>SWE-Protégé: reports that LoRA and QLoRA underperformed full SFT under the same data and evaluation protocol, although it does not provide the adapter configurations or comparison scores.
My own local experiments used Gemma 4 E4B with:</li>
<li>170 continuous teacher trajectories covering 62 training issues.</li>
<li>LoRA rank 16, alpha 32, targeting both attention and MLP projections.</li>
<li>Peak learning rate of 1e-4, trained through four epochs.</li>
<li>Complete trajectories, supervising assistant responses while masking user/tool observations.</li>
<li>Matching QAT-derived weights, tools and inference budgets for the Base/SFT comparison.
Training loss decreased and predictions on recorded training histories improved. However, autonomous execution did not beat Base on my small evaluation panel: Base solved 2/4 training cases and 1/8 development cases, while the best tested SFT checkpoints solved 1/4 and 1/8, respectively.
Observed failures included repeated searches, unsuccessful edits and poor recovery after tool errors. In a separate small overfitting experiment, the model could reproduce the correct teacher actions on two fixed histories, yet still failed when starting autonomously from the original buggy repository.
These are preliminary, small-sample results—not proof that LoRA is the cause. There are also positive LoRA examples, such as TQS. Still, I wonder whether low-rank adaptation can become a bottleneck when learning an entire coding policy, even when the recorded trajectories can be fitted.
Has anyone obtained consistent end-to-end gains over the unchanged Base model using LoRA SFT in this competition? Comparisons across ranks—or matched LoRA versus full fine-tuning—would be particularly useful. Please share training configurations and actual autonomous repair results if available.
I’m also exploring LoRA-based RL separately; the observations above concern SFT.</li>
</ul>
<p>btw, i'm only interested in training part for this competition</p>

## Comment 3541829

- Author: AADIGUPTA
- Posted: 2026-10-20T22:16:20.077Z
- Votes: 3

<p>In my experience using lora is making me lower the budget causing bad performance</p>

## Comment 3541575

- Author: Ayush Thakur
- Posted: 2026-10-20T13:02:40.987Z
- Votes: 3

<p>have been working through it -- not yet closed the gap with the baseline that is to say that lora is degrading performance. </p>

## Comment 3541852

- Author: RISHAV KUMAR
- Posted: 2026-10-20T22:54:03.387Z
- Votes: 0
- Reply to: 3541575

<p>same with my case. are the top rankers doing sft or just tuning the prompts ?</p>

## Comment 3541920

- Author: Ayush Thakur
- Posted: 2026-10-21T03:05:37.937Z
- Votes: 0
- Reply to: 3541852

<p>almost closed the gap now. :)</p>

## Comment 3541683

- Author: Ahmed Awelkair
- Posted: 2026-10-20T17:00:24.700Z
- Votes: 0

<p>Have you tried larger checkpoints? The E4B would at least need full sft in my opinion to see some gains. I haven't started training yet btw, but I feel like you would be better off tuning larger models.</p>

## Comment 3541690

- Author: TTX
- Posted: 2026-10-20T17:09:07.433Z
- Votes: 1
- Reply to: 3541683

<p>Tried 12b but not gain benifit. So change to 4b for faster iteration. 
And i have other sft project, for example, for AFLWolrd dataset. In that dataset, i have successfully lora sft qwen 2.5 -1.5b, from 6% success rate for average 16 turn tasks to 68%. So small model can be also tuned for agentic task --- but for this task, it's much more complex. Maybe lora is not enough and need full sft</p>

## Comment 3541851

- Author: RISHAV KUMAR
- Posted: 2026-10-20T22:53:27.983Z
- Votes: 0
- Reply to: 3541683

<p><a href="/endotechguyahmawel" target="_blank">@endotechguyahmawel</a> In your opinion how much people can score if they just tune the prompts, skills and subagents parts ?</p>

## Comment 3541934

- Author: TTX
- Posted: 2026-10-21T03:54:56.907Z
- Votes: 0
- Reply to: 3541851

<p>someone has already publish 0.22 baseline without training - and 0.24 i think also without training.</p>

## Comment 3542198

- Author: Ahmed Awelkair
- Posted: 2026-10-21T15:25:44.487Z
- Votes: 0
- Reply to: 3541851

<p>Yup yup, i guess so too.</p>

## Comment 3541617

- Author: 
- Posted: 2026-10-20T14:19:23.860Z
- Votes: 0

[deleted or unavailable]

## Comment 3541622

- Author: Vivaan Satija
- Posted: 2026-10-20T14:37:02.343Z
- Votes: 0
- Reply to: 3541617

<p>Which 52-problem? Can you provide the link? it'll be really helpful</p>

