# Notebook threw Exception with 12B model varient?

- archived_at: 2026-10-17T09:07:32Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749259

- Author: Kaushik1216
- Posted: 2026-10-14T14:34:08.359Z
- Votes: 2

<p>I am facing notebook exception when submit same submission (31B Gemma model)  with 12B Gemma model</p>

## Comment 3538968

- Author: Veronika Yaitskikh
- Posted: 2026-10-15T04:30:39.967Z
- Votes: 0

<p>Same here: 12B fails, while the identical 31B bundle scores.</p>
<p>Submission 57188236 (2026-10-14 16:06 UTC): status complete, no score, error "Your notebook hit an unhandled error while rerunning your code."
The bundle is our 31B baseline with one change: model set to gemma-4-12b-it-qat-w4a16-ct in the root agent and the single sub-agent. No LoRA, no other config changes.
The same bundle on gemma-4-31b-it-qat-w4a16-ct scored 0.12 (submission 57152300, 2026-10-13), after the wheelhouse update of 2026-10-12 19:51 UTC (dataset version 31).</p>
<p>What we checked offline with the wheels of dataset version 31 (CPU only, no 12B inference):</p>
<ul>
<li>the agent request sent through compile_submission + ADK + LiteLLM is identical for the 31B and 12B bundles (the model choice only changes the server side);</li>
<li>tokenizer.json of gemma-4-12b-it-qat-w4a16-ct/2 is byte-identical to the 31B one;</li>
<li>its chat_template.jinja only adds image/audio/video branches for tool responses; for our text-only requests both templates render byte-identical prompts;</li>
<li>the vLLM wheel in version 31 differs from the previous one only by skipping vision_embedder. weights in gemma4.py (the fix mentioned in the 12B announcement thread).</li>
</ul>
<p>So from our side this looks like the scorer failing to serve 12B rather than a bundle problem, consistent with the reports above.</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> could you check whether the scorer applies the 12B --hf-overrides and runs the version-31 wheelhouse? Any hint from the scorer log (server startup vs. a later stage) would help. Thanks!</p>

## Comment 3538935

- Author: dddmd
- Posted: 2026-10-15T02:18:50.753Z
- Votes: 0

<p>Same here. Our 31B bundle scored, but switching it to 12B fails with "Notebook Threw Exception", with or without a LoRA:</p>
<ul>
<li>57049421: 31B, no LoRA → scored (0.18)</li>
<li>57106464: same bundle, 12B, no LoRA → Notebook Threw Exception</li>
<li>57180129: same bundle, 12B + LoRA (r=16) → Notebook Threw Exception</li>
</ul>
<p>The 12B runs fine locally with the current wheelhouse.</p>

