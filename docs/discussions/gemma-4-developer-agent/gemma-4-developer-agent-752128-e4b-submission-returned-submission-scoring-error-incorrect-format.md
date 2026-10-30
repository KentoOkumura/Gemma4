#  E4B submission returned "Submission Scoring Error: incorrect format"

- archived_at: 2026-10-26T10:37:12Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752128

- Author: htn
- Posted: 2026-10-23T18:46:50.812Z
- Votes: 0

<p>My E4B submission from 2026-10-23 06:42 UTC (ref 57552206) came back with "Submission Scoring Error: Your notebook generated a submission file with incorrect format".</p>
<ul>
<li>The zip has only four files: agent.yaml, eval_config.yaml, configs/sampling.yaml and prompts/system.md. There's no .pyc, <code>__pycache__</code> or anything else extra.</li>
<li>The only difference from a package that has scored several times with the 31B is the model line: <code>model: gemma-4-e4b-it-qat-w4a16-ct</code>.</li>
<li>It passes the validator from the current wheelhouse.</li>
<li>It runs end to end in my local replica of the harness, serving the E4B QAT checkpoint.</li>
</ul>
<p>My two submissions from 10-21 and 10-22 (57476860 and 57526293) failed with "Notebook Threw Exception", which you mentioned you'd rerun. This one has a different error message, so I'm not sure it's the same issue.</p>
<p>Could you check whether it's part of the same incident as <a href="url" target="_blank">https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751339</a> , or whether something about the E4B path makes the scorer produce a malformed output? If it's on my end, any hint about what to look for would really help. I'd like to enter the small-model track and don't want to burn more slots guessing.</p>

## Comment 3544487

- Author: Smart Manoj
- Posted: 2026-10-25T16:03:24.267Z
- Votes: 0

<p>Same here: E4B submission 57610130 got "incorrect format", while the same bundle, unchanged, scored fine the previous day. <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, would you check it?</p>

## Comment 3544062

- Author: Sukhendu Sain
- Posted: 2026-10-24T17:12:56.237Z
- Votes: 0

<p>According to <a href="https://www.kaggle.com/code/ryanholbrook/gemma-4-developer-agent-small-model-leaderboard" target="_blank">https://www.kaggle.com/code/ryanholbrook/gemma-4-developer-agent-small-model-leaderboard</a>
The Small Model Submissions work</p>

## Comment 3544080

- Author: htn
- Posted: 2026-10-24T18:03:51.383Z
- Votes: 0
- Reply to: 3544062

<p>Yes, I know they are generally working for the public. I would like to know what went wrong in my submission since except for the model itself the submission package is the same as my 31B submissions - which have scored in the past.</p>

## Comment 3543971

- Author: roll0ver
- Posted: 2026-10-24T13:28:32.467Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Following up on this report: has any E4B submission scored end to end on the current scorer yet? And is ref 57552206 (“incorrect format” with a prompt/config-only bundle whose only change is model: gemma-4-e4b-it-qat-w4a16-ct) a problem with the E4B serving path, or part of the same scorer-side incident as "#751339?" We are holding a similar alias-only E4B bundle for the Small Model track and don’t want to spend a slot on something the scorer can’t serve. Knowing the served model name, chat template and tool-call parser used for E4B would also help.</p>

