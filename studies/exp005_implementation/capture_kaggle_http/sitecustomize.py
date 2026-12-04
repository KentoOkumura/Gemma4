"""Capture bounded HTTP error details without printing request bodies or credentials."""
import json
import os
import re
from pathlib import Path

import requests

_original = requests.Response.raise_for_status


def _capture(self):
    if self.status_code >= 400 and 'kernels.KernelsApiService/SaveKernel' in self.url:
        text = self.text[:4000]
        text = re.sub(r'https?://[^\s"<>]+', '<url>', text)
        text = re.sub(r'[A-Za-z0-9+/=_-]{200,}', '<opaque-data>', text)
        Path(os.environ['KAGGLE_DIAGNOSTIC_ERROR_FILE']).write_text(json.dumps({
            'http_status': self.status_code, 'response': text,
        }, indent=2)+'\n')
    return _original(self)


requests.Response.raise_for_status = _capture
