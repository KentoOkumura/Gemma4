# Clarification on Using Claude/GPT-Generated Trajectories for Training

- archived_at: 2026-10-17T09:06:50Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749585

- Author: k_tomo
- Posted: 2026-10-15T14:05:50.858Z
- Votes: 0

<p>Hi organizers,</p>
<p>I'd like to clarify whether using outputs from models such as Claude or GPT to train Gemma 4 is considered acceptable in this competition.</p>
<p>Specifically, I'm considering generating code-fixing trajectories (e.g., tool calls, reasoning steps, code edits, and patches) using Claude or GPT, and then using them to fine-tune Gemma 4.</p>
<p>I'm aware of the following restrictions and exceptions:</p>
<ul>
<li><a href="https://www.anthropic.com/legal/commercial-terms" target="_blank">Anthropic's Commercial Terms (Section D.4)</a> prohibit using their services to develop competing products or AI models.</li>
<li><a href="https://support.claude.com/en/articles/12326764-can-i-use-my-outputs-to-train-an-ai-model" target="_blank">Anthropic's official FAQ on training AI models</a> explicitly allows training non-competing specialized models, although it also lists certain uses of outputs as training targets among prohibited activities.</li>
<li><a href="https://openai.com/policies/services-agreement/" target="_blank">OpenAI's Services Agreement (Section 3.3(e))</a> similarly restricts the development of competing AI models, with certain permitted exceptions.</li>
</ul>
<p>Since this competition focuses on developing a task-specific coding agent rather than a general-purpose LLM, <strong>I'm inclined to think this approach could be permissible</strong>, although I understand that coding agents may overlap with the providers' own products.</p>
<p>Was this type of training approach anticipated by the organizers when designing the competition?</p>
<p>And would using Claude/GPT-generated trajectories for fine-tuning be acceptable under the competition rules, assuming compliance with the respective model providers' terms?</p>
<p>I'd appreciate any official guidance or clarification on this.</p>
<p>Thanks!</p>

## Comment 3539199

- Author: chaoscpp
- Posted: 2026-10-15T15:05:15.147Z
- Votes: 3

<p>Even though you are not building a competing model, you would be generating outputs for the purpose of training, which is basically distillation and its against their TOS.</p>

