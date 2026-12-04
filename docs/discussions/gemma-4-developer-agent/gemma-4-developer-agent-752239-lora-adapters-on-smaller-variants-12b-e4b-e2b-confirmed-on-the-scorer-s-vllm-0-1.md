# LoRA adapters on smaller variants (12B / E4B / E2B): confirmed on the scorer’s vLLM 0.19.1?

- archived_at: 2026-10-26T10:24:57Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752239

- Author: Dinesh kumar Thiyagarajan
- Posted: 2026-10-24T03:12:20.575Z
- Votes: 0

<p>Has any submission with a LoRA adapter on a smaller variant (12B, E4B or E2B, -it-qat-w4a16-ct) been scored end to end on the scorer’s vLLM 0.19.1? vLLM issue #40693 reports Gemma 4 LoRA errors on 0.19.x, and I couldn’t tell whether the scorer’s build includes the fix (PR #39291). If adapters on smaller variants are supported, what are the limits (max rank, target modules)?</p>

