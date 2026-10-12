import json
import os
import platform
import tempfile
from importlib.metadata import version
from pathlib import Path

import requests
from pygments.lexers import guess_lexer_for_filename
from pygments.styles import get_style_by_name
from pygments.token import Token

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / ".netrc"
    path.write_text("machine example.com login user password pass\ndefault\n")
    previous = os.environ.get("NETRC")
    os.environ["NETRC"] = str(path)
    try:
        netrc_auth = requests.utils.get_netrc_auth("http://httpbin.org/")
    finally:
        if previous is None:
            del os.environ["NETRC"]
        else:
            os.environ["NETRC"] = previous

parsed_header = requests.utils._parse_content_type_header(
    "multipart/form-data; boundary=something; no_equals"
)
prepared = requests.Request(method="GET", url="http://127.0.0.1:10000//v:h").prepare()
request_url = requests.adapters.HTTPAdapter().request_url(prepared, {})
no_proxy = requests.utils.should_bypass_proxies(
    "http://prelocalhost/", no_proxy="localhost, anotherdomain.com, newdomain.com:1234, .d.o.t"
)
emacs_whitespace = get_style_by_name("emacs").style_for_token(Token.Text.Whitespace)["color"]
monokai_keyword = get_style_by_name("monokai").style_for_token(Token.Keyword.Namespace)["color"]
lexer = guess_lexer_for_filename("banana.py", "import this")
report = {
    "python": platform.python_version(),
    "requests_version": version("requests"),
    "pygments_version": version("pygments"),
    "ipython_version": version("ipython"),
    "ipython_pygments_lexers_version": version("ipython-pygments-lexers"),
    "scope": "Isolated dependency behavior only; not a full task or repaired official evaluation.",
    "netrc_empty_default": {
        "actual": netrc_auth,
        "test_expected": None,
        "matches_saved_failure": netrc_auth == ("", ""),
    },
    "content_type_no_equals": {
        "actual": parsed_header,
        "test_expected": ["multipart/form-data", {"boundary": "something"}],
        "matches_saved_failure": parsed_header[1].get("no_equals") is True,
    },
    "leading_slashes": {
        "actual": request_url,
        "test_expected": "//v:h",
        "matches_saved_failure": request_url == "/v:h",
    },
    "proxy_domain_boundary": {
        "actual": no_proxy,
        "test_expected": False,
        "matches_saved_failure": no_proxy is True,
    },
    "emacs_whitespace_color": {
        "actual": emacs_whitespace,
        "test_expected": "000000",
        "matches_saved_failure": emacs_whitespace == "bbbbbb",
    },
    "monokai_keyword_color": {
        "actual": monokai_keyword,
        "saved_test_expected": "f92672",
        "matches_saved_failure": monokai_keyword == "ff4689",
    },
    "python_lexer_guess": {
        "actual": lexer.name,
        "alias": lexer.aliases[0],
        "test_expected": "Python",
        "matches_saved_failure": lexer.name == "IPython",
    },
}
assert report["requests_version"] == "2.32.4"
assert report["pygments_version"] == "2.20.0"
assert all(
    report[k]["matches_saved_failure"]
    for k in [
        "netrc_empty_default",
        "content_type_no_equals",
        "leading_slashes",
        "proxy_domain_boundary",
        "emacs_whitespace_color",
        "monokai_keyword_color",
        "python_lexer_guess",
    ]
)
output = (
    Path(__file__).resolve().parents[2]
    / "experiments/exp001_budget_fit_baseline/artifacts/gold_failure_dependency_reproduction.json"
)
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
