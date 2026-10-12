"""Print narrowly scoped Pygments/HTTPX behavior in an isolated package environment."""

import importlib.util
import json
import platform
from importlib.metadata import version

report = {"python": platform.python_version()}
if importlib.util.find_spec("pygments"):
    from pygments.styles import get_style_by_name
    from pygments.token import Token

    report["Pygments"] = version("Pygments")
    report["colors"] = {
        style: {
            str(token): get_style_by_name(style).style_for_token(token)["color"]
            for token in (
                Token.Keyword.Namespace,
                Token.Operator,
                Token.Text,
                Token.Text.Whitespace,
                Token.Comment,
            )
        }
        for style in ("monokai", "emacs")
    }
    from pygments.lexers import PythonLexer, guess_lexer

    report["python_tokenization"] = {
        text: [(str(token), value) for token, value in PythonLexer().get_tokens(text)]
        for text in ("import this", "x = 1")
    }
    report["guessed_language"] = {text: guess_lexer(text).name for text in ("import this", "a=1")}
if importlib.util.find_spec("httpx"):
    import httpx

    report["httpx"] = version("httpx")
    report["accept_encoding"] = httpx.Client().headers["accept-encoding"]
    report["brotlicffi_installed"] = importlib.util.find_spec("brotlicffi") is not None
print(json.dumps(report))
