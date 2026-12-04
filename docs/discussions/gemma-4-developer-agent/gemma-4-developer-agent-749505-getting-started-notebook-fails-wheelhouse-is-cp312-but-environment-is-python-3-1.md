# Getting Started notebook fails: wheelhouse is cp312 but environment is Python 3.13 / torch 2.11

- archived_at: 2026-10-17T09:07:15Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749505

- Author: Iswar Patra
- Posted: 2026-10-15T06:43:00.228Z
- Votes: 1

<p>Hi organizers and everyone,</p>
<p>I can't run the official Getting Started notebook in a fresh notebook. Section 1 (wheelhouse install) fails before anything else runs.</p>
<p>What I see:</p>
<ul>
<li>Environment setting: "Pin to original environment (2026-10-03)"</li>
<li>Python: 3.13.15</li>
<li>torch: 2.11.0+cu128 (preinstalled)</li>
<li>Competition data, the gemma-4-developer-agent-wheelhouse dataset and the Gemma 4 models are all attached.</li>
</ul>
<p>Error from the install cell:
ERROR: apache_tvm_ffi-0.1.13.post3-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl is not a supported wheel on this platform.</p>
<p>I checked every wheel in the wheelhouse against this Python. 32 are usable and 9 are cp312-only: apache_tvm_ffi, cbor2, ijson, msgspec, nvidia_cudnn_frontend, outlines_core, pybase64, setproctitle, xgrammar.</p>
<p>Second problem: the vllm wheel in the wheelhouse requires torch==2.10.0 (plus torchvision 0.25.0 and torchaudio 2.10.0), but the image has torch 2.11.0. vllm and swegemma are not installed in the image.</p>
<p>The saved outputs of the official notebook show Python 3.12 paths (/usr/local/lib/python3.12/dist-packages), so it looks like the notebook environment now differs from the one the wheelhouse was built for. The system also has /usr/bin/python3.12 (3.12.3), but it has no pip or torch, so I can't use it.</p>
<p>Questions:</p>
<ol>
<li>Is there an environment setting or notebook version that gives Python 3.12 and torch 2.10 for this competition?</li>
<li>Will the wheelhouse be rebuilt for Python 3.13 / torch 2.11, or will the environment be fixed?</li>
<li>Is there a recommended way to test submissions locally in the meantime?</li>
</ol>
<p>Note: I checked this on a session with Accelerator set to None; I haven't confirmed whether the L4 x4 image differs.</p>
<p>Thanks!</p>

## Comment 3539175

- Author: Ryan Holbrook
- Posted: 2026-10-15T14:09:06.960Z
- Votes: 0

<p>Try starting from a direct fork of the Getting Started notebook. It should still be pinned to the original Python 3.12 image.</p>

