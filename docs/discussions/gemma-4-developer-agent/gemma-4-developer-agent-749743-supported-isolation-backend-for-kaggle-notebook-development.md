# Supported isolation backend for Kaggle notebook development

- archived_at: 2026-10-17T09:07:21Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749743

- Author: zizzi
- Posted: 2026-10-15T21:53:51.805Z
- Votes: 0

<p>I want to run controlled development experiments on Kaggle’s L4×4 GPUs while keeping reference patches, verification tests and held-out tasks inaccessible to the solving agent.</p>
<p>In my tested runtime, Docker and its daemon socket are absent, Bubblewrap is absent, and user namespace creation fails with EPERM.</p>
<p>Is there an officially supported sandbox executor or sanitized development-only notebook template that retains L4×4 access? If so, could you share the exact setup?</p>

## Comment 3539478

- Author: 
- Posted: 2026-10-16T02:14:16.763Z
- Votes: 0

[deleted or unavailable]

