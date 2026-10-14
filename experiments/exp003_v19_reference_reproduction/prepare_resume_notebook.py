"""Build a self-contained resume source while preserving every inference byte."""

from pathlib import Path


def build_source(original, startup):
    marker = b"# %% [markdown]\n# ## 6. Setup and configuration\n"
    if original.count(marker) != 1:
        raise ValueError("Expected one inference setup section")
    startup = startup.replace(
        b"\n# %%\ndef prepare_resume_input", b"\n\n# %%\ndef prepare_resume_input"
    )
    addition = (
        b"# BEGIN CHECKPOINT STARTUP\n" + startup.rstrip(b"\n") + b"\n# END CHECKPOINT STARTUP\n"
    )
    return original.replace(marker, addition + marker, 1)


if __name__ == "__main__":
    directory = Path(__file__).resolve().parent
    original = directory / f"{directory.name}_inference.py"
    target = directory / f"{directory.name}_resume.py"
    target.write_bytes(
        build_source(original.read_bytes(), (directory / "resume_startup.py").read_bytes())
    )
    print(target)
