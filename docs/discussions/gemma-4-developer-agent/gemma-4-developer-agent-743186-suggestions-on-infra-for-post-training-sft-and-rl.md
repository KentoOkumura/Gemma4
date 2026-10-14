# Suggestions on infra for post training, SFT, and RL?

- archived_at: 2026-10-14T03:07:07Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743186

- Author: TheFusionCube
- Posted: 2026-09-25T06:08:35.794Z
- Votes: 4

<p>How exactly are we supposed to post train? Do we have to do it on our own GPUs (of which I have 64 gb of VRAM, which can't load the full gemma-4-31B-it-qat-q4_0-unquantized model for post-training, which is ~63 gigs of VRAM just to sit on disk), or can we use Kaggle notebooks for it. Furthermore, if we aren't supposed to use Kaggle notebooks for training, can we use QLoRA feasibly without severe degradation, and if we are, are 4x L4's considered sufficient for post training purposes or could more/higher quality compute be provided later on? </p>

## Comment 3530722

- Author: Amanie El-Hajj
- Posted: 2026-09-30T19:03:22.687Z
- Votes: 0

<p>Usually I would say Google Colab, and Kaggle. </p>
<p>Guide from unsloth : <a href="https://unsloth.ai/docs/models/gemma-4/qat" target="_blank">https://unsloth.ai/docs/models/gemma-4/qat</a> </p>
<p>You can also test it out without training, helping you optimize quite a bit, on HuggingFace inference endpoints, there's several hosts for this model.</p>

## Comment 3528160

- Author: 
- Posted: 2026-09-25T14:27:53.970Z
- Votes: 0

[deleted or unavailable]

