# Rerunning Failed Submissions

- archived_at: 2026-10-26T10:37:08Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743683

- Author: Ryan Holbrook
- Posted: 2026-09-26T12:01:49.976Z
- Votes: 21

<p>Hi everyone,</p>
<p>Some submissions since yesterday were failing with <code>"Your notebook has requested more CPU, GPU or TPU resources than are available."</code> I believe I've resolved the issue, though please let me know if you're still having issues. I will rerun the affected submissions on Monday so that you won't be losing a submission.</p>

## Comment 3542613

- Author: fy.wang
- Posted: 2026-10-22T06:30:21.140Z
- Votes: -1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, two of our recent subs failed and I'm not sure whether it's on our side.</p>
<p>57460663 (Oct 21): "incorrect format", came back about 18h after submitting
57506270 (Oct 22): "unhandled error", only about 30 min in</p>
<p>Same bundle both times, just yaml + prompts (no adapters, no skills), 8 min / 28 calls per task. The same files with a 6 min cap scored fine (57377398). I also ran this bundle with the official harness in a 4xL4 notebook on 32 of the public tasks and it averaged ~225 s per task including setup, so the 12h limit shouldn't be the problem.</p>
<p>Could you check if these were scorer-side? If so, a rerun or getting the two slots back would help a lot. Thanks!</p>

## Comment 3535047

- Author: Ziad Samer
- Posted: 2026-10-08T08:37:41.190Z
- Votes: 3

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, our two submissions ended in ERROR with "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists.":</p>
<p>56888287 (Oct 6, 18:28 UTC)
56907342 (Oct 7, 09:48 UTC)
Both are config-only bundles (agent.yaml, one prompt, sampling.yaml, eval_config.yaml; no adapters or skills), validated with the current wheelhouse, with 5.0- and 4.0-minute per-task caps. That is well within 12 h even at 120 tasks. This looks like the same pattern as #746480. Could you check whether these were infrastructure failures and, if so, include them in the rerun or restore the slots? Thanks!</p>

## Comment 3535280

- Author: Lasme
- Posted: 2026-10-08T15:21:18.440Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , our submission 56924848 (Oct 8, 00:01 UTC) ended in ERROR with "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists." about two minutes after upload, i.e. before the model server could even have started. It is a config-only bundle (agent.yaml, one prompt, sampling.yaml, eval_config.yaml, one skill with three Python scripts; no adapters), validated with the current wheelhouse, with a 5 min/task cap. Same pattern as the many other reports in this thread.</p>
<p>Could you include it in the rerun or restore the daily slot?</p>
<p>More generally, it has become really hard to get a submission scored these past days: with a single submission per day, every system error costs a full day, and we cannot tell in advance whether a submission will be scored, error out immediately, or fail after 15 hours. Many of us spend hours preparing and validating each bundle, and right now the competition is hardly workable under these conditions. Could you give us some visibility on the status of the scoring infrastructure, and not count infrastructure failures against the daily allowance? Thanks!</p>

## Comment 3535414

- Author: vovshvl
- Posted: 2026-10-08T17:30:03.317Z
- Votes: 1
- Reply to: 3535280

<p>The problem is it hurts independent people more then studios as they can verify their runs on the hardware they have and i know it doesnt cost much to rent a cloud for a single run but that doesnt make it any better.</p>

## Comment 3534989

- Author: Michael Pershin
- Posted: 2026-10-08T07:00:24.583Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, my last two submissions (submitted 17h ago and 1 day ago) ended in Kaggle Error
A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists. See more debugging tips.</p>

## Comment 3534982

- Author: vovshvl
- Posted: 2026-10-08T06:51:36.017Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, two of our submissions ended in ERROR with error_description "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists.":</p>
<ul>
<li>56887952 (submitted Oct 6, 18:09 UTC), which ran for about 15 hours before erroring</li>
<li>56906721 (submitted Oct 7, 09:19 UTC), same as previous
This looks like the same pattern reported in #746480 (long run, then Kaggle Error). Could you check whether these were infrastructure failures and, if so, rerun them? Thanks!</li>
</ul>

## Comment 3534879

- Author: Venkat Balaji S
- Posted: 2026-10-08T04:01:08.407Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, our submission 56895692 (Oct 7, 00:47 UTC) ended in ERROR with "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists." after a long run, same pattern as #746480. It's a YAML/prompt bundle plus one rank-16 LoRA adapter with a 5 min/task cap, validated with the current wheelhouse. Could you include it in the rerun? Thanks!</p>

## Comment 3534872

- Author: SmitBailwal
- Posted: 2026-10-08T03:51:32.130Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, our submission from Oct 7 (description "h1f: shell-only single agent, numbered calls…", file submission.zip) ended in ERROR with "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists." after roughly 21 hours, the same pattern described in #746480. It is a config-only bundle (agent.yaml, one prompt, sampling.yaml, eval_config.yaml; no adapters or skills), tools run_command and submit_patch only, with max_time_minutes 8, max_tool_calls 100 and timeout_seconds 300. A bundle of the same structure (different prompt) scored normally on Oct 5 (0.12), so this does not look specific to our configuration. We resubmitted the same bundle today and have not changed it. Could you check whether this was an infrastructure failure and, if so, include it in the rerun or restore the slot? Happy to provide anything else useful. Thanks!</p>

## Comment 3534101

- Author: Rounak-agrwl
- Posted: 2026-10-07T11:47:10.097Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, our submission 56889733 (Oct 6, 19:50 UTC) ended in ERROR with error_description "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists." It looks like the same pattern reported in #746480 (long run, then Kaggle Error). The bundle was a plain YAML config with no adapters and a 4.5 min/task cap. Could you check whether this was an infrastructure failure and, if so, rerun it? Thanks!</p>

## Comment 3534283

- Author: vovshvl
- Posted: 2026-10-07T16:07:56.520Z
- Votes: 0
- Reply to: 3534101

<p>Do we have to ask for a rerun for each submisiion that failed because of Kaggle error?</p>

## Comment 3536035

- Author: Sundareswaran Rajaguru
- Posted: 2026-10-09T16:23:33.203Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, my submission has been showing “Notebook Running” for more than 24 hours.</p>
<ul>
<li>Submission ID: 56936938</li>
<li>Submission file: submission.zip</li>
<li>Submission time: October 8, 2026, at 05:32:06 UTC (11:02:06 AM IST)</li>
<li>Kaggle API status: PENDING</li>
</ul>
<p>I saw your announcement about rerunning submissions affected by resource-allocation and queueing issues. Could you please check whether my submission is still progressing or stuck in the L4x4 evaluation queue?</p>
<p>Should I continue waiting, or will this submission be checked as part of the rerun? I would prefer not to resubmit and consume another daily submission slot unnecessarily.</p>
<p>Thank you!</p>

## Comment 3534068

- Author: vovshvl
- Posted: 2026-10-07T09:25:02.783Z
- Votes: 2

<p>My submission  has just failed after 15 h with kaggle error, so is there smth that can be done to resolve it ?</p>

## Comment 3537604

- Author: ghassan chebli
- Posted: 2026-10-12T19:55:08.367Z
- Votes: -1

<p>Hi there, my submission has been running for 17hr, any help or suggestions?</p>

## Comment 3537718

- Author: Kino Lutor
- Posted: 2026-10-13T00:31:16.143Z
- Votes: 0
- Reply to: 3537604

<p>The same problem</p>

## Comment 3537603

- Author: Andrey Akulin
- Posted: 2026-10-12T19:53:44.803Z
- Votes: -1

<p>Hello again. Can you please take a look at my submission. It is running for 1 day already. Thanks</p>

## Comment 3535319

- Author: 
- Posted: 2026-10-08T15:57:25.687Z
- Votes: 1

<p>Hey! Seems like there was an issue.
But what shall we do of the one waste submission of ours?</p>

## Comment 3535291

- Author: Timothy Sigafoos
- Posted: 2026-10-08T15:32:56.707Z
- Votes: 1

<p>Good morning sorry to pile on our last two also had an error it seems like a lot of errorsshould we try and resubmit or wait until further notice?</p>
<p>"A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists."</p>

## Comment 3535296

- Author: Timothy Sigafoos
- Posted: 2026-10-08T15:39:34.593Z
- Votes: 0
- Reply to: 3535291

<p>Sorry here are the IDs
Submission ID 56925229    Oct 8 00:05
Submission ID 56903771    Oct 7 07:20</p>

## Comment 3537050

- Author: Nir Aberman
- Posted: 2026-10-11T19:06:35.717Z
- Votes: -1

<p>what to do please? my submission is scoring for 48h? i cant submit until this is resolved</p>

## Comment 3534851

- Author: Manny_Jain
- Posted: 2026-10-08T03:23:58.270Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> ok, our two submission failed the same way. Both ended in ERROR with "A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists.":</p>
<p>56887814 (Oct 6, 18:03 UTC), 
56905362 (Oct 7, 08:22 UTC): </p>
<p>Both are YAML/prompt bundles, and both pass the harness's submission checks locally. Our two earlier submissions (56795767, 56833374) scored normally. Could you include both in the rerun? Thanks!</p>

## Comment 3534815

- Author: Zhan Billy
- Posted: 2026-10-08T02:23:48.307Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, my submission 56885658 (Oct 6, 16:20 UTC) ended in ERROR with "A system error. Please try resubmitting…" after about 15 hours, the same pattern as #746480. It is a config-only bundle with the two sample adapters, 8 min/task and 28 tool calls. Could you include it in the rerun? Thank you so much!</p>

## Comment 3534581

- Author: yashraj2308
- Posted: 2026-10-07T20:26:16.583Z
- Votes: 1

<p>for all those who are having gpu running out issues you can use google collab and link your kaggle notebook to google collab which will provide few extra compute hours</p>

## Comment 3536754

- Author: Andrey Akulin
- Posted: 2026-10-11T06:43:48.590Z
- Votes: -1

<p>Hi. Can you please take a look at my submission. It is running for 2 days already. Thanks</p>

## Comment 3536727

- Author: astha singh
- Posted: 2026-10-11T05:20:06.027Z
- Votes: -1

<p>Hi, my S4 submission has remained at “Notebook Running” for approximately two days. It was submitted on October 9 and uses the single-agent shell repair loop. The submission details still show no score or more specific execution status.</p>
<p>Could you please confirm whether this is waiting for L4x4 resources, actively executing, or stalled during evaluation? If it is stuck because of the current queueing issue, is a rerun possible?</p>
<p>I have not submitted a duplicate. Thank you.</p>

## Comment 3536488

- Author: 
- Posted: 2026-10-10T14:08:41.550Z
- Votes: -1

<p>My submission is running for 14hours +</p>

## Comment 3536388

- Author: Kevin E R MILLE
- Posted: 2026-10-10T09:36:28.747Z
- Votes: -1

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Submission 56960867, account kevinermille, has remained PENDING since October 8, 15:40 UTC, with no score or error. ( 42h ago)</p>
<p>A new submission is rejected because our team already has one pending submission, despite today’s allowance being unused.</p>
<p>Could you please cancel/reset 56960867 only and release the pending slot, ideally before 08:00 HKT / 00:00 UTC? Please preserve our other submissions.</p>

## Comment 3529544

- Author: Ryan Holbrook
- Posted: 2026-09-28T13:17:43.667Z
- Votes: 3

<p>Hi everyone,</p>
<p>I'm going to pause the rescore until we can resolve the queueing for the L4x4 machines. I will get it going as soon as I can.</p>

## Comment 3532859

- Author: Seif Eddine Achour
- Posted: 2026-10-04T23:28:43.277Z
- Votes: 0
- Reply to: 3529544

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> was the issue resolved?</p>

## Comment 3535488

- Author: Bath-Water
- Posted: 2026-10-08T19:09:54.960Z
- Votes: 0
- Reply to: 3529544

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, our two submissions ended in ERROR with "A system error. Please try resubmitting…" — same pattern as reported here:
• 56900501 (Oct 7)
• 56927955 (Oct 8, v10: bf16+linear-LoRA, 5min/task)
Both pass validate_directory locally. Could you include them in the rerun and restore the daily slots? Thanks!</p>

## Comment 3536085

- Author: Nir Aberman
- Posted: 2026-10-09T17:50:08.977Z
- Votes: 2
- Reply to: 3529544

<p>will submissions be returned or the deadline extended? my submission is "scoring" for 2 days and i cant submit until it ends.</p>

## Comment 3529441

- Author: Dmitry Sokolevski
- Posted: 2026-09-28T09:16:17.263Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , I have a different kind of problem: I launched my notebook and it sat in the queue for 5 hours; it then ran for another 5 hours on GPU, but 10 hours were deducted from my GPU quota.</p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F6426555%2Fcdb41f54dd33c19d64f033761ce05143%2FScreenshot%202026-09-28%20121340.png?generation=1790586918749457&amp;alt=media" alt="">
<img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F6426555%2F4e9af6877fd480b4797be84dfea0cce0%2FScreenshot%202026-09-28%20121422.png?generation=1790586928959343&amp;alt=media" alt=""></p>

## Comment 3529475

- Author: parthenos
- Posted: 2026-09-28T10:40:31.003Z
- Votes: 1
- Reply to: 3529441

<p>same here. its showing 2x the notebook runtime</p>

## Comment 3529491

- Author: Penguin
- Posted: 2026-09-28T11:18:47.027Z
- Votes: 2
- Reply to: 3529475

<p>i think they forgot to mention here but like in arc agi 2, where the same gpus are provided, they too take double the time from your gpu quota  </p>

## Comment 3528757

- Author: parthenos
- Posted: 2026-09-26T12:19:31.400Z
- Votes: 1

<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F15559822%2Fff13fb1fad0d64c49eb279c792d21451%2FScreenshot%202026-09-26%20174740.png?generation=1790425085487856&amp;alt=media" alt=""></p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F15559822%2Faf4d11095086d1b7ed9ab27ab52bd6c7%2FScreenshot%202026-09-26%20174858.png?generation=1790425153277741&amp;alt=media" alt=""></p>
<p>when i click 'submit', submission fails instantly sue to system error</p>

## Comment 3528777

- Author: Ryan Holbrook
- Posted: 2026-09-26T13:43:51.750Z
- Votes: 0
- Reply to: 3528757

<p>Has this submission run successfully in the past? I'm seeing <code>Did not find output file 'submission.zip' in the submitted Notebook.</code></p>

## Comment 3529487

- Author: parthenos
- Posted: 2026-09-28T11:11:59.483Z
- Votes: 1
- Reply to: 3528777

<p>if i 'save version', successfully run the notebook and then 'submit', then the submission is scored </p>
<p>but if i click 'submit' b4 saving the notebook, it fails</p>

## Comment 3529541

- Author: Ryan Holbrook
- Posted: 2026-09-28T13:12:55.657Z
- Votes: 2
- Reply to: 3528777

<p>I think this is WAI. Your notebook needs to generate a submission file (<code>submission.zip</code>) before that submission can be scored. The workflow seems a little confusing, though. I will give feedback to the team.</p>

## Comment 3542627

- Author: 大师在流浪
- Posted: 2026-10-22T06:54:54.020Z
- Votes: 0

<p>Hello organizers,</p>
<p>Could you check the first exception and failure stage for submission <strong>57505903</strong>?</p>
<ul>
<li>Submitted: <strong>2026-10-22 02:18:29 UTC</strong>. Observed terminal by <strong>06:27:16 UTC</strong>, under 4h09m including queue time.</li>
<li>UI: <strong>Notebook Threw Exception</strong>, no public score. API: COMPLETE, empty score, generic unhandled-error description.</li>
<li>Bundle SHA256: <code>7981d72240c6ebb68296c32e97751909e771e1de184b7a8bf40521b59b4522d8</code>.</li>
<li>Three files only: <code>agent.yaml</code>, <code>eval_config.yaml</code>, <code>prompts/system.md</code>; no LoRA or custom Python/Skill files.</li>
<li>31B QAT; 8 minutes, 28 tools, 80 turns, 300-second command timeout. Temperature 0.2, top_p 0.95, output 8192, thinking 4096.</li>
<li>The same frozen configuration completed our public-task development run. Our earlier B18 submission <strong>57464586</strong> scored <strong>0.18</strong> with 6 minutes and a shorter prompt; model/sampling/tool settings were the same. This is not a byte-identical comparison.</li>
</ul>
<p>Please confirm whether the failure occurred during model startup, agent compilation/config loading, task execution, or scoring, and share the exception type and first relevant stack frames if possible. If it was an infrastructure failure, could the original submission be rerun without modifying the bundle?</p>
<p>We have not resubmitted and are preserving the original files. Thank you.</p>

## Comment 3542247

- Author: ensevengg
- Posted: 2026-10-21T16:44:14.760Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, submission 57480561 (Oct 21, 11:57 UTC) failed with "Notebook Threw Exception", no score. 31B, no LoRA, validates and runs locally. Looks like the same ServerStartupError issue from today. Could you check and rerun? Thanks!</p>

## Comment 3541775

- Author: Bogdan Sburlea
- Posted: 2026-10-20T19:47:06.430Z
- Votes: 0

<p>Hello Kaggle team,</p>
<p>I would appreciate some clarification regarding submission failures in the Gemma 4 Developer Agent Competition.</p>
<p>I have submitted two versions of my agent:</p>
<ul>
<li>Candidate 1: Failed with a Kaggle Error.</li>
<li>Candidate 3: Failed with a Notebook Timeout after an extended evaluation period.</li>
</ul>
<p>Candidate 3 uses the officially supported Gemma 4 31B quantized model and the declarative agent configuration.</p>
<p>I understand from other discussions that there have been infrastructure issues involving GPU availability and submission evaluation.</p>
<p>Could you please clarify:</p>
<ol>
<li>Whether these failures might be related to the reported infrastructure problems.</li>
<li>Whether affected submissions will be automatically rerun.</li>
<li>Whether the Notebook Timeout indicates that my agent exceeded its execution budget or that the evaluation notebook exceeded its overall runtime limit.</li>
<li>How participants can distinguish infrastructure failures from problems in their own agents.</li>
</ol>
<p>I have invested substantial effort in developing and testing this agent, but I have not yet been able to obtain a single leaderboard score.</p>
<p>Without reliable evaluation feedback, it is difficult to determine whether changes improve the agent or even whether a submission is functioning correctly.</p>
<p>I appreciate the work involved in running this competition and would be grateful for guidance on how to proceed.</p>
<p>Thank you.</p>

## Comment 3537760

- Author: dongfangdaguo
- Posted: 2026-10-13T03:16:11.430Z
- Votes: 0

<p>Hi Kaggle team,</p>
<p>I'm experiencing repeated "Kaggle Error" failures when submitting to the Gemma 4 Developer Agent Competition.</p>
<p><strong>Notebook:</strong> <a href="https://www.kaggle.com/code/dongfangdaguo/notebook4dac4495b7" target="_blank">https://www.kaggle.com/code/dongfangdaguo/notebook4dac4495b7</a></p>
<p><strong>Failed submissions:</strong></p>
<ul>
<li>Version 3: Two failures</li>
<li>Version 6: One failure</li>
</ul>
<p>The notebook itself runs successfully. Version 6 completed in 23.4 seconds using 4×L4 GPUs with Internet disabled.</p>
<p>The output file <code>submission.zip</code> was generated successfully (7,981 bytes). I also verified that all six files match my original submission and that the Agent configuration passes the official compiler.</p>
<p>However, the competition submissions return "Kaggle Error" without a detailed explanation.</p>
<p>Could you please check the evaluation backend logs and clarify whether this is an infrastructure issue or a problem with my submission configuration?</p>
<p>If these submissions were affected by the reported infrastructure issues, would they be eligible for re-evaluation?</p>
<p>Thank you very much for your help!</p>

## Comment 3537663

- Author: 
- Posted: 2026-10-12T22:11:23.660Z
- Votes: 0

[deleted or unavailable]

## Comment 3536308

- Author: 
- Posted: 2026-10-10T04:49:55.930Z
- Votes: 0

[deleted or unavailable]

## Comment 3536297

- Author: 
- Posted: 2026-10-10T04:13:04.740Z
- Votes: 0

[deleted or unavailable]

## Comment 3535818

- Author: 
- Posted: 2026-10-09T09:27:17.680Z
- Votes: 0

[deleted or unavailable]

## Comment 3535551

- Author: 
- Posted: 2026-10-08T21:32:53.697Z
- Votes: 0

[deleted or unavailable]

## Comment 3535527

- Author: 
- Posted: 2026-10-08T20:23:14.717Z
- Votes: 0

[deleted or unavailable]

## Comment 3535523

- Author: 
- Posted: 2026-10-08T20:17:31.187Z
- Votes: 0

[deleted or unavailable]

## Comment 3535494

- Author: 
- Posted: 2026-10-08T19:15:02.000Z
- Votes: 0

[deleted or unavailable]

## Comment 3535466

- Author: 
- Posted: 2026-10-08T18:33:55.903Z
- Votes: 0

[deleted or unavailable]

## Comment 3535458

- Author: 
- Posted: 2026-10-08T18:24:43.990Z
- Votes: 0

[deleted or unavailable]

## Comment 3535405

- Author: 
- Posted: 2026-10-08T17:22:27.137Z
- Votes: 0

[deleted or unavailable]

## Comment 3535402

- Author: 
- Posted: 2026-10-08T17:19:50.783Z
- Votes: 0

[deleted or unavailable]

## Comment 3535383

- Author: 
- Posted: 2026-10-08T17:07:24.823Z
- Votes: 0

[deleted or unavailable]

## Comment 3535345

- Author: 
- Posted: 2026-10-08T16:24:20.467Z
- Votes: 0

[deleted or unavailable]

## Comment 3535339

- Author: 
- Posted: 2026-10-08T16:17:37.530Z
- Votes: 0

[deleted or unavailable]

## Comment 3535304

- Author: 
- Posted: 2026-10-08T15:45:18.333Z
- Votes: 0

[deleted or unavailable]

## Comment 3535286

- Author: 
- Posted: 2026-10-08T15:32:06.530Z
- Votes: 0

[deleted or unavailable]

## Comment 3535282

- Author: 
- Posted: 2026-10-08T15:24:26.763Z
- Votes: 0

[deleted or unavailable]

## Comment 3535245

- Author: 
- Posted: 2026-10-08T14:28:56.940Z
- Votes: 0

[deleted or unavailable]

## Comment 3535207

- Author: 
- Posted: 2026-10-08T13:23:12.473Z
- Votes: 0

[deleted or unavailable]

## Comment 3535202

- Author: 
- Posted: 2026-10-08T13:15:12.410Z
- Votes: 0

[deleted or unavailable]

## Comment 3535167

- Author: 
- Posted: 2026-10-08T12:32:44.050Z
- Votes: 0

[deleted or unavailable]

## Comment 3535174

- Author: 
- Posted: 2026-10-08T12:39:17.917Z
- Votes: 0
- Reply to: 3535167

[deleted or unavailable]

## Comment 3535230

- Author: 
- Posted: 2026-10-08T14:05:14.670Z
- Votes: 0
- Reply to: 3535174

[deleted or unavailable]

## Comment 3535162

- Author: 
- Posted: 2026-10-08T12:21:45.070Z
- Votes: 0

[deleted or unavailable]

## Comment 3535137

- Author: 
- Posted: 2026-10-08T11:35:40.190Z
- Votes: 0

[deleted or unavailable]

## Comment 3535128

- Author: 
- Posted: 2026-10-08T11:18:04.747Z
- Votes: 0

[deleted or unavailable]

## Comment 3535068

- Author: 
- Posted: 2026-10-08T09:13:02.230Z
- Votes: 0

[deleted or unavailable]

## Comment 3535060

- Author: 
- Posted: 2026-10-08T08:59:31.720Z
- Votes: 0

[deleted or unavailable]

## Comment 3534881

- Author: 
- Posted: 2026-10-08T04:03:23.140Z
- Votes: 0

[deleted or unavailable]

## Comment 3534867

- Author: 
- Posted: 2026-10-08T03:41:41.467Z
- Votes: 0

[deleted or unavailable]

## Comment 3534865

- Author: 
- Posted: 2026-10-08T03:38:29.633Z
- Votes: 0

[deleted or unavailable]

## Comment 3534785

- Author: 
- Posted: 2026-10-08T01:28:09.870Z
- Votes: 0

[deleted or unavailable]

## Comment 3534781

- Author: 
- Posted: 2026-10-08T01:17:11.033Z
- Votes: 0

[deleted or unavailable]

## Comment 3534775

- Author: 
- Posted: 2026-10-08T01:10:15.820Z
- Votes: 0

[deleted or unavailable]

## Comment 3534763

- Author: 
- Posted: 2026-10-08T00:44:08.843Z
- Votes: 0

[deleted or unavailable]

## Comment 3534728

- Author: 
- Posted: 2026-10-07T23:12:01.017Z
- Votes: 0

[deleted or unavailable]

## Comment 3534718

- Author: 
- Posted: 2026-10-07T22:50:45.167Z
- Votes: 0

[deleted or unavailable]

## Comment 3534693

- Author: 
- Posted: 2026-10-07T22:18:28.667Z
- Votes: 0

[deleted or unavailable]

## Comment 3534670

- Author: 
- Posted: 2026-10-07T21:59:18.367Z
- Votes: 0

[deleted or unavailable]

## Comment 3534588

- Author: 
- Posted: 2026-10-07T20:31:59.583Z
- Votes: 0

[deleted or unavailable]

## Comment 3534587

- Author: 
- Posted: 2026-10-07T20:30:24.910Z
- Votes: 0

[deleted or unavailable]

## Comment 3534507

- Author: 
- Posted: 2026-10-07T19:11:37.200Z
- Votes: 0

[deleted or unavailable]

## Comment 3534496

- Author: 
- Posted: 2026-10-07T18:57:43.667Z
- Votes: 0

[deleted or unavailable]

## Comment 3534356

- Author: 
- Posted: 2026-10-07T16:59:22.107Z
- Votes: 0

[deleted or unavailable]

## Comment 3534301

- Author: 
- Posted: 2026-10-07T16:27:43.017Z
- Votes: 0

[deleted or unavailable]

## Comment 3534260

- Author: 
- Posted: 2026-10-07T15:51:07.787Z
- Votes: 0

[deleted or unavailable]

## Comment 3534168

- Author: 
- Posted: 2026-10-07T14:17:00.503Z
- Votes: 0

[deleted or unavailable]

## Comment 3534181

- Author: 
- Posted: 2026-10-07T14:35:07.157Z
- Votes: 0
- Reply to: 3534168

[deleted or unavailable]

## Comment 3534043

- Author: 
- Posted: 2026-10-07T07:48:22.010Z
- Votes: 0

[deleted or unavailable]

## Comment 3533452

- Author: 
- Posted: 2026-10-06T05:16:18.670Z
- Votes: 0

[deleted or unavailable]

## Comment 3529495

- Author: 
- Posted: 2026-09-28T11:26:27.437Z
- Votes: 0

[deleted or unavailable]

## Comment 3529269

- Author: 
- Posted: 2026-09-27T19:02:53.183Z
- Votes: 0

[deleted or unavailable]

## Comment 3529183

- Author: 
- Posted: 2026-09-27T15:32:53.583Z
- Votes: 0

[deleted or unavailable]

## Comment 3529214

- Author: 
- Posted: 2026-09-27T16:53:16.997Z
- Votes: 0
- Reply to: 3529183

[deleted or unavailable]

## Comment 3529416

- Author: 
- Posted: 2026-09-28T07:26:45.590Z
- Votes: 0
- Reply to: 3529183

[deleted or unavailable]

## Comment 3529434

- Author: 
- Posted: 2026-09-28T08:45:28.917Z
- Votes: 1
- Reply to: 3529416

[deleted or unavailable]

## Comment 3528853

- Author: 
- Posted: 2026-09-26T17:32:31.097Z
- Votes: 0

[deleted or unavailable]

## Comment 3528765

- Author: 
- Posted: 2026-09-26T12:53:15.053Z
- Votes: 0

[deleted or unavailable]

## Comment 3535185

- Author: 
- Posted: 2026-10-08T12:51:34.380Z
- Votes: 0

[deleted or unavailable]

## Comment 3529255

- Author: 
- Posted: 2026-09-27T18:44:50.763Z
- Votes: 0

[deleted or unavailable]

