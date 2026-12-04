# How are you generating high-quality training data

- archived_at: 2026-10-17T09:07:48Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748756

- Author: Shoto
- Posted: 2026-10-13T01:22:53.425Z
- Votes: 4

<p>Hi everyone!</p>
<p>I’m currently exploring how to generate high-quality training data. One challenge I’ve been thinking about is that having a correct patch doesn’t necessarily tell us how an agent should navigate the repository, select tools, or decide what to do next. I’m considering several approaches:</p>
<ul>
<li>LLM-generated trajectories: Using stronger models as teachers.</li>
<li>Programmatic supervision: Deriving training signals from reference patches, repository graphs, and tests.</li>
<li>Graph RL: Learning navigation policies through exploration, rewards, or expert feedback.</li>
</ul>
<p>I’d really appreciate any insights.</p>
<p>Thanks!</p>

## Comment 3538342

- Author: hsiaosuan
- Posted: 2026-10-14T02:13:42.907Z
- Votes: 2

<p>I think both rejection-sampled traces from the Gemma model + a few stronger teacher distills can make the model less verbose and self-doubting. Then we do RL on the SFT checkpoint to improve solving accuracy that's our team's plan. </p>

## Comment 3539174

- Author: Shoto
- Posted: 2026-10-15T14:08:53.360Z
- Votes: 0
- Reply to: 3538342

<p>Rejection-sampled Gemma trajectories combined with stronger teacher distillation is a solid approach. I'm curious about is trajectory quality. A successful patch doesn't necessarily mean the agent took an efficient path through the repository. Are you planning to use primarily outcome-based rewards (e.g., tests passing), or also process-level rewards for intermediate decisions like file selection and tool usage?</p>

## Comment 3538190

- Author: Aneesh Lade
- Posted: 2026-10-13T20:10:51.693Z
- Votes: 0

<p>I am also trying to understand this. One thing i thought about is using gemma 31 B  model in the harness and generate the data and obvio for fine tuning i am planing to do all my initial exp on smaller model  but the issue over here is i am unable to get what to do if 31B model doesn't solve a lot of task which is actually possible, also online rl in the provided env is i dont think so possible so afaik there is only one way that is generate trajectories, the rejection and then fine tuning. PLZ enlighten me if I am wrong. </p>

## Comment 3539177

- Author: Shoto
- Posted: 2026-10-15T14:13:02.237Z
- Votes: 0
- Reply to: 3538190

<p>I agree that generating trajectories, filtering successful ones, and then doing SFT is a strong baseline. My concern is that this creates a bottleneck, which if the 31B teacher can't solve a task, we may end up wasting training signals. I also think that full online RL inside the competition harness seems difficult, but I think we can optimize a navigation policy offline using graph-based rewards without requiring the 31B model to solve every task first.</p>

## Comment 3539206

- Author: Aneesh Lade
- Posted: 2026-10-15T15:15:58.637Z
- Votes: 0
- Reply to: 3539177

<p>i don't think we would be able to use graph based tools to a large extent. In another discussion i read that a lot of graph tools are not that great, i am also planning to do some experiments to check if graph based tools are good or not. 
take a look at this discussion <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/742911" target="_blank">https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/742911</a> 
Also could you plz explain me how can we optimize graph based trajectories?</p>

## Comment 3539823

- Author: 
- Posted: 2026-10-16T15:27:47.833Z
- Votes: 0
- Reply to: 3539177

[deleted or unavailable]

## Comment 3539824

- Author: Shoto
- Posted: 2026-10-16T15:28:33.007Z
- Votes: 0
- Reply to: 3539177

<p>this is a huge take away, worth creating this discussion post, thank you. the optimization i was talking about is to use reference patches as supervision. we can identify the relevant files/functions, generate candidate navigation paths through the repository graph, and reward trajectories that reach those targets with fewer tool calls.</p>

