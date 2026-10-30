# "Notebook Threw Exception" on a non-LoRA submission that validates and compiles locally

- archived_at: 2026-10-26T10:37:08Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751339

- Author: Sultan Fawad
- Posted: 2026-10-21T13:18:53.695Z
- Votes: 18

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>,
I have a submission ID 57474927 returned Notebook Threw Exception with no score. I've ruled out what I can locally and would appreciate a look at the log.</p>
<p>I ran a submission just a day earlier and that one worked just fine.
What changed was that I added my own eval_config.yaml, rewrote the system.md prompt and lowered max_output_tokens, and no adapters for it either.</p>
<p>evaluation:
  max_time_minutes: 5
  max_tool_calls: 40
  max_turns: 80
  timeout_seconds: 300</p>
<p>Questions:</p>
<ol>
<li>Could you check the log for submission 57474927 and relay it?</li>
<li>As per a previous post, a ServerStartupError is uncaught and ends rerun before task, is that the only uncaught path, or can load_submission_eval_config() also fail this way?</li>
<li>Are the budgets above within what the scorer expects within the 12-hour cap?</li>
</ol>
<p>Happy to share the bundle or rerun anything useful.</p>

## Comment 3542818

- Author: Ryan Holbrook
- Posted: 2026-10-22T13:45:08.967Z
- Votes: 2

<p>Hi <a href="/sultanfawad" target="_blank">@sultanfawad</a> and everyone,</p>
<p>This looks like a failure on our side. We're investigating the root cause and will rerun any submissions that failed on account of it.</p>
<p>Our apologies for the incident.</p>

## Comment 3542825

- Author: tammamalasha
- Posted: 2026-10-22T13:59:39.693Z
- Votes: 0
- Reply to: 3542818

<p>I have this issue three times i lost 3 dayes </p>

## Comment 3543000

- Author: 
- Posted: 2026-10-22T18:56:47.480Z
- Votes: -1
- Reply to: 3542818

[deleted or unavailable]

## Comment 3543956

- Author: Ayush Thakur
- Posted: 2026-10-24T12:52:06.113Z
- Votes: 0
- Reply to: 3542818

<p>Hey <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> is this fixed on your end?</p>

## Comment 3543522

- Author: Zehao Zhao
- Posted: 2026-10-23T15:27:24.300Z
- Votes: -1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , same issue for our team. Could you include these in the rerun?</p>
<p>57477114, submitted 2026-10-21: "Notebook Threw Exception", no score
57507851, submitted 2026-10-22: same error, no score
Both are prompt-only bundles (4 files, no adapters), both pass adk_submission validation locally. Thanks!</p>

## Comment 3543517

- Author: tammamalasha
- Posted: 2026-10-23T15:07:41.110Z
- Votes: -1

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>  do you know if the issue is solved </p>

## Comment 3543445

- Author: Дворкин Евгений Владимирович
- Posted: 2026-10-23T12:46:17.927Z
- Votes: -2

<p>Hi everyone!</p>
<p>I've run into the same issue. Version 17 of my notebook was scored successfully at 0.15, but versions 19 and 21 both failed with <code>Notebook Threw Exception</code> after I made changes to the system prompt.</p>
<p>The notebook itself runs without errors and successfully generates <code>submission.zip</code>.</p>
<p>My failed submission IDs:</p>
<ul>
<li>Version 19: <strong>57479594</strong></li>
<li>Version 21: <strong>57537713</strong></li>
</ul>
<p>I'd appreciate it if these two submissions could also be included in the reruns. Thanks!</p>

## Comment 3543423

- Author: Marcin Edward Adamczyk
- Posted: 2026-10-23T12:20:49.047Z
- Votes: -1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, same issue for our team. Could you include these two in the rerun?</p>
<ul>
<li>57469124, submitted 2026-10-21 06:16 UTC: COMPLETE with no score,
"Your notebook hit an unhandled error while rerunning your code." (less than 3 h after submit)</li>
<li>57530251, submitted 2026-10-22 15:40 UTC: COMPLETE with no score.</li>
</ul>
<p>Both are 31B base model, no LoRA adapter. Both zips pass adk_submission.validate_directory,
and the same harness setup scored 0.12 twice (57036038, 57354973).
Thank you!</p>

## Comment 3542168

- Author: g john rao
- Posted: 2026-10-21T13:58:19.337Z
- Votes: 2

<p>yeah same issue for me aswell, two identical submissions, two different errors - scoring error and exception error </p>

## Comment 3543786

- Author: Konstantin Simonchik
- Posted: 2026-10-24T02:01:17.170Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, thanks for looking into this. Adding one more affected submission for the rerun:</p>
<ul>
<li>57480512 (2026-10-21 11:55 UTC): "Your notebook hit an unhandled error while rerunning your code" less than an hour after submission, no score.</li>
</ul>
<p>The same notebook version (identical submission.zip) was resubmitted as 57506125 on 2026-10-22 and ran to completion with a score, so the failure doesn't look package-related. Could you please include 57480512 in the reruns? Thank you!</p>

## Comment 3543765

- Author: Chih-Kai Wang
- Posted: 2026-10-24T00:52:12.090Z
- Votes: 0

<p>Adding our IDs for the rerun: 57501847 (Oct 22 00:06 UTC) failed with "notebook hit an unhandled error" in under 30 minutes; the same harness scored normally on Oct 19-20 and our wheelhouse has not changed since Oct 12. Thanks for rerunning these.</p>

## Comment 3543643

- Author: roll0ver
- Posted: 2026-10-23T19:22:27.023Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Two submissions from us, both a prompt/config-only bundle with no adapters, for the incident you described. 57455672 (Oct 20, 23:13 UTC) ended with “Your notebook hit an unhandled error while rerunning your code.” 57479824 (Oct 21, 11:35 UTC), the byte-identical ZIP (sha256 6ff73d104725…4887, verified against the downloaded submission), ended with “Your submission notebook exceeded the allowed runtime.” Could you confirm (1) whether 57455672 is covered by the rerun, and (2) whether the runtime message on 57479824 is a genuine timeout or a symptom of the same scorer-side failure? We’re holding further submissions on this ZIP until we know. Thanks.</p>

## Comment 3543547

- Author: Dr ChandraShekar
- Posted: 2026-10-23T16:17:27.663Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Thank you for confirming the scorer-side failure and for planning reruns. Could you please include our two affected submissions?</p>
<ul>
<li>57464948 (2026-10-21 04:12 UTC)</li>
<li>57503836 (2026-10-22 01:02 UTC)</li>
</ul>
<p>Both show COMPLETE with an empty score and no error message. Both are byte-identical to 57396050 (2026-10-19), which scored normally (SHA-256 b9a81e76b651934a603555e7a64f0574b4322e6991ec1de07f194771394e0f08; details in my comment of 21 Oct above). Prompt-only bundle, no LoRA adapter. Thank you!</p>

## Comment 3543352

- Author: Binh Thanh
- Posted: 2026-10-23T09:19:35.450Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , thanks for looking into this. Our team was hit by the same scorer-side failure. Two of our submissions ended with "Your notebook hit an unhandled error while rerunning your code…" (Notebook Threw Exception), with no traceback:</p>
<p>Submission 57463521 — 2026-10-21 03:24 UTC
Submission 57511251 — 2026-10-22 05:26 UTC</p>
<p>Both were built from the same kernel version that scored normally on 2026-10-19 (submission 57376939, public 0.13). Nothing in the bundle changed between the scored run and the failed ones. We'd be very grateful if these two could be included in the rerun, or the daily quota credited back. Thank you for your help!</p>

## Comment 3543346

- Author: Nazmul Huda
- Posted: 2026-10-23T09:00:04.487Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, same issue for us: submissions 57471712 (Oct 21) and 57509224 (Oct 22), both "unhandled error", prompt-only bundles (4 files, no adapters). Could you include both in the rerun? Thanks!</p>

## Comment 3543295

- Author: zhudong1949
- Posted: 2026-10-23T06:15:04.017Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Hi, same issue. submit id 57529699</p>

## Comment 3543293

- Author: MY
- Posted: 2026-10-23T06:10:04.843Z
- Votes: 0

<p>Submission 57541670 (sent 2026-10-23 00:01 UTC) completed about 4.4 h later with a public score of 0.00 and no error message; the same zip (sha256 fc854bb4…) scored 0.15 as 57456916 on 10-21. Could it be included in the reruns?</p>

## Comment 3543202

- Author: whoami
- Posted: 2026-10-23T02:32:40.100Z
- Votes: 0

<p>same with submission 57534634 (it is a base-model submission with no lora adapter), would appreciate if it was included in the reruns</p>

## Comment 3543034

- Author: eviltsundera
- Posted: 2026-10-22T20:00:34.147Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , same issue for me: 57475322 and 57501138, both failed ~20–30 min in with "unhandled error". Same zip (31B + zero-init r16 LoRA); it runs cleanly on 4×L4 with the Getting Started cells. Could you include both in the rerun? Thanks!</p>

## Comment 3542861

- Author: In5an1ty W. L.
- Posted: 2026-10-22T15:13:16.290Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> I also meet the same issue on my latest submission 57520582 .</p>

## Comment 3542820

- Author: Diosnys Ferreira
- Posted: 2026-10-22T13:46:16.277Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Same "Notebook Threw Exception" for us on two submissions (IDs: <strong>_ on Oct 21, _</strong> on Oct 22). Both bundles have the same structure as our submission of Oct 20, which ran on the scorer until the time limit; only eval_config.yaml changed (time budget reduced to 5 min/task). No adapters, no .pyc, real timestamps, and it compiles locally with the official wheelhouse. Could you check whether these failed at inference-server startup and, if so, restore the slots? Thanks!</p>

## Comment 3542817

- Author: Nicola Bova
- Posted: 2026-10-22T13:44:14.003Z
- Votes: 0

<p>Hi, did you get any update from the organizers or identify the cause? I’m seeing the same issue.</p>
<p>Submission <strong>57525032</strong> failed after approximately <strong>22 minutes</strong> with “Notebook Threw Exception.” The ZIP contains only <code>agent.yaml</code>, <code>configs/sampling.yaml</code>, <code>eval_config.yaml</code>, and <code>prompts/system.md</code>—no adapters or extraneous files. It passes local validation and compilation with <code>adk-submission 0.2.13</code> and <code>swegemma 0.2.11</code>.</p>
<p>My previous submission <strong>57496795</strong> scored <strong>0.13</strong>. Comparing the actual ZIPs, the model, tools, sampling settings and evaluation budgets are identical. Only the system prompt, agent name and YAML comments changed.</p>
<p>Have you received a traceback or confirmation of whether your failure happened during model startup or after task execution began?</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Could you please check the failing stage and first exception for <strong>57525032</strong> as well?</p>

## Comment 3542776

- Author: Jason Krijgsman
- Posted: 2026-10-22T12:30:38.340Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> <a href="/herbison" target="_blank">@herbison</a>, I have another matching failure: submission 57521679, submitted on 22 October at 12:54 Amsterdam time.</p>
<p>It used the exact same ZIP as submission 57497100, which scored 0.15. I verified that both archives have SHA-256:</p>
<p>97c6e6394b49de46218901b58a636550f45e71b34bbe26b411dd5c7c78976212</p>
<p>My package includes a LoRA adapter. The adapter, prompt, sampling settings and evaluation limits were unchanged between these two submissions.</p>
<p>The API reports COMPLETE, but no score, with this error:</p>
<p>"Your notebook hit an unhandled error while rerunning your code. Note that the hidden dataset can be larger/smaller/different than the public dataset"</p>
<p>The failed evaluation also consumed the daily slot. The submission-limits API reports numToday: 1 and numAllowedNow: 0, and a retry was refused.</p>
<p>Could you inspect submission 57521679, share the failure stage and first exception, and rerun it or restore the slot if the failure was on the scoring infrastructure?</p>
<p>Thank you.</p>

## Comment 3542736

- Author: rutashubanyuma nestory
- Posted: 2026-10-22T10:28:06.937Z
- Votes: 0

<p>Same "Notebook Threw Exception" here, on two submissions in two days:</p>
<p>57487946 (Oct 21, 15:29 UTC)
57517061 (Oct 22, 08:30 UTC)
Both are plain bundles with no adapters. The second differs from our submission 57441494 (Oct 20, scored 0.12) only by one number in a prompt file ("at most 5 tool calls" changed to "at most 3"). The tools, sampling, eval_config.yaml and sub-agent wiring are identical. The API shows status COMPLETE, no score, total_bytes 0 and the generic error text. It matches the failures other teams report in this thread since about 04:00 UTC on Oct 21.</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> <a href="/herbison" target="_blank">@herbison</a> could you:</p>
<p>tell us whether these runs stopped before the first task (for example at inference-server startup), and give the first exception;
restore the two daily slots if this was scorer-side;
say in the error text whether the failure happened before the first task, so teams can tell an infrastructure failure from a bug in their own bundle.
Happy to share the bundle if useful.</p>

## Comment 3542678

- Author: Mohammad Shadab Alam
- Posted: 2026-10-22T08:51:27.747Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , 
I am encountering the same issue. I submitted two identical notebooks one was scored successfully three days ago, while the other failed yesterday with a "<strong>Notebook Threw Exception</strong>" error.</p>
<p>Given that multiple participants are reporting similar failures, this appears to indicate a potential platform-level issue rather than a problem with individual notebook implementations.</p>
<p>Could you please investigate whether there have been any recent changes or infrastructure issues affecting notebook execution and scoring?</p>

## Comment 3542676

- Author: K1taIkuyo
- Posted: 2026-10-22T08:46:49.637Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , my recent two submissions meet the same issue, "Notebook threw exception" after running for about  or less than 4 hours. Compared to the version previously submitted sucessfully, I only made slightly changes on the system prompt, lowered the max_output_tokens and max_tool_calls. </p>
<p>My submissions files include:</p>
<pre><code>submission.zip
├── agent.yaml
├── configs/
│   └── sampling.yaml 
├── prompts/
│   └── system.md  
└── eval_config.yaml
</code></pre>
<p>and nothing else. I have no idea what happens on my submissions. Is there any problems on the scorer?</p>
<p>Thanks!</p>

## Comment 3542654

- Author: Minghao Xia
- Posted: 2026-10-22T07:53:31.950Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, we encountered a similar issue with submissions 57474864 and 57512520, using the exact same non-LoRA ZIP. Our previously scored E24 package uses identical evaluation budgets. Could you check whether these failures occurred during model-server startup, evaluation-config loading, or after task execution began? We have not reproduced the exception locally.</p>

## Comment 3542651

- Author: Yann
- Posted: 2026-10-22T07:37:55.203Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Same "Notebook Threw Exception" here, deterministic across two submissions of the same zip:</p>
<ul>
<li>57468528 (Oct 21, 06:00 UTC)</li>
<li>57512474 (Oct 22): same zip, failed again within ~20 min, so it is not a runtime/timeout issue</li>
</ul>
<p>The zip is a plain declarative bundle with 4 files at the root: agent.yaml, configs/sampling.yaml, eval_config.yaml, prompts/system.md. There are no .pyc files, no <strong>pycache</strong> and no extra folder. CRCs are valid, and official_validate passes locally with the wheelhouse.</p>
<p>Out of 14 zips I have submitted, this is the only one whose entries carry the ZIP epoch timestamp (1980-01-01 00:00) and mode 0644. It was built by a deterministic zipper. All our other zips were built with Python zipfile using real mtimes (mode 0666), and they all ran fine. Could the scorer be choking on the 1980 timestamps, for example when it re-zips or builds a wheel, which fails on timestamps before 1980?</p>
<p>Could you share the traceback for these two submissions, or confirm whether this is related to the Oct 21 incident others reported in this thread? </p>
<p>Thanks</p>

## Comment 3542369

- Author: shoulderpain
- Posted: 2026-10-21T20:04:00.450Z
- Votes: 0

<p>Same issue. No error locally. "Notebook Threw Exception" for a while after submission.</p>

## Comment 3542523

- Author: shoulderpain
- Posted: 2026-10-22T02:59:14.897Z
- Votes: 0
- Reply to: 3542369

<p>Tried another notebook. But got "Notebook Threw Exception" again.</p>

## Comment 3543528

- Author: shoulderpain
- Posted: 2026-10-23T15:43:06.290Z
- Votes: 0
- Reply to: 3542523

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, would it be possible to help rerun the affected notebooks:
57506037
57485407
Thanks for your help!</p>

## Comment 3542187

- Author: Dr ChandraShekar
- Posted: 2026-10-21T15:06:58.110Z
- Votes: 0

<p>Adding one more data point that may help isolate this, because in our case the package itself is ruled out:</p>
<ul>
<li>Submission 57464948 (2026-10-21 04:12 UTC): COMPLETE with an empty score and no error message.</li>
<li>The submitted zip is byte-identical to our submission 57396050 (2026-10-19), which scored normally (public 0.08). SHA-256 of both files: b9a81e76b651934a603555e7a64f0574b4322e6991ec1de07f194771394e0f08</li>
<li>The adk-submission wheelhouse has not changed between the two runs (last updated 2026-10-12), so the same bytes went through the same pipeline and one run scored while the other did not.</li>
</ul>
<p>Together with 57452423, 57469833, 57471486 and 57474927 reported here and in related threads on the same morning, this looks like a scorer or infrastructure issue rather than individual configurations. If that is confirmed, would it be possible to restore the affected daily slots? Thank you for looking into it.</p>

