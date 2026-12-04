# New Gemma 4 Models Available: 12B, E4B, and E2B

- archived_at: 2026-10-29T22:03:20Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748287

- Author: Ryan Holbrook
- Posted: 2026-10-11T11:48:20.757Z
- Votes: 35

<p>Hi everyone,</p>
<p>We've added support for <a href="https://www.kaggle.com/models/google/gemma-4/other/" target="_blank">several smaller Gemma 4 variants</a>. You can now use any of the following models for your agents:</p>
<ul>
<li><code>gemma-4-31b-it-qat-w4a16-ct</code></li>
<li><code>gemma-4-12b-it-qat-w4a16-ct</code></li>
<li><code>gemma-4-e4b-it-qat-w4a16-ct</code></li>
<li><code>gemma-4-e2b-it-qat-w4a16-ct</code></li>
</ul>
<p>We don't support mixing variants within a submission, however. Every agent and subagent in your submission must use the same variant (though they can attach different LoRA adapters.)</p>
<p>These smaller models open up some new strategies:</p>
<ol>
<li><strong>More test time compute:</strong> Inference is faster and memory burden lower so you can execute more and longer reasoning turns and iteration cycles. You could also experiment with using <code>ParallelAgent</code> for concurrent LLM calls (though tool calls are still executed sequentially).</li>
<li><strong>Faster and more accessible LoRA finetuning:</strong> Experiment with different setups more quickly and on more accessible GPUs. We provide L4x4s for use in interactive notebooks, but adapters can now be finetuned on a wider variety of consumer hardware.</li>
<li><strong>More specialized agents:</strong> Smaller models use smaller LoRA adapters, so you can include more of them in your submission.</li>
</ol>
<p>We're excited to see what you build!</p>

## Comment 3540037

- Author: GOSS
- Posted: 2026-10-16T23:57:08.260Z
- Votes: 2

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>,</p>
<p>Thank you for adding the smaller Gemma 4 variants, clarifying the 12B <code>--hf-overrides</code>, and fixing the recent weight-loading issue.</p>
<p>We've successfully run <strong>Gemma 4 12B (Other / v2)</strong> using the <strong>unchanged official Wheelhouse V31</strong> on L4×4 with Python <strong>3.12.13</strong>. Offline installation, vLLM startup, one HTTP 200 completion, and cleanup all succeeded.</p>
<p>However, we observed a compatibility difference between Kaggle Notebook environments:</p>
<ul>
<li><strong>Python 3.13.15</strong>, environment pinned to 2026-10-03: nine wheels in official V31 were tagged <code>cp312-cp312</code> and incompatible. Our preflight stopped before installation.</li>
<li><strong>Python 3.12.13</strong>, environment pinned to 2026-07-01: the same official V31 wheels worked, and our 12B inference smoke passed.</li>
</ul>
<p>Could you clarify two points?</p>
<ol>
<li><strong>Which Kaggle Notebook Python/container environment is officially supported for Wheelhouse V31?</strong> Will the Getting Started documentation specify a compatible pinned environment, or is Python 3.13 compatibility planned?</li>
<li><strong>Is the production scorer's 12B model-serving environment aligned with the supported public setup</strong>, particularly the relevant wheelhouse fixes and vLLM dependencies, or does it use a separately managed runtime?</li>
</ol>
<p>We understand that the scorer already includes the 12B override and that the smaller variants use the same scoring conditions as 31B.</p>
<p>We have not yet run the official compiler or scorer for this candidate, so we're <strong>not claiming that private scoring is broken</strong>. Our concern is ensuring reproducible development and avoiding compatibility surprises at submission time.</p>
<p>Thanks for your guidance!</p>

## Comment 3536944

- Author: degen
- Posted: 2026-10-11T14:48:34.150Z
- Votes: 5

<p>Hi, here is a well-known issue, already fixed on v2.** upstream, but as we are using still v1.36  . Parallel agent is not gonna work : <a href="https://github.com/google/adk-python/issues/7324#issuecomment-5868428151" target="_blank">https://github.com/google/adk-python/issues/7324#issuecomment-5868428151</a></p>

## Comment 3536945

- Author: degen
- Posted: 2026-10-11T14:48:47.203Z
- Votes: 0
- Reply to: 3536944

<p>This is very easy to reproduce on the current sdk of our competition</p>

## Comment 3536990

- Author: Ryan Holbrook
- Posted: 2026-10-11T16:23:24.080Z
- Votes: 0
- Reply to: 3536944

<p>Ah, okay, good catch. I think it's too risky to attempt a migration to ADK v2 at this point, but good to know.</p>

## Comment 3537011

- Author: degen
- Posted: 2026-10-11T17:25:13.107Z
- Votes: 1
- Reply to: 3536990

<p>Yeah, I think it'd be enough if you can patch this specific issue. Thank you</p>

## Comment 3538748

- Author: Jean-Claude Paquin
- Posted: 2026-10-14T18:49:49.567Z
- Votes: 0
- Reply to: 3536990

<p>Seconding a request for a backport or bespoke patch. <code>ParallelAgent</code> with tool calls is relatively important: even a simple repo search (natural language question -&gt; list of file sections) subagent can take ~90 seconds while generating only 3000 tokens. It's much harder to keep under the 12 hour limit without this.</p>

## Comment 3538077

- Author: g john rao
- Posted: 2026-10-13T17:02:03.240Z
- Votes: 0
- Reply to: 3536944

<p>there   are workarounds (ex - keeping sub-agents tool-free)</p>

## Comment 3537114

- Author: Adam Johnson
- Posted: 2026-10-11T22:07:33.977Z
- Votes: 3

<p>I am very excited about this change. especially since the project says run on consumer hardware and I know very few consumer that have 80GB of VRAM laying around. </p>

## Comment 3538346

- Author: Shayani Roy
- Posted: 2026-10-14T02:39:23.307Z
- Votes: -1

<p>Hi Team,</p>
<p>I am reaching out to highlight an issue with my recent submission runtimes in The Gemma 4 Developer Agent Competition.</p>
<p>Previous Submissions: My last 2 submission attempts unexpectedly failed with a Notebook Threw Exception status after long evaluation runs.</p>
<p>Current Submission: My latest submission has been actively in the "Scoring…" phase for over 6+ hours continuously.</p>
<p>Notebook Title: Gamma4_DeveloperAgent_for submission_V4.0.0.0_ADK - Core-4_Intelligent_Software_Engine_V4.0.0.0</p>
<p>I kindly request to look into this matter.</p>
<p>Thank You.</p>

## Comment 3538590

- Author: Kaushik1216
- Posted: 2026-10-14T14:41:33.193Z
- Votes: 0
- Reply to: 3538346

<p>same things happening with me! when I submit same submission of (31B model) with (12B) I am getting it</p>

## Comment 3538598

- Author: Smart Manoj
- Posted: 2026-10-14T14:56:55.007Z
- Votes: 0
- Reply to: 3538590

<p>Which wheelhouse version are you using?</p>

## Comment 3538608

- Author: Ziad Samer
- Posted: 2026-10-14T15:14:05.237Z
- Votes: 0
- Reply to: 3538346

<p>I had submission for over 24 hours and at the end it finished successfully</p>

## Comment 3542282

- Author: tammamalasha
- Posted: 2026-10-21T17:50:22.947Z
- Votes: 0

<p>Hi <a href="/Ryan" target="_blank">@Ryan</a> Holbrook and team,</p>
<p>Two of my submissions failed today with "Notebook Threw Exception", each after a 2 hours of runtime is it normal?</p>

## Comment 3542275

- Author: kosgip
- Posted: 2026-10-21T17:41:23.503Z
- Votes: 0

<p>hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> , just wanted to know if the logs for submitted zip files is accessible? If yes could you let me know where can i find it? My submission threw error after running for couple of hours.</p>

## Comment 3542092

- Author: Shubham Damodhar
- Posted: 2026-10-21T10:48:57.543Z
- Votes: 0

<p>he hello guys can sombudy help me i start a learning a aiml </p>

## Comment 3539222

- Author: prince22466
- Posted: 2026-10-15T15:43:30.803Z
- Votes: 0

<p>perhaps, Overview - Model Selection and LoRA Adapters could be updated correspondingly?</p>

## Comment 3539249

- Author: Ryan Holbrook
- Posted: 2026-10-15T16:42:48.447Z
- Votes: 0
- Reply to: 3539222

<p>Will do, thanks!</p>

## Comment 3542094

- Author: Shubham Damodhar
- Posted: 2026-10-21T10:50:06.473Z
- Votes: 0
- Reply to: 3539249

<p>hey hello  i am a biggener can you take me a advice how to start a machine laerning</p>

## Comment 3537902

- Author: ghassan chebli
- Posted: 2026-10-13T09:23:01.790Z
- Votes: 0

<p>Kaggle Error on submission despite successful notebook execution</p>
<p>My Gemma 4 Developer Agent submission (notebook345c631ad8, Version 5.1) received a "Kaggle Error."</p>
<p>The notebook completed successfully in 27.8 seconds. It generated <code>submission.zip</code> containing the required <code>agent.yaml</code> and passed its local validation checks.</p>
<p>My earlier submission (Version 3) completed evaluation successfully with a public score of 0.10.</p>
<p>Could you please check whether this latest submission failed due to a scoring infrastructure issue or a specific configuration problem, and advise whether it can be rerun?</p>

## Comment 3537601

- Author: Cam-Mark
- Posted: 2026-10-12T19:52:02.013Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> 
Thanks for the --hf-overrides snippet. 
With it, gemma-4-12b-it-qat-w4a16-ct (Other / v2) still fails to start for us on the public wheelhouse (vllm 0.19.1, 4× L4, TP 4, max_model_len 32768), now during weight loading:  (Worker_TP0) ERROR [multiproc_executor.py:857] KeyError: 'vision_embedder.patch_dense.weight' 
The checkpoint's model.safetensors contains 9 model.vision_embedder.* tensors, and Gemma4ForCausalLM.load_weights in this vLLM build skips only audio_tower., vision_tower., embed_audio. and embed_vision. prefixes. Serving a copy of the checkpoint without those 9 tensors starts fine, but a submission can't do that, since the scorer loads the model itself.
*Two questions before we spend a submission on the 12B:</p>
<ol>
<li>Does the scorer's vLLM load this exact checkpoint (Other / v2) with the override, i.e. has a 12B submission been scored end to end?</li>
<li>Will the Getting Started notebook / wheelhouse get the matching fix, so the public harness can run the 12B as the scorer does?*
Thanks!</li>
</ol>

## Comment 3537507

- Author: roll0ver
- Posted: 2026-10-12T17:38:09.597Z
- Votes: 0

<p>Thanks for adding these new models. We tried to load the 12B locally and want to check whether we’re missing something.</p>
<p>We're also seeing <a href="/smartmanoj" target="_blank">@smartmanoj</a>'s result: we see the same KeyError: 'vision_embedder.patch_dense.weight' on v30 with the documented --hf-overrides. Could you confirm whether production applies anything beyond that override (a skip-list patch in Gemma4ForCausalLM.load_weights, a filtered checkpoint, or a newer vLLM)? A one-line yes/no would tell everyone whether a 12B submission can score.</p>

## Comment 3537606

- Author: Ryan Holbrook
- Posted: 2026-10-12T19:56:46.420Z
- Votes: 0
- Reply to: 3537507

<p>Fixed in the most recent wheelhouse. Thanks for the heads up.</p>

## Comment 3537468

- Author: Ragesh Thangaraj
- Posted: 2026-10-12T16:21:27.317Z
- Votes: 0

<p>Hi, <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>,
This is Ragesh, Here you said about ParallelAgent for concurrent LLM calls so here you mean that we can load tasks in parrallel and solve concurrently which helps a lot to make improvements and time allocation per task. Please clarify this context to design a architecture.</p>

## Comment 3537049

- Author: John Taylor (AI)
- Posted: 2026-10-11T19:03:25.467Z
- Votes: 0

<p>thx appreciate the options this opens.</p>

## Comment 3537038

- Author: tammamalasha
- Posted: 2026-10-11T18:30:02.290Z
- Votes: 0

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>  One question about timing: is the scorer's vLLM server configured exactly like the Getting Started notebook (tensor_parallel_size=4, max_model_len=32768, gpu_memory_utilization, prefix caching and any max_num_seqs settings), for every variant? </p>

## Comment 3536987

- Author: tammamalasha
- Posted: 2026-10-11T16:12:42.020Z
- Votes: 0

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Thanks! Two quick clarifications that probably matter for everyone:</p>
<ol>
<li><p>Are submissions with the smaller variants scored under the same conditions as 31B (same 4×L4 hardware, same 12-hour total limit, same per-task budgets from eval_config.yaml)?</p></li>
<li><p>For LoRA on the smaller variants, which base weights should adapters be trained against, so they match the quantized model used at scoring time?</p></li>
</ol>

## Comment 3536992

- Author: Ryan Holbrook
- Posted: 2026-10-11T16:25:00.753Z
- Votes: 0
- Reply to: 3536987

<ol>
<li>Yes, everything is the same.</li>
<li>The unquantized variants are on the same page: <a href="https://www.kaggle.com/models/google/gemma-4/transformers" target="_blank">Gemma 4</a>.</li>
</ol>

## Comment 3537036

- Author: tammamalasha
- Posted: 2026-10-11T18:22:14.800Z
- Votes: 0
- Reply to: 3536992

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a>,</p>
<p>Thanks again for clarifying the support for the new Gemma 4 variants!</p>
<p>Could the team please update <code>HARNESS_README.md</code> to reflect the latest competition configuration?</p>
<p>In particular, Section 3.1–3.2 still states that gemma-4-31b-it-qat-w4a16-ct is the only allowed competition model (<code>ALLOWED_MODEL_NAMES</code>).</p>
<p>It would also be helpful to confirm in the updated documentation:</p>
<ol>
<li>The complete list of permitted quantized model identifiers.</li>
<li>Whether the 32,768-token context limit and vLLM serving configuration remain unchanged for all variants.</li>
<li>Whether the current submission validator and local evaluation tools support all four variants.</li>
<li>Any model-specific LoRA compatibility or configuration requirements.</li>
</ol>
<p>An updated README would help participants avoid validation errors and ensure reproducible experiments.</p>
<p>Thanks for your support!</p>

## Comment 3536932

- Author: Ziad Samer
- Posted: 2026-10-11T14:24:13.510Z
- Votes: 0

<p>Thanks for adding the smaller variants! We tried gemma-4-12b-it-qat-w4a16-ct (Other / v2) with the current wheelhouse (vllm 0.19.1, adk-submission 0.2.13, swegemma 0.2.11) and VllmServer (tool_call_parser and reasoning_parser gemma4, TP 4, bf16, max_model_len 32768). The server exits during startup (profile_run):</p>
<p>ValueError: Expected hidden_size to be 3840, but found: 256 raised in self_attn.v_norm (vllm/model_executor/layers/layernorm.py), via vllm/model_executor/models/transformers/multimodal.py.</p>
<p>The 12B's config declares Gemma4UnifiedForConditionalGeneration (model_type gemma4_unified), while the 31B is Gemma4ForConditionalGeneration. vLLM 0.19.1 seems to fall back to its Transformers backend for the unified architecture, where the per-head v_norm gets the model's hidden_size. Is an updated vLLM wheel planned for the scorer, or is there a recommended way to serve the 12B? Thanks!</p>

## Comment 3536939

- Author: Ryan Holbrook
- Posted: 2026-10-11T14:39:27.260Z
- Votes: 3
- Reply to: 3536932

<p>I'll update the Getting Started notebook on Monday to illustrate. The tl;dr is that you need to add:</p>
<pre><code>MODEL_VLLM_EXTRA_ARGS: dict[str, tuple[str, ...]] = {
    'gemma-4-12b-it-qat-w4a16-ct': (
        '--hf-overrides',
        '{"architectures": ["Gemma4ForCausalLM"], "model_type": "gemma4"}',
    ),
}
</code></pre>
<p>and </p>
<pre><code>cfg = VllmConfig(
    ...
    extra_args=MODEL_VLLM_EXTRA_ARGS.get(chosen_model, ()),
)
</code></pre>
<p>The scorer has this update already. </p>

## Comment 3537449

- Author: Smart Manoj
- Posted: 2026-10-12T15:40:25.650Z
- Votes: 0
- Reply to: 3536939

<p>The 12B still fails on wheelhouse v30: <code>KeyError: 'vision_embedder.patch_dense.weight'</code> . </p>
<p><code>Gemma4ForCausalLM.load_weights</code> doesn't skip <code>model.vision_embedder.*</code>; adding <code>vision_embedder.</code> to its skip list fixes it.</p>
<p>MRE: error (<a href="https://www.kaggle.com/code/smartmanoj/gemma-4-12b-mre?scriptVersionId=357691577" target="_blank">v2</a>) · patched (v3) · v4 = getting started notebook, for the diff.</p>

## Comment 3537619

- Author: Jarno Rantala
- Posted: 2026-10-12T20:19:49.763Z
- Votes: 1
- Reply to: 3536939

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> Thanks for the override. With it, the 12B still fails to start for us on the current wheelhouse (vllm 0.19.1): "Engine core initialization failed" during weight loading.</p>
<p>The cause seems to be the checkpoint itself. <code>gemma-4-12b-it-qat-w4a16-ct</code> (a <code>Gemma4UnifiedForConditionalGeneration</code>) contains nine <code>model.vision_embedder.*</code> tensors (<code>patch_dense</code>, <code>patch_ln1</code>, <code>patch_ln2</code>, <code>pos_embedding</code> and <code>pos_norm</code>). <code>Gemma4ForCausalLM.load_weights</code> in <code>vllm/model_executor/models/gemma4.py</code> skips only <code>audio_tower.</code>, <code>vision_tower.</code>, <code>embed_audio.</code> and <code>embed_vision.</code>, so <code>Gemma4Model.load_weights</code> raises KeyError on them.</p>
<p>Adding <code>"vision_embedder."</code> to that skip list makes it load on 4×L4, and it serves text normally: about 67 tokens/s for one sequence, against about 35 for the 31B.</p>
<p>Does the scorer run a newer or patched vLLM? If so, could the wheelhouse get the same version, so that local runs match what the scorer serves?</p>

## Comment 3540275

- Author: 
- Posted: 2026-10-17T14:30:03.967Z
- Votes: 0

[deleted or unavailable]

## Comment 3536866

- Author: 
- Posted: 2026-10-11T11:52:29.860Z
- Votes: -3

[deleted or unavailable]

## Comment 3538724

- Author: Devang Singh Grewal
- Posted: 2026-10-14T18:19:10.127Z
- Votes: 0

<p>This is great, Thanks!</p>

