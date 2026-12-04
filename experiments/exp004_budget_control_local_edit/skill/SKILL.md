---
name: budget-control
description: Search, read, locally edit, compile, and run one existing targeted test within the task budget.
---

Use run_skill_script for every repository operation.
Always include the fixed outer strings skill_name=budget-control and file_path=control.py.
args is an object with exactly one field, request. Its value is ONE multiline string.
The first line is the operation name. Following lines contain the required key=value fields.
Use actual newlines, not literal backslash-n. Keep field values unquoted and preserve spaces.
For edit, put path=... on the second line and SEARCH/REPLACE blocks directly below it.
Do not use an args array, individual CLI options, nested operation objects, positional_args, or short_options.
Every Gemma string begins and ends with <|"|>. Close skill_name and file_path before args.
Keep the complete request, including any brackets or quotes in source code, inside ONE pair of Gemma string delimiters.
Code fences below show examples only; do not put Markdown fences inside tool calls.
If argument validation fails, rebuild all three outer fields and close each string and object.

Every invocation reaching the script consumes one operation, including rejected requests.
Only the fields shown for an operation are accepted. Do not repeat fields or combine operations.

Find at most 40 repository paths.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>find_files
pattern=**/*name*.py<|"|>}}
```

Search for at most 20 literal matches. text is a single line; an equals sign in its value is literal.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>search
pattern=**/*.py
text=identifier<|"|>}}
```

Read one exact file, at most 200 lines and 12000 characters. Both endpoints count towards the line limit.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>read
path=package/file.py
start=1
end=100<|"|>}}
```

Edit one file. Copy exact current lines into SEARCH and replacement lines into REPLACE.
Preserve indentation and actual newlines; omit displayed line numbers. Empty SEARCH creates a file;
empty REPLACE deletes matched lines. Multiple blocks may follow for the same file.
The existing editor checks the match and Python syntax before saving. Rejected edits leave the file unchanged.
The marker lines must be exactly as shown. All other lines inside the blocks are source text, including key=value lines.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>edit
path=package/file.py
<<<<<<< SEARCH
    return old_value
=======
    return new_value
>>>>>>> REPLACE<|"|>}}
```

Compile one changed Python file without importing it.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>syntax
path=package/file.py<|"|>}}
```

Run one unchanged existing pytest file or node with fixed arguments.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>test
runner=pytest
target=tests/test_file.py::test_method<|"|>}}
```

Run one existing unittest module, class, or method.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>test
runner=unittest
target=tests.test_file.TestClass.test_method<|"|>}}
```

Inspect counters, source changes, changed files and the read-only diff.

```text
call:run_skill_script{skill_name:<|"|>budget-control<|"|>,file_path:<|"|>control.py<|"|>,args:{request:<|"|>status<|"|>}}
```

Use only repository-relative paths. No shell, regex searches, extra shell options,
batches of operations, arbitrary Python, test edits, scratch scripts, symlinks, or files
outside the repository. Syntax is checked before saving Python edits. Targeted test
failure due to an existing environment issue does not authorize changing tests.

At the end of operation 12, if there is no substantive Python source change, broad
search closes permanently. Before the source edit only two further local reads are
allowed, and tests wait until after the edit. If source changed earlier, broad
search still closes after operation 20. Read-only status and editing remain available.
The response states allowed operations and remaining budget. A comment/docstring,
whitespace, or dummy pass does not count as a source edit. A legitimate non-Python
fix may be submitted without adding a dummy Python edit. Never reopen broad search.
At operation 27, call official submit_patch next. This conservative stop is kept
from the first revision. Official submit_patch does not consume a tool operation;
it must still complete within the original 7-minute session limit.
