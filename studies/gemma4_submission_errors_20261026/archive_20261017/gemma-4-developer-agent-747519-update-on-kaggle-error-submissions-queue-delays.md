# Update on "Kaggle Error" Submissions & Queue Delays

- archived_at: 2026-10-17T09:07:27Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519

- Author: Dustin
- Posted: 2026-10-08T22:09:44.425Z
- Votes: 34

<p>Hi everyone,</p>
<p>I wanted to give an update on the long submission wait times and "Kaggle Error" failures many of you have been seeing over the past couple of days.</p>
<h2>What Happened</h2>
<p>Due to very high submission volume using L4s, submission jobs have been facing long queue times before actually getting a machine to run. Submissions that waited &gt;15h to start were being marked as “Kaggle Error” even if they eventually did run.</p>
<h2>What We Fixed</h2>
<ol>
<li><strong>Extended Queue Timeout:</strong> We've drastically extended the queue allowance so submissions will no longer be timed out while waiting to run.  </li>
<li><strong>Scoring Submissions that had Queue Timeouts:</strong> We are actively reprocessing all affected submissions from the past few days. If your notebook ran to completion and produced a valid submission file, it is being scored and published to the leaderboard automatically. You should already see scores showing up on the leaderboard now.  </li>
<li><strong>Queue Wait Times:</strong> to even some of the load on the pool, we are implementing a pending submission limit (separate from the 1/day limit). If your team's previous submission is still scoring, you will need to wait until it finishes to submit again.</li>
</ol>
<h2>What This Means for You</h2>
<ul>
<li><strong>No action needed:</strong> You do not need to resubmit or contact support to recover an affected run; our batch recovery is processing them directly.  </li>
<li><strong>Monitor this post for updates</strong></li>
</ul>
<p>Thanks for your patience while we sort this out, and sorry for the frustration it caused over the last few days.</p>

## Comment 3538956

- Author: Kitxuu
- Posted: 2026-10-15T03:52:23.930Z
- Votes: 1

<p>Hi, I’m still encountering the “Kaggle Error” even though my submission log reports “success.” Could you clarify why this issue persists? Will the affected submission be rerun automatically and receive a score later?</p>

## Comment 3536532

- Author: Dustin
- Posted: 2026-10-10T16:01:50.570Z
- Votes: 6

<p>The current queue delay is around ~33h, so yes, your submission isn't stuck, its making its way towards the front of a long line of submissions. If its been &gt;33h, its likely running right now and your score will arrive once it finishes, scores have continued to work its just incredibly high demand and finite supply.</p>
<p>Thanks for your patience everyone, we will continue to do what we can.</p>

## Comment 3536971

- Author: tammamalasha
- Posted: 2026-10-11T15:51:18.420Z
- Votes: 2
- Reply to: 3536532

<p>My submission has been stuck in processing for more than 24 hours, without completing or providing any results.</p>
<p>Unfortunately, this issue has also prevented me from submitting another notebook the following day, causing me to lose valuable competition time and submission opportunities.</p>

## Comment 3538109

- Author: Dustin
- Posted: 2026-10-13T17:55:30.980Z
- Votes: 3
- Reply to: 3536532

<p>Update: Queue delay has fallen to around ~14h, its <em>slowly</em> going down, but most runs should finish within ~24hish of submit now.</p>

## Comment 3538124

- Author: Yurnero
- Posted: 2026-10-13T18:11:27.923Z
- Votes: 2
- Reply to: 3538109

<p>Thanks! That "pending sub" change was very smart. I think we lost <strong><em>at most</em></strong> 2-3 submissions which is basically nothing</p>

## Comment 3539745

- Author: Moez Ur Rehman
- Posted: 2026-10-16T12:05:48.467Z
- Votes: -2
- Reply to: 3536532

<p>My submission is currently in process for the last &gt; 15 hours. If I will be eventually receiving an error, then how will I be able to update it and submit a new prediction since the error is due to the long wait time in the queue.  However, again submitting it will cost me a submission, which I could have used for another submission and other than this, waiting this long for the scores will also cost me a day or days of the competition and its valuable time. How will I be able to know if my errored submission due to (long waiting time) will directly be scored without submitting again? Kindly assist in these issues as this will cost all os us the valuable time.</p>

## Comment 3535616

- Author: Yurnero
- Posted: 2026-10-09T00:03:34.570Z
- Votes: 12

<blockquote>
  <p>Queue Wait Times: to even some of the load on the pool, we are implementing a pending submission limit (separate from the 1/day limit). If your team's previous submission is still scoring, you will need to wait until it finishes to submit again.</p>
</blockquote>
<p>Do we have a guarantee that our submissions will score within 48 hours (ideally we want them to score <strong>at most</strong> within 24 hours)? Otherwise, we will just lose 1 submission. </p>

## Comment 3535942

- Author: Ryan Holbrook
- Posted: 2026-10-09T13:25:11.667Z
- Votes: 2
- Reply to: 3535616

<p>It's possible, yes, that you will lose a daily submission this way. Unfortunately, even after doubling the number of L4 machines, we were still seeing the queue grow without bounds. Since, at the moment, it doesn't look like we'll be able to increase our supply of GPUs, we have to reduce somehow the submission demand instead.</p>

## Comment 3535947

- Author: Yurnero
- Posted: 2026-10-09T13:35:29.807Z
- Votes: 0
- Reply to: 3535942

<p>Yea, number of participants is just wild this year… </p>
<p>Can Kaggle possibly make it like 1 submission a day per all competitions with 4xL4 inference? So 1 person wont be able to use 3 instances (2 ARC and 1 for gemma competition) daily, for example</p>

## Comment 3535951

- Author: Yurnero
- Posted: 2026-10-09T13:40:12.487Z
- Votes: 1
- Reply to: 3535942

<p>Also, I think some drastic measures are possible. For example, disable completely 4xL4 notebooks. Yea, some participants wont be able to even submit, but I’m afraid the queue will only grow overtime and we will have to wait for 3-4 days to submit…</p>

## Comment 3535953

- Author: Dustin
- Posted: 2026-10-09T13:41:31.030Z
- Votes: 1
- Reply to: 3535942

<p>Additionally, if you're in this boat, everyone is, so while it's understandably frustrating, it is fair. That's why giving more subs won't help, since it'll just mean even longer wait times.</p>

## Comment 3535954

- Author: Yurnero
- Posted: 2026-10-09T13:43:02.790Z
- Votes: 2
- Reply to: 3535942

<p>Its fine for me 100% within some reasonable bounds. I dont want to end up in the situation, where my final submission will wait a week in a queue and wont even score before the deadline</p>

## Comment 3535969

- Author: g john rao
- Posted: 2026-10-09T14:04:08.677Z
- Votes: 1
- Reply to: 3535942

<p>yeah, this sounds better, i thought of it as limiting participants to max 3 simultaneous competitions (with no restrictions to joining though, only submissions gets capped)</p>
<p>GPU usage will only grow with time, kaggle needs to come up with something sooner than later. </p>
<p>this competition is hot, aligns with current state of real world LLM usecases. </p>
<p>skills gained here applies to literally everything going forward</p>

## Comment 3535991

- Author: Dustin
- Posted: 2026-10-09T14:57:49.450Z
- Votes: 3
- Reply to: 3535942

<p>Currently, the queue is very long, however the recent submission limit that we introduced has bounded queue growth, and the queue is draining very slowly.</p>
<p>If the number of teams actively submitting doesn't drastically increase, the queue should stabilize back down to the "daily" submission rate (where each run starts and finishes within the same day), though it may take ~a week for that to happen since there is a backlog to burn down.</p>

## Comment 3535999

- Author: Yurnero
- Posted: 2026-10-09T15:10:09.823Z
- Votes: 0
- Reply to: 3535942

<p>Thanks! I guess a week is pretty safe. Will see</p>

## Comment 3536909

- Author: Debasish Mohanta
- Posted: 2026-10-11T13:47:48.230Z
- Votes: 0

<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F14563206%2F16f18400fc28d87d417dbff9dabc2926%2FScreenshot%20from%202026-10-11%2019-12-44.png?generation=1791726217220319&amp;alt=media" alt=""></p>
<p>Hi Team! My previous submission has been running for more than 24 hours, which is preventing me from making any new submissions. Could you please look into this and help resolve it?</p>

## Comment 3536972

- Author: tammamalasha
- Posted: 2026-10-11T15:52:06.773Z
- Votes: 1

<p>Unfortunately, this issue has also prevented me from submitting another notebook the following day, causing me to lose valuable competition time and submission opportunities.</p>

## Comment 3535713

- Author: Bharat
- Posted: 2026-10-09T04:46:34.147Z
- Votes: 6

<p>My submission is running from more than a day now ~27hrs</p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F2411334%2Fa518e1a223fe5cbb4ef7f14fe4eda9ad%2FScreenshot%20from%202026-10-09%2010-12-28.png?generation=1791521045837838&amp;alt=media" alt="submission"></p>
<p>Now I want to create another submission for today but can't due to the new limit</p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F2411334%2F8d0d6e377ec2d07e6c73ceefba7c16f6%2FScreenshot%20from%202026-10-09%2010-12-34.png?generation=1791521016328994&amp;alt=media" alt="limit error"></p>
<p>So, if a submission is in queue for long time, we can loose one day's submission right?
If it is in the queue for 2 days we will loose 2 submissions?
May I know what is the new queue time limit?
We also can't even stop the existing submission to submit a new one.</p>

## Comment 3536695

- Author: Arul Oly
- Posted: 2026-10-11T03:37:30.270Z
- Votes: 0
- Reply to: 3535713

<p>Mine also has the same issue. </p>

## Comment 3536131

- Author: Ayush Thakur
- Posted: 2026-10-09T19:28:39.497Z
- Votes: 4

<p>It would be super useful to cancel a pending run ideally with some. visibility on current status of the said pending run. Say I have a better idea to try but because a pending run is stuck for a day, I just cannot plan the next set of experiments. I would imagine many try to make a submission to be able to come to a result overnight and then plan the next day accordingly. Maybe some more control would be nice. I understand this is a fundamental product feature ask but maybe putting it on a roadmap would be appreciated. thanks.</p>

## Comment 3536493

- Author: Prometheus
- Posted: 2026-10-10T14:18:13.310Z
- Votes: 1

<p>Is this contest even a legitimate contest if no one can submit without error? I can’t even get a base line submission. </p>

## Comment 3536161

- Author: Dmitry Sokolevski
- Posted: 2026-10-09T20:23:45.980Z
- Votes: 1

<p>My latest submission has been running for over 2 days now</p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F6426555%2F0e8eec11e6be9245fbac10ec10676729%2F2026-10-10%20000404.png?generation=1791579900966110&amp;alt=media" alt=""></p>

## Comment 3536181

- Author: Dmitry Sokolevski
- Posted: 2026-10-09T21:20:22.613Z
- Votes: 1
- Reply to: 3536161

<blockquote>
  <p>Scoring Submissions that had Queue Timeouts</p>
</blockquote>
<p>I also have two submission.zip files that didn't work previously with kaggle error; can they be scored, or is that only for notebooks that generated a valid submission.zip?</p>

## Comment 3536361

- Author: Dmitry Sokolevski
- Posted: 2026-10-10T07:38:17.757Z
- Votes: 0
- Reply to: 3536161

<p>Upd: ended with notebook timeout </p>

## Comment 3536327

- Author: Manny_Jain
- Posted: 2026-10-10T05:51:38.407Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Could you please extend the final submission deadline by a few days? We’re losing quite a bit of time, and an extension would give everyone a fair chance to plan and complete their remaining submissions.</p>

## Comment 3536081

- Author: Harsha
- Posted: 2026-10-09T17:39:04.990Z
- Votes: 1

<p>Submission 56949985 (team Harsha) has been pending since 2026-10-08 10:50 UTC, over 30 hours. Could you check whether it's still queued or needs re-processing? Thanks.````</p>

## Comment 3535777

- Author: Haywood Ublome
- Posted: 2026-10-09T07:41:35.857Z
- Votes: 1

<p>Hi <a href="/herbison" target="_blank">@herbison</a> — following up on Gholamali's question above, since it affects how we test locally.
Did the scorer move to swegemma 0.2.10 / adk_submission 0.2.13, and if so, when? The wheelhouse we pulled gives us
swegemma 0.2.7 / adk_submission 0.2.12 (the Sep 30 build), so we are validating against those.
Three things it would help to know:
Which versions is the scorer running right now, and were they changed between Oct 6 and Oct 8? That window is
when the "A system error" reports start.
Is there anything in 0.2.10 / 0.2.13 that changes how a submission is compiled or run — tool registration,
eval_config fields, compaction defaults, the patch collection step? We would rather find out from the changelog
than from a failed submission.
Where do we get the current wheels, so local validation matches the scorer? If the published wheelhouse is
still on 0.2.7 / 0.2.12, could it be refreshed?
Also, on the new pending-submission limit: with queue waits of 20-27 h being reported, a submission that sits in the
queue past 00:00 UTC costs us that day's submission as well as the slot it is occupying. Could you confirm whether a
submission that is still PENDING when the daily limit resets blocks the next day's attempt, and whether there is any
way to cancel a queued submission?
Thanks for the update and the reruns — our 56894166 came back and scored.</p>

## Comment 3536170

- Author: Dustin
- Posted: 2026-10-09T20:49:18.683Z
- Votes: 1
- Reply to: 3535777

<p>I think Ryan covers that in this comment:
<a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519#3535930" target="_blank">https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519#3535930</a></p>

## Comment 3536017

- Author: MY
- Posted: 2026-10-09T15:47:58.583Z
- Votes: 1

<p>Rather than just making it random and unpredictable with increased timeouts, just make it one submission every 2 days so we can plan our research/submit cycles.</p>

## Comment 3535743

- Author: Aker
- Posted: 2026-10-09T06:18:33.950Z
- Votes: -1

<p>Hello, is this because Kaggle doesn't have sufficient computing resources?
Maybe ask Google for more GPUs.</p>

## Comment 3535620

- Author: Wilmer E. Henao
- Posted: 2026-10-09T00:26:49.087Z
- Votes: 2

<p>I have a submission that already timed out and shows up as failed…</p>
<p>but it's still running.</p>

## Comment 3536767

- Author: Shayani Roy
- Posted: 2026-10-11T07:32:07.727Z
- Votes: -2

<p>Hi team!
I’ve run into a technical hiccup. My notebook has been running for over 12+ hrs, and it’s blocking my submission, and since I already have an updated version ready, I can’t submit it until this is resolved. Could you please help?
Thanks so much.</p>

## Comment 3536647

- Author: Ahmed Almarwani
- Posted: 2026-10-10T22:46:57.263Z
- Votes: -1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> -- our submission 56996213 has been PENDING since 2026-10-09 06:35 UTC (~40h now), well past the recent ~33h queue estimate, and it's blocking new uploads under the 1-pending limit. Could you confirm it's still progressing (not stuck), and is there any way to expedite or clear it so we can use today's submission slot? Thanks for the updates so far!</p>

## Comment 3536694

- Author: Dustin
- Posted: 2026-10-11T03:24:22.950Z
- Votes: 1
- Reply to: 3536647

<p>33h is the approximate <em>queue</em> wait time, then you have to wait your submission <em>runtime</em> before it gets scored.
Your submission looks like it finished and results were posted now.</p>

## Comment 3536565

- Author: Varun Agnihotri
- Posted: 2026-10-10T17:14:44.370Z
- Votes: -1

<p>My submission is running from more than 24 hours. <img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F28373464%2Ff6747f30029d4eb6ea1083679a77e7df%2FScreenshot_20261010_223958.png?generation=1791652309294770&amp;alt=media" alt=""></p>
<p>Due, to which I am not even able to make my new submissions. Please, let us know if any action is required from our side.</p>

## Comment 3536518

- Author: John Wegis
- Posted: 2026-10-10T15:26:40.460Z
- Votes: -1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, our submission 56980374 (Oct 9, 00:13 UTC) has been PENDING for ~39 hours and is blocking our next submission under the pending limit. Could you confirm it's still queued (not stuck)? We'd like it scored rather than cancelled. Thanks!</p>

## Comment 3536452

- Author: Santi M
- Posted: 2026-10-10T12:33:30.240Z
- Votes: -1

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> <a href="/herbison" target="_blank">@herbison</a> Our submission (ref 56972471) has been in SubmissionStatus.PENDING for over 36 hours (submitted 2026-10-08 20:50 UTC). It is currently blocking our next daily submission due to the pending limit. Could you please cancel or unstick ref 56972471 so we can submit our updated candidate? Thank you!</p>

## Comment 3539941

- Author: Samuel Xu
- Posted: 2026-10-16T19:56:02.417Z
- Votes: 0

<p>I keep hitting "Notebook Timeout" errors - is this the kaggle error that is noted here or is this something about my submission being misconfigured?</p>

## Comment 3539781

- Author: Moez Ur Rehman
- Posted: 2026-10-16T14:06:19.493Z
- Votes: 0

<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F22372197%2F0d5f0e81f74210f568c09f300675107a%2Fnotebook%20timeout%20error.jpg?generation=1792159501495914&amp;alt=media" alt=""></p>
<p>I have received this timeout error now. What should I do? Should I rerun that same notebook again or wait for automatic scoring? Kindly help me with this issue!!!</p>

## Comment 3539783

- Author: Dustin
- Posted: 2026-10-16T14:11:28.583Z
- Votes: 1
- Reply to: 3539781

<p><a href="https://www.kaggle.com/code-competition-debugging" target="_blank">https://www.kaggle.com/code-competition-debugging</a></p>

## Comment 3539998

- Author: Sincere Bailey
- Posted: 2026-10-16T21:50:50.240Z
- Votes: 0
- Reply to: 3539781

<p>SAME FOR ME</p>

## Comment 3539751

- Author: Maren Sajdaras
- Posted: 2026-10-16T12:45:34.567Z
- Votes: 0

<p>You mention the usage of L4 gpu for the Kaggle error reason, but how do you explain Kaggle error appearance also in submission that do not use the L4 gpu? An brief response will help us to understand better the error </p>

## Comment 3539786

- Author: Dustin
- Posted: 2026-10-16T14:17:38.940Z
- Votes: 0
- Reply to: 3539751

<p>L4 usage caused a very specific class of Kaggle Error, there are other errors that can occur that are a different class.
The queueing error was just a widespread issue with how long the L4 queue got, which has been long fixed now.</p>

## Comment 3539805

- Author: Ryan Holbrook
- Posted: 2026-10-16T14:53:23.407Z
- Votes: 1
- Reply to: 3539751

<p>It's most likely because your <code>submission.zip</code> isn't in the proper format. Use the sample submission as a guide and make sure there aren't any extraneous files (like pycache <code>.pyc</code> files) included.</p>

## Comment 3539727

- Author: Sincere Bailey
- Posted: 2026-10-16T11:31:13.943Z
- Votes: 0

<p>my agent has been running in submission for 16 hours, i think something wrong with your backend servers or its like really deep in the tasks because I may be a bit  scared for a low score also excited  for a high one cause if my predictions our true for this competition in arc agi 3 competition a massive leaderboard spike is gonna happen</p>

## Comment 3539440

- Author: Kitxuu
- Posted: 2026-10-16T00:13:57.143Z
- Votes: 0

<p>Hi Team,</p>
<p>I can submit and can get a success run from the log. But I can not see it on my past submission list nor can I see a score. And It seems not consuming my daily submission quota as well. Can anyone help with that?</p>
<p>Thanks!</p>

## Comment 3539441

- Author: Kitxuu
- Posted: 2026-10-16T00:14:41.303Z
- Votes: 0
- Reply to: 3539440

<p><a href="/herbison" target="_blank">@herbison</a> <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> </p>

## Comment 3539049

- Author: Ruoxuan Teng
- Posted: 2026-10-15T08:19:29.270Z
- Votes: 0

<p>Hi <a href="/herbison" target="_blank">@herbison</a> <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>,</p>
<p>I’m experiencing a similar issue: my saved notebook version completes successfully and produces submission.zip, but the competition submission fails almost immediately with “Kaggle Error — A system error.”</p>
<p>Latest submission ID: 57214092
Notebook version ID: 358528068
Notebook: <a href="https://www.kaggle.com/code/ruoxuanteng/gemma-4-agent-budget-fit-single-agent/notebook?scriptVersionId=358528068" target="_blank">https://www.kaggle.com/code/ruoxuanteng/gemma-4-agent-budget-fit-single-agent/notebook?scriptVersionId=358528068</a></p>
<p>Thank you for your help!</p>

## Comment 3539366

- Author: Dustin
- Posted: 2026-10-15T20:13:40.147Z
- Votes: 1
- Reply to: 3539049

<p>Can you try again? There was a bug when submitting from an interactive session (worked fine when submitting from an already run save version) but it should be fixed now.</p>

## Comment 3539530

- Author: Ruoxuan Teng
- Posted: 2026-10-16T04:48:44.710Z
- Votes: 0
- Reply to: 3539366

<p>Thanks — just resubmitted and it’s now correctly showing as Scoring. Appreciate the quick fix!</p>

## Comment 3538557

- Author: Prakash2006
- Posted: 2026-10-14T13:52:10.757Z
- Votes: 0

<p>HI Team..</p>
<p>My submission has been stuck in processing for more than 24 hours, without completing or providing any results.</p>
<p>Unfortunately, this issue has also prevented me from submitting another notebook the following day, causing me to lose valuable competition time and submission opportunities.</p>

## Comment 3538574

- Author: Dustin
- Posted: 2026-10-14T14:16:32.237Z
- Votes: 0
- Reply to: 3538557

<p>You submitted ~19h ago, your submission is still running.</p>

## Comment 3538895

- Author: Prakash2006
- Posted: 2026-10-14T23:47:03.223Z
- Votes: 0
- Reply to: 3538574

<p>So how to fix as it has already been a day for the submission </p>

## Comment 3539188

- Author: Dustin
- Posted: 2026-10-15T14:45:36.973Z
- Votes: 0
- Reply to: 3538574

<p>Your submission finished by the time you posted that?</p>

## Comment 3539276

- Author: Prakash2006
- Posted: 2026-10-15T17:32:52.030Z
- Votes: 0
- Reply to: 3538574

<p>My Submission failed that what I see in submissions</p>

## Comment 3538454

- Author: Santanu Banerjee
- Posted: 2026-10-14T08:37:29.447Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> <a href="/herbison" target="_blank">@herbison</a>, team InSociEUP here.</p>
<p>Submission 56765863 (2026-10-02 04:43 UTC) has been PENDING for 12 days. It is an accidental duplicate: a single API call created two submissions 0.3 s apart from the same notebook version, and its twin 56765864 was scored normally (0.08).</p>
<p>Since the pending-submission limit went live, every new submission from our team is rejected with "Your team already has 1 pending submissions" (FAILED_PRECONDITION), so we have not been able to submit since 2026-10-08.</p>
<p>Could you cancel or fail 56765863 so the team can submit again? We don't need it scored. Thank you!</p>

## Comment 3538801

- Author: Dustin
- Posted: 2026-10-14T19:55:34.573Z
- Votes: 0
- Reply to: 3538454

<p><a href="/santanubanerjee9" target="_blank">@santanubanerjee9</a> You had a different kind of "stuck" submission, I think I errored it out for you, can you check?</p>

## Comment 3538006

- Author: Bogdan Sburlea
- Posted: 2026-10-13T14:33:58.327Z
- Votes: 0

<p>The submission was marked “Kaggle Error” within minutes, although the packaging notebook completed successfully in 23 seconds and generated a valid submission.zip output.</p>
<p>Does the automatic recovery process also cover immediate “Kaggle Error” failures, or only submissions that exceeded the previous queue timeout?</p>
<p>We would like to avoid consuming another daily submission if the original can be recovered.</p>

## Comment 3538034

- Author: Dustin
- Posted: 2026-10-13T15:28:58.670Z
- Votes: 0
- Reply to: 3538006

<p>The recovery process was a one-time thing, not continuous and was specific to one kind of issues (queue wait timeout).
In your case, it seems like you hit submit before your submission.zip was ready, you can try resubmitting it.
Kaggle Error should not consume a submission anyway.</p>

## Comment 3537256

- Author: 
- Posted: 2026-10-12T08:38:00.373Z
- Votes: 0

[deleted or unavailable]

## Comment 3536844

- Author: 
- Posted: 2026-10-11T10:44:38.717Z
- Votes: 0

[deleted or unavailable]

## Comment 3536832

- Author: 
- Posted: 2026-10-11T10:19:53.920Z
- Votes: 0

[deleted or unavailable]

## Comment 3536264

- Author: 
- Posted: 2026-10-10T02:46:38.573Z
- Votes: 0

[deleted or unavailable]

## Comment 3536247

- Author: 
- Posted: 2026-10-10T01:48:34.443Z
- Votes: 0

[deleted or unavailable]

## Comment 3536449

- Author: 
- Posted: 2026-10-10T12:26:21.673Z
- Votes: 2
- Reply to: 3536247

[deleted or unavailable]

## Comment 3536232

- Author: 
- Posted: 2026-10-10T00:59:38.657Z
- Votes: 0

[deleted or unavailable]

## Comment 3536109

- Author: 
- Posted: 2026-10-09T18:57:55.243Z
- Votes: 0

[deleted or unavailable]

## Comment 3536065

- Author: 
- Posted: 2026-10-09T17:06:49.043Z
- Votes: 0

[deleted or unavailable]

## Comment 3536055

- Author: 
- Posted: 2026-10-09T16:45:52.740Z
- Votes: 0

[deleted or unavailable]

## Comment 3536058

- Author: 
- Posted: 2026-10-09T16:53:08.253Z
- Votes: 0
- Reply to: 3536055

[deleted or unavailable]

## Comment 3536029

- Author: 
- Posted: 2026-10-09T16:09:28.290Z
- Votes: 0

[deleted or unavailable]

## Comment 3535694

- Author: 
- Posted: 2026-10-09T04:00:07.197Z
- Votes: 0

[deleted or unavailable]

## Comment 3535665

- Author: 
- Posted: 2026-10-09T02:33:57.353Z
- Votes: 0

[deleted or unavailable]

## Comment 3535582

- Author: 
- Posted: 2026-10-08T22:21:18.533Z
- Votes: 0

[deleted or unavailable]

## Comment 3535930

- Author: 
- Posted: 2026-10-09T13:08:24.290Z
- Votes: 2
- Reply to: 3535582

[deleted or unavailable]

## Comment 3536228

- Author: 
- Posted: 2026-10-10T00:42:27.730Z
- Votes: 0
- Reply to: 3535930

[deleted or unavailable]

## Comment 3538552

- Author: 
- Posted: 2026-10-14T13:42:51.250Z
- Votes: 0

[deleted or unavailable]

## Comment 3538065

- Author: 
- Posted: 2026-10-13T16:33:27.920Z
- Votes: -1

[deleted or unavailable]

## Comment 3536696

- Author: 
- Posted: 2026-10-11T03:37:58.563Z
- Votes: 1

[deleted or unavailable]

## Comment 3536190

- Author: 
- Posted: 2026-10-09T22:03:38.407Z
- Votes: 0

[deleted or unavailable]

## Comment 3535581

- Author: 
- Posted: 2026-10-08T22:20:10.927Z
- Votes: 0

[deleted or unavailable]

## Comment 3535591

- Author: 
- Posted: 2026-10-08T22:48:06.903Z
- Votes: 0

[deleted or unavailable]

