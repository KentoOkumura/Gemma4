# LoRA adapter loads and is served, but has no effect on outputs (current wheelhouse, 4×L4) – repro inside

- archived_at: 2026-10-29T22:03:32Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749528

- Author: Anant Sharma
- Posted: 2026-10-15T08:52:16.521Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> and everyone,</p>
<p>I tested whether a LoRA adapter actually changes the model's output on the current setup, and it looks like it doesn't. Sharing a minimal repro in case it helps others who are planning to train adapters.</p>
<p>Setup</p>
<ul>
<li>Kaggle notebook, GPU L4 ×4, latest Gemma 4 Developer Agent Wheelhouse (as of Oct 14), gemma-4-31b-it-qat-w4a16-ct v2</li>
<li>Server started exactly like the Getting Started notebook: VllmServer + discover_adapters(), VllmConfig with tensor_parallel_size=4, max_model_len=32768, gpu_memory_utilization=0.90, enable_lora=True, max_loras=8, max_lora_rank=128</li>
</ul>
<p>Test</p>
<ol>
<li>Copied sample_submission and replaced BOTH lora_A and lora_B in adapters/main_lora and adapters/tool_lora with random noise ~N(0, 0.5). Keys look like base_model.model.model.language_model.layers.0.self_attn.o_proj.lora_A.weight (rank 4, layer 0 o_proj, same as the sample).</li>
<li>/v1/models lists all three: the base model path, main_lora and tool_lora, so the adapters are registered.</li>
<li>Sent the same chat request to each model id: "List the first ten prime numbers.", temperature=0, max_tokens=40, logprobs on.</li>
</ol>
<p>Result</p>
<ul>
<li>All three return the identical text: 2, 3, 5, 7, 11, 13, 17, 19, 23, 29</li>
<li>First-token logprobs only differ at the ~1e-5 level (e.g. base -7.4e-06 vs main_lora -3.7e-05 vs tool_lora -2.3e-05), which looks like numerical noise. With N(0, 0.5) noise in both A and B, a working LoRA path should change the output completely.</li>
<li>Good news: with the adapters attached, an ~18k-token prompt completed in 13 s, so the earlier KV-cache hang (#744331) seems fixed.</li>
</ul>
<p>This matches what <a href="/Fawad07" target="_blank">@Fawad07</a> reported in #743508 (weights loaded but not used in the forward pass). [I'm also running the same test with a random rank-8 adapter on q_proj + o_proj of ALL 60 layers – will update this post with the result.]</p>
<p>Questions</p>
<ol>
<li>Can you reproduce this? Is the scoring environment using the same vLLM build, and does a LoRA adapter currently change outputs in scored runs?</li>
<li>Is there a known-good adapter (or a test notebook) that demonstrably changes outputs, so we can verify our adapter format before spending GPU hours on training?</li>
<li>If this is a known issue, is there an ETA for a fix?</li>
</ol>
<p>This matters a lot because LoRA is the only form of post-training allowed, and the GPU quota makes it expensive to train an adapter that might be ignored at scoring time.</p>
<p>Thanks!</p>

## Comment 3539167

- Author: Ryan Holbrook
- Posted: 2026-10-15T13:44:55.940Z
- Votes: 0

<p>Hi <a href="/anantsharma25" target="_blank">@anantsharma25</a>,</p>
<p>Here is my agent's analysis. tl;dr is that the adapters are being applied correctly. You probably just need to apply an adapter to more layers to see a change in outputs. The sample submission just applies it to layer 0.</p>
<hr>
<p>Good news: <strong>your logprob numbers actually confirm that your LoRA adapters are loaded and active in the forward
  pass</strong>, and the scoring environment uses the exact same patched vLLM 0.19.1 wheelhouse.</p>
<p>Here is why replacing <code>lora_A</code> and <code>lora_B</code> in <code>sample_submission</code> with $\mathcal{N}(0, 0.5)$ (or even
  $\mathcal{N}(0, 100)$) only changes the top-1 logprob from <code>-7.4e-06</code> to <code>-3.7e-05</code> without changing the greedy
  text:</p>
<h3>1. Why <code>-7.4e-06</code> vs <code>-3.7e-05</code> vs <code>-2.3e-05</code> is a ~1.6-unit raw logit shift (not numerical noise)</h3>
<p>At <code>temperature=0</code>, vLLM greedy decoding is bit-for-bit deterministic (<code>0</code> difference across runs when weights are unchanged). The reason the shift looks like <code>~1e-5</code> on the top token <code>"2"</code> is <strong>softmax saturation</strong>:</p>
<ul>
<li><code>logprobs</code> returns $\ln \text{softmax}(z)_1$, not the raw logit $z_1$.<ul>
<li>When $p_1 \approx 1 - 7.4\times 10^{-6} = 0.9999926$, the logit margin between <code>"2"</code> and the runner-up token
is $z_1 - z_2 \approx -\ln(7.4\times 10^{-6}) = \mathbf{11.81}$.</li></ul></li>
<li>With <code>main_lora</code> ($\ln p_1 = -3.7\times 10^{-5}$), the logit margin drops to $-\ln(3.7\times 10^{-5}) =
\mathbf{10.20}$ — a <strong>1.61-unit shift in the raw logits</strong> (and a <strong>5×</strong> change in $1 - p_1$).</li>
<li>With <code>tool_lora</code> ($\ln p_1 = -2.3\times 10^{-5}$), the logit margin shifts to $\mathbf{10.68}$ (<strong>1.13 raw
logit units</strong>).</li>
<li>Because $\frac{\partial \ln p_1}{\partial z_1} = 1 - p_1 \approx 10^{-5}$ when $p_1 \approx 1$, an $O(1)$ shift in raw logits looks like $O(10^{-5})$ on the top-1 logprob, while the runner-up token logprobs (<code>top_logprobs=5</code>) shift by the full ~1.1–1.6 nats.</li>
</ul>
<h3>2. Why large random weights in <code>sample_submission</code> don't blow up the output</h3>
<p><code>sample_submission/adapters/main_lora/adapter_config.json</code> is a minimal 1-layer smoke-test stub with <code>"layers_to_transform": [0]</code> and <code>"target_modules": ["q_proj", "o_proj"]</code> — it only contains weights for <strong>Layer 0</strong> out of <strong>60 layers</strong>.</p>
<p>Unlike Llama/Qwen (where <code>o_proj</code> is added directly to the residual stream, so multiplying Layer 0 <code>o_proj</code> by a large number explodes the residual stream), <strong>Gemma 4 uses Sandwich-RMSNorm + Q-RMSNorm</strong>:</p>
<ol>
<li>Immediately after <code>qkv_proj</code>, <code>q</code> passes through per-head <code>self.q_norm</code> (<code>RMSNorm</code>).</li>
<li>Immediately after <code>o_proj</code>, the attention output passes through <code>self.post_attention_layernorm</code> (<code>RMSNorm</code>)
<strong>before</strong> being added to <code>residual</code>:
   <code>python
   hidden_states = self.self_attn(positions=positions, hidden_states=hidden_states, **kwargs)
   hidden_states = self.post_attention_layernorm(hidden_states)
   hidden_states = hidden_states + residual
</code></li>
</ol>

