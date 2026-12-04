# Request: publish top-agent episode/replay datasets (as in Orbit Wars / Pokémon TCG)

- archived_at: 2026-10-17T09:08:18Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749953

- Author: Astraeus
- Posted: 2026-10-16T14:43:45.825Z
- Votes: 0

<p>Would the team consider publishing periodic episode/replay datasets for top-performing agents, like the staff-published daily episode datasets in Orbit Wars ("Orbit Wars top-10% daily episode replay datasets") and the Pokémon TCG AI Battle Challenge ("Daily Top Episodes Datasets")?</p>
<p>The public episodes endpoint returns "No episodes found" for leaderboard submissions, so there's currently no way to study how the strongest agents actually solve tasks. Trajectories from top agents would enable imitation learning, strategy analysis, and much stronger post-competition writeups — and there's clear community appetite for it (several threads on training-data generation are active right now).</p>
<p>Even a weekly top-10% snapshot, or a post-competition full dump, would be hugely valuable to everyone working on agent quality here. Thanks for considering!</p>

## Comment 3539810

- Author: Ryan Holbrook
- Posted: 2026-10-16T15:02:53.270Z
- Votes: 0

<p>Hi <a href="/astraeusdotdev" target="_blank">@astraeusdotdev</a>,</p>
<p>It's an interesting idea! And you're right that while we do publish replays for agents in our simulation competitions, there's nothing similar for traditional competitions. Unfortunately, I don't think this will be possible, at least for this competition, since publishing the replays on the test set would also publish significant parts of the test set itself. (In fact, someone could use published traces to intentionally exfiltrate all or most of the test data.)</p>
<p>I do like the idea though. Perhaps something similar could work with a different setup.</p>

