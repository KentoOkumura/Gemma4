# ruff: noqa: UP031
"""v19 SEARCH/REPLACE subset; no CLI, cleanup, trace, or persisted retry state."""

import difflib
import os
import re
import subprocess
import tempfile

SEARCH = re.compile(r"^\s*<{5,9} ?SEARCH\s*$")

DIVIDER = re.compile(r"^\s*=======\s*$")

REPLACE = re.compile(r"^\s*>{5,9} ?REPLACE\s*$")

USAGE = (
    "usage: python3 /tmp/g4edit.py path/to/file.py <<'EDIT'\n"
    "<<<<<<< SEARCH\nexact current lines\n=======\nreplacement lines\n>>>>>>> REPLACE\nEDIT"
)


class NotApplied(Exception):
    def __init__(self, message, context=""):
        super().__init__(message)
        self.context = context


def region(lines, start, length, margin=12, limit=3500):
    lo, hi = max(0, start - margin), min(len(lines), start + max(length, 1) + margin)
    shown, size = [], 0
    for j in range(lo, hi):
        row = "%5d| %s" % (j + 1, lines[j][:200])
        if size + len(row) > limit:
            break
        shown.append(row)
        size += len(row) + 1
    return "Current %s lines %d-%d:\n%s" % ("code", lo + 1, lo + len(shown), "\n".join(shown))


def protected(rel):
    parts = rel.lower().split("/")
    name = parts[-1]
    return (
        ".git" in parts
        or any(part in ("test", "tests") for part in parts[:-1])
        or name in ("conftest.py", "pytest.ini")
        or (name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")))
    )


def toplevel():
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return os.path.realpath(out.stdout.decode().strip())
    except Exception:
        return os.path.realpath(os.getcwd())


def untranslate(text, root):
    # The subprocess sandbox rewrites literal /tmp and /workspace in commands to
    # its own directories; undo that inside the edit text.
    tmp = os.environ.get("TMPDIR")
    if tmp and os.path.basename(root) == "workspace":
        base = os.path.dirname(root)
        if (
            os.path.realpath(os.path.dirname(tmp)) == base
            and os.path.basename(tmp.rstrip("/")) == "tmp"
        ):
            text = text.replace(base + "/workspace", "/workspace").replace(base + "/tmp", "/tmp")
    return text


def parse(text):
    blocks, lines, i = [], text.replace("\r\n", "\n").split("\n"), 0
    while i < len(lines):
        if not SEARCH.match(lines[i]):
            i += 1  # text outside blocks (a file name, a fence) is ignored
            continue
        j = i + 1
        while j < len(lines) and not DIVIDER.match(lines[j]):
            if SEARCH.match(lines[j]) or REPLACE.match(lines[j]):
                raise NotApplied(
                    "USAGE: block %d has no ======= line\n%s" % (len(blocks) + 1, USAGE)
                )
            j += 1
        k = j + 1
        while k < len(lines) and not REPLACE.match(lines[k]):
            if SEARCH.match(lines[k]) or DIVIDER.match(lines[k]):
                break
            k += 1
        if j >= len(lines) or k >= len(lines) or not REPLACE.match(lines[k]):
            raise NotApplied(
                "USAGE: block %d is not closed by >>>>>>> REPLACE\n%s" % (len(blocks) + 1, USAGE)
            )
        blocks.append((lines[i + 1 : j], lines[j + 1 : k]))
        i = k + 1
    if not blocks:
        raise NotApplied("USAGE: no SEARCH/REPLACE block on stdin\n" + USAGE)
    return blocks


def windows(file_lines, search, key):
    n, target = len(search), [key(x) for x in search]
    keys = [key(x) for x in file_lines]
    return [i for i in range(len(file_lines) - n + 1) if keys[i : i + n] == target]


def indent(line):
    return line[: len(line) - len(line.lstrip())]


def reindent(replace, search, window):
    src = next((indent(x) for x in search if x.strip()), "")
    dst = next((indent(x) for x in window if x.strip()), "")
    if src == dst:
        return replace
    if dst.startswith(src):
        extra = dst[len(src) :]
        return [extra + x if x.strip() else x for x in replace]
    if src.startswith(dst):
        cut = len(src) - len(dst)
        return [x[cut:] if x[:cut].strip() == "" else x.lstrip() for x in replace]
    return replace


def closest(file_lines, search):
    n = max(1, len(search))
    want = "\n".join(x.strip() for x in search)
    best, where = 0.0, 0
    for i in range(0, max(1, len(file_lines) - n + 1)):
        got = "\n".join(x.strip() for x in file_lines[i : i + n])
        matcher = difflib.SequenceMatcher(None, want, got, autojunk=False)
        if matcher.real_quick_ratio() > best and matcher.quick_ratio() > best:
            ratio = matcher.ratio()
            if ratio > best:
                best, where = ratio, i
    lo, hi = max(0, where - 1), min(len(file_lines), where + n + 1)
    return "\n".join(
        "%5d| %s" % (j + 1, file_lines[j][:160]) for j in range(lo, min(hi, lo + 12))
    ), where


def numbered(lines, start, mark=None):
    return "\n".join(
        "%s%5d| %s" % (">" if j == mark else " ", j + 1, lines[j][:160])
        for j in range(max(0, start), min(len(lines), start + 7))
    )


def apply_block(lines, search, replace, number):
    if not search:
        raise NotApplied(
            "block %d has an empty SEARCH section, but the file already has content; "
            "copy the lines to change (or the lines around an insertion) into SEARCH" % number
        )
    if (
        replace
        and len(replace) > len(search)
        and windows(replace, search, lambda x: x.rstrip())
        and len(windows(lines, replace, lambda x: x.rstrip())) == 1
    ):
        at = windows(lines, replace, lambda x: x.rstrip())[0]
        return (
            lines,
            "already present",
            region(lines, at, len(replace), 4),
        )  # an insertion already made
    for name, key in (("exact", lambda x: x), ("trailing whitespace", lambda x: x.rstrip())):
        found = windows(lines, search, key)
        if len(found) == 1:
            i = found[0]
            new = lines[:i] + replace + lines[i + len(search) :]
            return new, name, region(new, i, len(replace), 4)
        if len(found) > 1:
            raise NotApplied(
                "block %d: SEARCH matches %d places (lines %s); add surrounding lines so it "
                "matches exactly once"
                % (number, len(found), ", ".join(str(i + 1) for i in found[:8])),
                region(lines, found[0], len(search), 6),
            )
    if len(search) == 1 and len(replace) == 1 and search[0].strip():
        fragment = re.compile(r"(?<!\w)" + re.escape(search[0].strip()) + r"(?!\w)")
        hits = [(i, m) for i, line in enumerate(lines) for m in fragment.finditer(line)]
        if len(hits) == 1:
            (i, m), new = hits[0], replace[0].strip()
            changed = (
                lines[:i] + [lines[i][: m.start()] + new + lines[i][m.end() :]] + lines[i + 1 :]
            )
            return changed, "fragment", region(changed, i, 1, 4)
    found = windows(lines, search, lambda x: x.strip())
    if len(found) == 1:
        i = found[0]
        new = (
            lines[:i]
            + reindent(replace, search, lines[i : i + len(search)])
            + lines[i + len(search) :]
        )
        return new, "indentation", region(new, i, len(replace), 4)
    if len(found) > 1:
        raise NotApplied(
            "block %d: SEARCH matches %d places when indentation is ignored (lines %s); add "
            "surrounding lines" % (number, len(found), ", ".join(str(i + 1) for i in found[:8])),
            region(lines, found[0], len(search), 6),
        )
    significant = [x.strip() for x in replace if x.strip()]
    if (len(significant) >= 2 or (significant and len(significant[0]) >= 16)) and len(
        windows(lines, replace, lambda x: x.rstrip())
    ) == 1:
        at = windows(lines, replace, lambda x: x.rstrip())[0]
        return lines, "already present", region(lines, at, len(replace), 4)
    present = windows(lines, replace, lambda x: x.rstrip()) if significant else []
    hint = (
        (
            "\nThe REPLACE text already appears at line %d; "
            "if that is your earlier edit, it is already "
            "applied." % (present[0] + 1)
        )
        if len(present) == 1
        else ""
    )
    near, where = closest(lines, search)
    raise NotApplied(
        "block %d: SEARCH text not found. Closest current lines (copy SEARCH from these, "
        "without the line numbers):\n%s%s" % (number, near, hint),
        region(lines, where, len(search)),
    )


def run(argv, stdin):
    if len(argv) != 1 or argv[0].startswith("-"):
        raise NotApplied("USAGE: give exactly one file path\n" + USAGE)
    root = toplevel()
    path = os.path.realpath(os.path.join(os.getcwd(), argv[0]))
    if path != root and not path.startswith(root + os.sep):
        raise NotApplied(f"{argv[0]} is outside the repository {root}")
    rel = os.path.relpath(path, root)
    if protected(rel):
        raise NotApplied(
            f"PROTECTED: {rel} is a test/configuration path; fix the source instead and check "
            "behaviour with a script in /tmp"
        )
    blocks = parse(untranslate(stdin, root))
    exists = os.path.exists(path)
    if exists and not os.path.isfile(path):
        raise NotApplied(f"{rel} is not a regular file")
    raw = open(path, "rb").read() if exists else b""
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    except UnicodeDecodeError:
        raise NotApplied(f"{rel} is not UTF-8 text") from None
    newline = "\r\n" if "\r\n" in text else "\n"
    final_newline = text.endswith(newline) or not text
    lines = text.split(newline)
    if final_newline:
        lines.pop()
    notes, contexts = [], []
    if not text:
        if len(blocks) != 1 or blocks[0][0]:
            raise NotApplied(
                f"{rel} does not exist or is empty: use one block with an empty SEARCH section to "
                "create it"
            )
        lines, notes = list(blocks[0][1]), ["new file" if not exists else "filled empty file"]
    else:
        for number, (search, replace) in enumerate(blocks, 1):
            lines, how, context = apply_block(lines, search, replace, number)
            notes.append(how)
            contexts.append(context)
    new_text = newline.join(lines) + (newline if final_newline and lines else "")
    if exists and new_text == text:
        return (
            "ALREADY_APPLIED {}: SEARCH is gone and the REPLACE text is already in the file; file "
            "unchanged. Do not resend this edit; run your reproduction or tests next.\n{}".format(
                rel, contexts[-1] if contexts else ""
            )
        ), 0
    if path.endswith((".py", ".pyi")):
        try:
            compile(new_text, path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as error:
            raise NotApplied(f"SYNTAX_ERROR: edited Python must compile: {error}") from error
    directory = os.path.dirname(path)
    if not exists:
        os.makedirs(directory, exist_ok=True)
    mode = os.stat(path).st_mode & 0o7777 if exists else 0o644
    fd, temporary = tempfile.mkstemp(prefix=".g4edit-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write((b"\xef\xbb\xbf" if bom else b"") + new_text.encode("utf-8"))
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    diff = list(
        difflib.unified_diff(
            text.split(newline), new_text.split(newline), "a/" + rel, "b/" + rel, lineterm="", n=1
        )
    )
    shown = "\n".join(x[:160] for x in diff[:40]) + (
        "\n... (%d more diff lines)" % (len(diff) - 40) if len(diff) > 40 else ""
    )
    return "APPLIED %s (%d block%s: %s)\n%s" % (
        rel,
        len(blocks),
        "" if len(blocks) == 1 else "s",
        ", ".join(notes),
        shown,
    ), 0
