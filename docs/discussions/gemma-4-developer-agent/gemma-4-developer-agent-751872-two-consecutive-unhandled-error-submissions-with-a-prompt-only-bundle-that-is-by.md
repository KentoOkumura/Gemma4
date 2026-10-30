# Two consecutive "unhandled error" submissions with a prompt-only bundle that is byte-identical to a public 0.17–0.24 recipe — could a host share the traceback?

- archived_at: 2026-10-26T10:37:12Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751872

- Author: angu sundaresh
- Posted: 2026-10-23T00:05:56.258Z
- Votes: 0

<p>Submissions 57485880 (2026-10-21 14:24 UTC, completed with error after ~30 min) and 57500887 (2026-10-22 00:00 UTC, error after ~1 h 55 min) both ended with
"Your notebook hit an unhandled error while rerunning your code". No score, no traceback visible to me (only via the API's error_description).
Both are prompt-only, no adapter, no skills. The second one is the public "Budget-Fit Single Agent" bundle unchanged:
eval_config 8 min / 28 tool calls / 240 s / 80 turns; sampling temperature 0.2, top_p 0.95, max_output_tokens 8192, thinking_budget 4096, include_thoughts true; 31B QAT model.
The exact same zip runs clean on 29 public tasks in my own Kaggle GPU kernel (vLLM from the wheelhouse, adk_submission 0.2.13), ~2 h, no traceback.
My earlier submission 57408159 (same notebook structure, 5 min / 40 calls / 4096 / include_thoughts false) scored normally on 2026-10-19.
Questions for the hosts:</p>
<ol>
<li>What was the exception for 57485880 / 57500887? Anything in the bundle, or a scorer-side failure that should be re-scored?</li>
<li>Is there any known failure mode for max_output_tokens 8192 + include_thoughts true at the 32k context on the 4×L4 scorer?
Kaggle user: angusundaresh. Happy to share the zip privately with a </li>
</ol>

