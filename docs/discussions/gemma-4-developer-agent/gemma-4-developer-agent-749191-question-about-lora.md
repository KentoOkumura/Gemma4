# Question about LoRA

- archived_at: 2026-10-17T09:06:41Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749191

- Author: Nir Aberman
- Posted: 2026-10-14T08:12:06.062Z
- Votes: 0

<p><a href="/Ryan" target="_blank">@Ryan</a> Holbrook - LoRA bundles fail to start on 4xL4 under the official VllmServer path</p>
<p>Setup: adk_submission VllmServer (unmodified build_cmd), gemma-4-31b-it-qat-w4a16-ct/2, ONE adapter, rank 16,
TP=4, max-model-len 32768, gpu-memory-utilization 0.8. Command built by VllmServer:
  … --enable-lora --max-loras 1 --max-lora-rank 16 --lora-modules main_lora=…/adapters/main_lora
Weights and KV cache load fine (~25 min), then every attempt fails with:
  RuntimeError: CUDA out of memory occurred when warming up sampler with 256 dummy requests.
  Please try lowering <code>max_num_seqs</code> or <code>gpu_memory_utilization</code>.
Reproduced 3 times (8 adapters x r128, 2 x r16, 1 x r16). The same base bundle without LoRA starts and scores normally.</p>
<p>Questions:</p>
<ol>
<li>What GPU and gpu_memory_utilization does the scoring server use? Is it the same VllmServer.build_cmd?</li>
<li>Has any LoRA submission actually started and scored on the current scorer?</li>
<li>build_cmd does not pass --max-num-seqs; could it be exposed (or lowered when --enable-lora is set)?
Thanks!</li>
</ol>

## Comment 3538452

- Author: DECEM
- Posted: 2026-10-14T08:21:40.600Z
- Votes: 1

<p>In my experiment, adding lora resulted in 11% slower decoding</p>

## Comment 3539319

- Author: Michi Yamamoto
- Posted: 2026-10-15T18:56:22.090Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> a scorer-side data point, and a concrete fix request.</p>
<p>Submission 57197626 (2026-10-14 23:21 UTC): one rank-16 adapter (q_proj/o_proj, all 60 layers, 57 MB), so build_cmd emits --enable-lora --max-loras 1 --max-lora-rank 16. The scoring run stayed pending for over 12 hours, then ended with "exceeded the allowed runtime", no score.</p>
<p>Submission 57088086 (2026-10-11): the identical bundle without the adapter (same prompt, tools, sampling, eval_config: 28 tool calls / 8 min per task). Scored 0.15.</p>
<p>So this bundle only starts failing when the adapter is present, and it fails by running out the 12 h wall rather than at startup. That matches what Nir and Pierre measured in this thread and in 744331: with --enable-lora the graphs are captured twice and the KV cache drops to ~27.7k tokens at util 0.80, and in 744331 requests that did not fit sat in the waiting queue until max_time_minutes expired. A submission cannot change these flags.</p>
<p>Two things that would unblock LoRA submissions:</p>
<ol>
<li>When --enable-lora is set, pass --compilation-config '{"cudagraph_specialize_lora": false}' (Nir's fix B). Pierre measured it keeps 94% of the base KV cache on 4xL4; Nir measured 45,440 tokens vs 27,712.</li>
<li>Could you check the log of 57197626 for the "GPU KV cache size" line and per-task durations, to confirm this is the mechanism?</li>
</ol>
<p>Happy to share the bundle or rerun anything that helps.</p>

## Comment 3539170

- Author: Ryan Holbrook
- Posted: 2026-10-15T14:05:33.113Z
- Votes: 0

<p>Hi <a href="/niraberman" target="_blank">@niraberman</a>,</p>
<p>You might check the Getting Started notebook. It uses the same configuration as the scorer. The key setting for you I think is <code>os.environ['VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS'] = '1'</code>. We have seen successful submissions with LoRA adapters up to rank 64.</p>

## Comment 3538858

- Author: Cam-Mark
- Posted: 2026-10-14T21:47:20.943Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, an independent reproduction of Nir's report, in case it helps.</p>
<p>Setup: our own notebook on Kaggle 4× L4, wheelhouse of 2026-10-12 (swegemma 0.2.11, vLLM 0.19.1), the unmodified VllmServer path at gpu_memory_utilization 0.80, TP 4, max_model_len 32768, gemma-4-31b-it-qat-w4a16-ct/2. One adapter, rank 16, LoRA on q/k/v/o/gate/up/down of all 60 text layers (820 tensors, 245 MB). VllmServer builds --enable-lora --max-loras 1 --max-lora-rank 16 from it. We left VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS unset (the Getting Started notebook sets it to 1).</p>
<p>Result: same failure. Weights and KV cache load (45,488 tokens), CUDA graph capture finishes ("took 4.49 GiB"), then:</p>
<p>RuntimeError: Worker failed with error 'CUDA out of memory occurred when warming up sampler with 256 dummy requests. Please try lowering <code>max_num_seqs</code> or <code>gpu_memory_utilization</code> …'
ServerStartupError: Inference server did not become healthy within 1200s.</p>
<p>One data point the other way: a submission of ours with a tiny adapter (rank 4, a single layer, lora_B = 0, like the sample submission) was scored normally on 10-12. So small adapters seem to start, and full-size ones don't.</p>
<p>Questions:</p>
<ol>
<li>Does the scorer set VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=1, as the Getting Started notebook does? If yes, rank-16 adapters should start (at the cost of KV cache: Nir measured 27,712 tokens).</li>
<li>If not, is a fix for build_cmd planned (e.g. Nir's cudagraph_specialize_lora: false or a lower --max-num-seqs when --enable-lora is set)?</li>
<li>Until then, is there a size limit we should stay under for an adapter to be safe?</li>
</ol>
<p>Thanks!</p>

## Comment 3539056

- Author: Nir Aberman
- Posted: 2026-10-15T08:47:46.870Z
- Votes: 0
- Reply to: 3538858

<p>Follow-up with a rank sweep on the current wheelhouse (v31: swegemma 0.2.11, vLLM 0.19.1), official VllmServer path,
4x L4, TP 4, gpu_memory_utilization 0.80, VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS unset, zero adapters:</p>
<ul>
<li>r4, all 60 layers (820 tensors, 58 MiB): CUDA OOM while warming up the sampler with 256 dummy requests.</li>
<li>r4, ONE layer (14 tensors, 1 MiB): same OOM.
build_cmd passes --max-loras 1 --max-lora-rank 8 for both (rank is floored to 8), so adapter size is not the lever.
<a href="/ryanholbrook" target="_blank">@ryanholbrook</a> does the scorer set VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=1 (or --max-num-seqs / cudagraph_specialize_lora=false)?
Without one of these, any LoRA bundle seems to fail at startup on the current wheel. Thanks!</li>
</ul>

## Comment 3538457

- Author: Nir Aberman
- Posted: 2026-10-14T08:54:54.107Z
- Votes: 0

<p>Follow-up: root cause found and three one-line fixes verified.</p>
<p>Root cause (vllm 0.19.1 source, gpu_worker.py / cudagraph_dispatcher.py): with --enable-lora,
cudagraph_specialize_lora=True captures CUDA graphs twice (no-lora + lora), and graph memory is NOT counted in the
KV budget unless VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=1. The extra ~4.5 GiB/GPU eats the 20% headroom, so the
sampler warmup (which runs after graph capture) OOMs. The base model has one graph set and fits.</p>
<p>Same build_cmd, same single r16 adapter, each config in an isolated process group with GPUs verified free first.
All three start cleanly and serve the adapter:
  A) env VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=1              -&gt; graphs 4.49 GiB (now budgeted), KV 27,712 tokens
  B) --compilation-config '{"cudagraph_specialize_lora": false}' -&gt; graphs 2.41 GiB, KV 45,440 tokens
  C) --max-num-seqs 64                                           -&gt; graphs 1.50 GiB, KV 48,384 tokens</p>
<p>Questions:</p>
<ol>
<li>Does the scorer run this same build_cmd with gpu 0.80 on 4xL4? If yes, LoRA submissions currently fail at startup.</li>
<li>Could B (smallest change) be added to build_cmd when --enable-lora is set?
Full logs available on request.</li>
</ol>

