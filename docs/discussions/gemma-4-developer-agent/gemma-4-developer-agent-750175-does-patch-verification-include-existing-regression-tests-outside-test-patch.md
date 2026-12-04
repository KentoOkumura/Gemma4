#  Does patch verification include existing regression tests outside test_patch?

- archived_at: 2026-10-17T09:08:25Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750175

- Author: Geremie Yeo
- Posted: 2026-10-17T04:50:05.912Z
- Votes: 0

<p>On the public task <code>fastapi_15589</code>, Gemma 4 31B generated this patch </p>
<pre><code>diff --git a/fastapi/dependencies/utils.py b/fastapi/dependencies/utils.py
index 7c6558c69..aec6209b6 100644
--- a/fastapi/dependencies/utils.py
+++ b/fastapi/dependencies/utils.py
@@ -830,6 +830,8 @@ def request_params_to_args(
     for key in received_params.keys():
         if key not in processed_keys:
             if isinstance(received_params, (ImmutableMultiDict, Headers)):
+                if isinstance(received_params, Headers) and default_convert_underscores and "_" in key:
+                    continue
                 value = received_params.getlist(key)
                 if isinstance(value, list) and (len(value) == 1):
                     params_to_process[key] = value[0]
</code></pre>
<p>It passes all 7 designated verification tests and receives resolved=True using the grader from <code>swegemma==0.2.11</code>. However, running the existing repository suite shows 2 regressions: the original snapshot passes 3,129 tests, while the patched version passes 3,127 and fails 2.</p>
<p>Is verification intentionally limited to the test files selected by <code>test_patch</code>, or does hidden-set scoring also run additional regression tests? </p>

