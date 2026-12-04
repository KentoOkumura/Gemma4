# Why does nobody have a score of over 0.24?

- archived_at: 2026-10-29T22:02:02Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752848

- Author: Sahil Das
- Posted: 2026-10-26T15:09:24.994Z
- Votes: 8

<p>A score of 0.24 would be like 2 patches passing every 10. That just seems like terrible agentic performance. I think its the model we have to use being weak, because how can everything everyone tries just plateau to an objectively bad performance at the repo level tasks this model is supposed to work on?</p>

## Comment 3545049

- Author: Yurnero
- Posted: 2026-10-26T17:51:48.083Z
- Votes: 6

<p>It's a hard task. Look at the previous <a href="https://www.kaggle.com/c/konwinski-prize" target="_blank">Konwinski Prize competition
</a>. The winner solved 9 out of 120 problems. Now we have 14 out of 58 and we are not even near the end.</p>
<p>I think 0.31 is pretty reachable</p>

## Comment 3545473

- Author: MrMadsheep
- Posted: 2026-10-27T10:35:54.950Z
- Votes: 6
- Reply to: 3545049

<p>It feels like part of it being hard is the weird configuration they force upon us. Not being able to configure compaction prompt  and/or compaction settings, the bugs that were initially in the harness etc. Lot's of hours lost on dancing around the setup, instead of squezing last bit of performance from the model. </p>

## Comment 3545716

- Author: Tuấn Nguyễn
- Posted: 2026-10-27T18:21:48.117Z
- Votes: 0

<p>Do you think the problem is that the model itself is too weak? I've tried building more complex agent architectures by incorporating research from the Software Engineering (SWE) field, but the scores still haven't improved much. Do you think I should focus on architectural design or LoRA fine-tuning?</p>

## Comment 3546609

- Author: Sahil Das
- Posted: 2026-10-29T12:02:55.460Z
- Votes: 0
- Reply to: 3545716

<p>Yes. i also tried doing this. I tried to use the framework from the mini-swe agent to improve my score. But the problem I found was that the Gemma 4 model behaves similarly no matter what the system prompt is and repeats the same errors over and over again even though it seems to realize it is making mistakes (especially with writes). 
I do think this model is very weak. But that's probably part of the challenge…</p>

## Comment 3545076

- Author: Sukhendu Sain
- Posted: 2026-10-26T18:35:03.287Z
- Votes: 0

<p>True… had the same question, why no one can break 0.24 score for so long</p>

## Comment 3545023

- Author: Adam Johnson
- Posted: 2026-10-26T17:04:12.660Z
- Votes: 0

<p>Did you debug the harness, I think there are a lot of issues with the Harness I believe someone found some pretty significant bugs down below. I ran all 129 tasks this weekend on the Kaggle side and I was doing much better on the 129 than I thought because I assumed I was only landing Rich tasks. But landing about 30%ish across the whole board. I was building to validate in Colab but Blew my budget in like 15 minutes. So that was worthless. </p>

## Comment 3545031

- Author: nusrati
- Posted: 2026-10-26T17:13:51.470Z
- Votes: 0
- Reply to: 3545023

<p>can you tag the discussion you speaking of?</p>

## Comment 3545053

- Author: Yurnero
- Posted: 2026-10-26T17:55:15.040Z
- Votes: 0
- Reply to: 3545031

<p>He talks about some wheel issues for public tasks. Gold patches are not working for all public tasks, but all private gold patches are correct, since hosts have properly verified them. </p>
<p>You can find some EDA <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751487" target="_blank">here</a> </p>

