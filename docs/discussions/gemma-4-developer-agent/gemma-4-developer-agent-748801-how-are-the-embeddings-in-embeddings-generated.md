# How are the embeddings in embeddings/ generated?

- archived_at: 2026-10-17T09:07:59Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748801

- Author: Amanie El-Hajj
- Posted: 2026-10-13T05:06:13.714Z
- Votes: 2

<p>The data page describes the .npz files as 256-d “dense semantic vector features” per graph node, used by search_similar_code. Could you share how they were produced, so participants can generate matching embeddings for other repositories ?</p>
<p>Specifically:</p>
<p>Which model or method (a text/code embedding model, or a graph method such as node2vec)?
What input per node (the text field, the name, both, a prompt prefix)?
Any post-processing: truncation to 256 dims, normalization, centring?</p>

## Comment 3538673

- Author: Amanie El-Hajj
- Posted: 2026-10-14T17:07:04.127Z
- Votes: 0

<p>Bumping this, since no answers, is it possible to have some information about this ? Otherwise it would be hard to leverage this tool.</p>

