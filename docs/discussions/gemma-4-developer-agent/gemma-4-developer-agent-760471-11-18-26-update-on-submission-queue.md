# 11/18/26 Update on Submission Queue

- archived_at: 2026-11-28T02:28:10Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760471

- Author: Ashley Oldacre
- Posted: 2026-11-19T18:29:01.843Z
- Votes: 12

<p>Hi everyone,</p>
<p>We've seen questions about longer-than-usual submission turnaround times in the competition, so I wanted to share a quick update on what's happening.</p>
<h3>What's Happening</h3>
<p>Due to very high submission volume combined with long average notebook runtimes (~9–10 hours per submission) and finite L4 GPU capacity, submissions are currently spending ~8–9 hours in the queue before starting execution, followed by ~2–2.5 hours for scoring.</p>
<p>Everything is working as intended—submissions are being processed steadily and are not timing out while waiting in the queue.</p>
<h3>Current Turnaround Times</h3>
<p>Right now, most notebook submissions (~94%) are completing end-to-end in under 24 hours (typically around 20–24 hours total from submission to leaderboard score).</p>
<h3>What This Means for You</h3>
<p>No action needed: If your submission shows as pending/queued, it is safely in line and will run and score automatically. You do not need to cancel or resubmit.</p>
<ul>
<li>Earlier stuck submissions cleared: We also resolved an issue from last week that left some submissions stuck in pending, and the affected stuck submissions were cleared so teams could submit again.
Plan ahead: Please keep the ~20–24 hour turnaround time in mind when planning your submissions, especially as we get closer to deadlines.</li>
</ul>
<p>Thanks for your patience!</p>

## Comment 3559516

- Author: angelgldh
- Posted: 2026-11-25T18:40:20.137Z
- Votes: 3

<p>hi Kaggle team <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a>,</p>
<p>Submissions are now taking up to 30 hours to run. With 7 days left, that leaves only 2-3 more attempts, even though the daily cap would allow one per day. IMO we'd lose about 5 attempts right when iteration matters most.</p>
<p>I know this isn't easy to fix (I cannot imagine the complexity of the infrastructure needed to serve 7,000+ participants, thank you so much for organizing this), but here's a suggestion that might help: could each participant be allowed 2 submissions running in parallel? The 24-hour cap would still apply, so we could submit once every 24 hours even if the previous run hasn't finished. Then the last 3-4 days would be a freeze window with no new submissions, so every queued run can finish and we can choose our final submission.</p>
<p>This would let everyone use the full remaining time without changing the deadline. just throwing out an idea that might help</p>
<p>Thanks again for all your work on this!</p>

## Comment 3559213

- Author: Mantas
- Posted: 2026-11-25T00:41:19.503Z
- Votes: 4

<p>As more and more people are submitting their best attempts, submission time will only grow exponentially. Now it takes 30-40h, in a couple days it will be 50-60h so we're left with 2 submissions max. Can you at least extend the deadline for people who have less than 4 submissions? I.e., let everyone submit the final tries; it's unfair as others don't even get the chance to participate with the final efforts ready.</p>
<p>People expected to get at least a few tries in the final week yet we only get one - that's absolutely unfair and you should have noted in description that queues can reach 3-5 days towards the deadline (or at least mention GPU capacity is severely limited) so everyone could try their attempts sooner. If you could let us use our own GPU quota that would also be acceptable.</p>

## Comment 3558912

- Author: TheFusionCube
- Posted: 2026-11-24T10:58:24.303Z
- Votes: 1

<p>As the submissions are still extremely slow despite this post, can we get a longer deadline? Like a month or two. </p>

## Comment 3558427

- Author: Dipam Chakraborty
- Posted: 2026-11-23T09:28:32.080Z
- Votes: 4

<p>My last 2 submissions ran for around 29 hours each, unless more capacity is added its reasonable to expect that time will increase much more on the last few days. Essentially we're getting less than 1 submission per day as the deadline approaches. I completely understand if capacity cannot be added, but would highly appreciate there is some clarity on whether the last day's submision will be considered for the final leaderboard, otherwise at current wait time increases its possible that submission made 2 days before the deadline also do not get a score before the leaderboard reveal.</p>

## Comment 3558537

- Author: Alvaro Camacho De Pass
- Posted: 2026-11-23T15:36:54.983Z
- Votes: 2
- Reply to: 3558427

<p>One specific point that would help a lot: if a submission is still pending at the Dec 2 23:59 UTC deadline, can it be selected as one of the two final submissions, and will it be scored and counted on the private leaderboard? And if a team selects no finals, does automatic selection include submissions still pending at the deadline, or only those already scored?</p>

## Comment 3558588

- Author: Deenadayalan Kuravar
- Posted: 2026-11-23T17:43:56.987Z
- Votes: 1
- Reply to: 3558427

<p>mine too last two submissions timed out</p>

## Comment 3558938

- Author: J Muzhen
- Posted: 2026-11-24T13:18:18.113Z
- Votes: 1
- Reply to: 3558427

<p>Yes, in my opinion, letting existing submissions run after the competition deadline would be a fair way to make up for the growing queues</p>

## Comment 3559359

- Author: MRIGESH_THAKUR
- Posted: 2026-11-25T10:23:14.317Z
- Votes: 0
- Reply to: 3558427

<p>Yup same for me it's running for over a day now :( </p>

## Comment 3557946

- Author: Jason Krijgsman
- Posted: 2026-11-21T20:44:33.980Z
- Votes: 3

<p>Queue seems to be growing longer. I am expecting high demand going into the final week. Can any improvements be made to avoid having to wait multiple days for your submission to clear. Thanks all for the hard work.</p>

## Comment 3558905

- Author: Jason Krijgsman
- Posted: 2026-11-24T10:42:47.407Z
- Votes: 0
- Reply to: 3557946

<p>The latest submission was close to 32 hours. We would really appreciate reply from the organizers on this. We've been pouring resources, time and money into this competition. The long queue times and general reliability issues have occured multiple times in the last two months. Please scale up the infrastructure or extend the deadline so the long lead times matter less. It would be a real dissapointment if participants had to rush their final solution 4 days early just so they fit within schedule.</p>

## Comment 3557564

- Author: TheFusionCube
- Posted: 2026-11-20T20:04:09.030Z
- Votes: 2

<p>Can't GDM expand capacity for this hackathon?</p>

## Comment 3557170

- Author: VELVRIN
- Posted: 2026-11-19T23:53:37.563Z
- Votes: 3

<p>Hi <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a> / Kaggle team, given the recent queue delays and rescoring updates, could you please confirm whether the December 2, 2026 final submission deadline is remaining as scheduled, or if there are any plans to extend it? Thanks in advance!</p>

## Comment 3557081

- Author: Spirit de bourges
- Posted: 2026-11-19T18:36:09.073Z
- Votes: 3

<p>Hi Ashley, </p>
<p>Is it possible to submit (add to the queue) a new submission while the previous one, made the day before, is still being evaluated?</p>
<p>-&gt; There are only a few days left, so this is quite important :(</p>

## Comment 3557712

- Author: Nir Aberman
- Posted: 2026-11-21T06:29:34.517Z
- Votes: -1

<p>Hi <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a>, could you tell us the failure stage or exception class of our submission
"EDITLORA" (team niraberman, submitted Nov 20 ~06:30 Israel time)? It ended with
"Notebook Threw Exception". It is a 31B bundle with a LoRA adapter (r16, q/o/down_proj,
layers 30-59, 52 MB). Knowing whether it failed at adapter loading or mid-run would let us
fix the right thing. Thank you!</p>

## Comment 3560449

- Author: Johnson Jesu Rajan
- Posted: 2026-11-28T00:49:17.420Z
- Votes: 0

<p>Hi <a href="/herbison" target="_blank">@herbison</a> <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, my submission ref <strong>58957360</strong> (user johnsonjesuraja, notebook gemma-4-agent-budget-fit-single-agent, Version 2) has been PENDING since 2026-11-26 16:51 UTC, now over 30 hours, with no score or error. The notebook itself finished normally and produced submission.zip. Since only one submission can be pending at a time, this is blocking my daily submissions before the Dec 2 deadline. Could you check whether it's still queued or stuck, and rerun it or mark it as errored if it's stuck? Thank you!</p>

## Comment 3560331

- Author: Amanie El-Hajj
- Posted: 2026-11-27T17:41:07.693Z
- Votes: 0

<p>Is there any new update ? </p>
<p>Is there please a way to allow people to submit their 1x a day without blocking ? Or at least allow us to pick after the submission the ones we want to submit, considering there is no way to pick the submission in progress? </p>

## Comment 3559798

- Author: Jason Krijgsman
- Posted: 2026-11-26T11:53:48.213Z
- Votes: 0

<p><a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a> <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> <a href="/herbison" target="_blank">@herbison</a> Hi all, any update on this? I think the community would appreciate a timely reply on this matter since it's so critical for their submissions. </p>

## Comment 3559763

- Author: Michael Jordan
- Posted: 2026-11-26T09:28:15.593Z
- Votes: 0

<p>Escalation (third report): ref 58872395 (our V-d config, submitted Nov 25 06:37 UTC) is now at ~35 hours pending — our third submission in a row to exceed the 20-24h window, following one that completed with NO score at all (58799005, still unexplained). With ~5 days left, 1-pending limit, and turnarounds drifting toward 40h+, each of our remaining 3-4 attempts is now decisive for whether we can even reach the silver band. We would greatly appreciate: (1) confirmation that 58872395 is progressing normally, and (2) any official guidance on expected turnarounds this week so teams can plan their final attempts. Thank you!</p>

## Comment 3559581

- Author: Jorge Romero
- Posted: 2026-11-25T22:32:01.737Z
- Votes: 0

<p>Thanks for letting us know. I appreciate your help!</p>

## Comment 3559349

- Author: M.Ahmed
- Posted: 2026-11-25T10:05:30.883Z
- Votes: 0

<p>Hi <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a> , my first submission took a little over 25 hours end to end, and my second has been running for more than 14 hours so far. At this pace I can realistically fit about two more attempts before the deadline, which makes it hard to learn anything from one result before committing to the next.</p>
<p>A few options would help a lot, if any of them are feasible:</p>
<ol>
<li>Showing an estimated start time or queue position on the Submissions page, so we can plan around it.</li>
<li>Letting a team replace its own pending submission while it is still waiting in the queue, so a slot isn't spent on a version we have already improved.</li>
<li>Extending the deadline by a few days, so everyone gets a fair number of final attempts.</li>
</ol>
<p>I understand GPU capacity is limited, and I appreciate any option you can offer. Thank you.</p>

## Comment 3559306

- Author: Michael Jordan
- Posted: 2026-11-25T06:49:23.433Z
- Votes: 0

<p>Update on ref 58799005: it has now flipped to COMPLETE (Nov 25, ~06:3x UTC, ~31.4h after submission) but with NO public score — the submissions CSV shows an empty score field. Our previous draw (58729426) scored immediately on completion, so this looks like a scoring-run failure rather than a queue delay. Could the team check what stage it failed at (exception class / logs)? This matters because with queues at 31h+ and only ~1 pending allowed, a burned draw costs a full day of our remaining attempts. Thanks!</p>

## Comment 3559270

- Author: Michael Jordan
- Posted: 2026-11-25T03:28:13.727Z
- Votes: 0

<p>Second follow-up: ref 58799005 is now at ~36.5 hours pending (submitted Nov 23, 23:14 UTC) — past our previous 31.3h draw and the community's 29-32h reports. Could someone from the team confirm whether it's still in the normal queue? Understanding whether &gt;36h pendings are expected this week would help us decide how to spend our remaining submission attempts before Dec 2. Thanks!</p>

## Comment 3559215

- Author: Michael Jordan
- Posted: 2026-11-25T00:47:03.960Z
- Votes: 0

<p>Follow-up: our submission ref 58799005 (submitted Nov 23, 23:14 UTC) has now been pending ~33.5 hours — beyond both our previous draw (31.3h) and the community-reported 29-32h range. Could the team confirm it's still progressing normally? Also, given Mantas's point that queues may reach 50-60h near the deadline, an official answer on whether submissions still pending at Dec 2 23:59 UTC will be scored would really help teams plan their final attempts. Thanks!</p>

## Comment 3558569

- Author: Michael Jordan
- Posted: 2026-11-23T17:15:34.630Z
- Votes: 0

<p>Hi <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a>, thank you for this update. Could you please take a quick look at our submission ref 58729426 (submitted Nov 22, 15:54 UTC)? It has been pending ~26 hours now, slightly beyond the 20–24h range mentioned above — just checking it's still queued normally rather than stuck. Also echoing Alvaro's question: with turnarounds now stretching to 26-29h, clarity on whether submissions still pending at the Dec 2 deadline will be scored would help everyone plan their final draws. No rush, thanks!</p>

## Comment 3558208

- Author: Neural Ninja 11
- Posted: 2026-11-22T16:38:54.457Z
- Votes: 0

<p>Hi <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a>, thank you very much for this update and for all the work on the queue. I'd be grateful if you could take a quick look at our submission when you have a moment: ref 58663730, submitted on Nov 21 at 11:14 UTC. It has been pending for about 29 hours, a little beyond the 20–24 hour range mentioned above, so I just wanted to check whether it is still queued normally or might be stuck. No rush at all, and thanks again for your help!</p>

## Comment 3558220

- Author: Jason Krijgsman
- Posted: 2026-11-22T17:25:14.127Z
- Votes: 0
- Reply to: 3558208

<p>My submission took around 26 hours to complete, just past the deadline for a new submission. So it is not 24 hours at the moment</p>

## Comment 3558226

- Author: Neural Ninja 11
- Posted: 2026-11-22T18:01:05.343Z
- Votes: 0
- Reply to: 3558220

<p>Thanks for sharing, that's helpful! Good to know.</p>

## Comment 3558249

- Author: 
- Posted: 2026-11-22T19:04:38.433Z
- Votes: 1

[deleted or unavailable]

## Comment 3558408

- Author: Jason Krijgsman
- Posted: 2026-11-23T08:13:40.723Z
- Votes: 3
- Reply to: 3558249

<p>The queue is now more than 24 hours. My last submission ran from 01:15 to 03:55 the next. It's a shame really since it means we have about 5 submission attempts left, not 10, since every other day a slot must be wasted.</p>

## Comment 3558903

- Author: 
- Posted: 2026-11-24T10:41:17.640Z
- Votes: 0
- Reply to: 3558408

[deleted or unavailable]

## Comment 3557887

- Author: 
- Posted: 2026-11-21T17:15:13.073Z
- Votes: 0

[deleted or unavailable]

## Comment 3557886

- Author: 
- Posted: 2026-11-21T17:13:09.330Z
- Votes: 0

[deleted or unavailable]

