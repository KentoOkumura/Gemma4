# 60 tasks or 120 tasks

- archived_at: 2026-10-09T11:32:02Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746008

- Author: Ayush Thakur
- Posted: 2026-10-05T18:05:58.273Z
- Votes: 2

<p>The data page says this:</p>
<blockquote>
  <p>There are about 120 tasks in the test set, evenly divided between the public and private splits. The test set was curated from a set of private repositories.</p>
</blockquote>
<p>Which I am reading as 60 in the public LB and 60 in the private LB. So do we design the sampling config and importantly the evaluation config such that the 12 hour deadline is to solve 60 private tasks?</p>
<p>Also this is a bit frustrating to make a submission and see it error out without any info other than the fact that the notebook timed out. I think most of us are flying blind here.</p>
<p>Yes we can always make a submission by going defensive but at least a base/default configuration to start off of or some verbose stdout from the submission will go a very long way in ensuring healthy participation. :)</p>

## Comment 3533260

- Author: Oleksii Zhukov
- Posted: 2026-10-05T19:32:59.530Z
- Votes: 0

<p>The 12 hours cover all ~120 tasks, public and private together.</p>

## Comment 3533264

- Author: Ayush Thakur
- Posted: 2026-10-05T19:36:47.787Z
- Votes: 0
- Reply to: 3533260

<p>but the shown score on LB is just public, right? so if the agent say resolves 10/60 tasks in public set and say 20/60 in private, we will get a score of 1/6 i.e, 0.16. </p>
<p>Why then waste compute on the private set?</p>
<p>assuming I am understanding it right. :)</p>

## Comment 3533270

- Author: Yurnero
- Posted: 2026-10-05T19:47:35.533Z
- Votes: 0
- Reply to: 3533264

<blockquote>
  <p>Why then waste compute on the private set?</p>
</blockquote>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F13977249%2Fc1a269383fd41393174d9c7174dff6b2%2F1111.jpg?generation=1791229651384368&amp;alt=media" alt=""></p>

## Comment 3533279

- Author: Ayush Thakur
- Posted: 2026-10-05T20:13:34.533Z
- Votes: 0
- Reply to: 3533264

<p>Yes I know but why run the 50% for every submission when the compute is limited. </p>
<p>Won’t it be better if the 50% is evaluated at the end with the best submitted agents? Maybe do an average of 3 to factor in the deterministic behaviour of the systems.</p>

## Comment 3533297

- Author: Yurnero
- Posted: 2026-10-05T20:34:05.513Z
- Votes: 1
- Reply to: 3533264

<p>Oh yea it’s a good question. </p>
<p>Simple answer: thats just how Kaggle competitions with fixed data are being hosted.</p>
<p>You cant guarantee that your selected submission wont time out / errored out on a new data. Also when you run it both on a private/public data, then the results can be revealed instantly. Try to come up with more reasons on why this design could be a good option</p>

## Comment 3533300

- Author: Oleksii Zhukov
- Posted: 2026-10-05T20:38:34.747Z
- Votes: 0
- Reply to: 3533264

<p>That is the standard Kaggle setup for hidden test sets. Each submission is scored once on the whole set in one environment, the private half's score stays hidden until the deadline, and the final ranking uses the private scores of the submissions you select. </p>
<p>Scoring both halves at submission time means the result is exactly what your agent did then, with no rerun in a changed environment, and the hosts don't have to rerun every team's agent at the end of competition because everything has been run already</p>

## Comment 3533444

- Author: Ayush Thakur
- Posted: 2026-10-06T04:58:54.810Z
- Votes: 1
- Reply to: 3533264

<p>I agree to all the points above -- I think my argument is more of a feature request. Kaggle has been running eval on the entirety of the split since forever but back in the day it was just quicker and less compute dependent. They should consider optionality/control over how to run evals today. </p>
<p>Maybe run only public LB's eval in the first half of the competition and then run on the entirety as and when they have more compute to throw at it. I remember when orbit wars was running, PTCG was facing issue running the LB but once orbit wars was done, the compute to diverted to PTCG and all was good.</p>
<p>Wishful thinking I guess.</p>

## Comment 3534190

- Author: Ryan Holbrook
- Posted: 2026-10-07T14:45:03.133Z
- Votes: 3
- Reply to: 3533264

<p>We considered this here and have done so in the past (e.g., AIMO 3). We opted for the full evaluation during submission time here because of the complexity of the tasks and the increased risk of submission errors. What we don't want to happen is a lot of submissions that succeed on the public split, but error on the private split. Running  submissions on all of the tasks each time means that if your submission succeeds at all (you get a public LB score), you know that it succeeded on the private split too.</p>

## Comment 3533242

- Author: Hassan Abedi
- Posted: 2026-10-05T19:06:48.140Z
- Votes: 0

<p>There are 129 tasks in the snapshots directory.</p>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F217864%2F69ef358bd6969a33e2fbd4b72b90dd84%2FSkjermbilde%20fra%202026-10-05%2021-04-32.png?generation=1791227136159893&amp;alt=media" alt=""></p>

## Comment 3533246

- Author: Ayush Thakur
- Posted: 2026-10-05T19:09:41.750Z
- Votes: 1
- Reply to: 3533242

<p>I was talking about the test set and not the training set. :) </p>

## Comment 3533273

- Author: Hassan Abedi
- Posted: 2026-10-05T19:56:31.723Z
- Votes: 0
- Reply to: 3533246

<p>Your right. Sorry, I misunderstood.</p>

