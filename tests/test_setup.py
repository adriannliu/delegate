import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from skills.delegate.scripts import delegate as d


def setup(*args):
    out = io.StringIO()
    with patch("sys.argv", ["delegate", "setup", *args]), redirect_stdout(out):
        d.main()
    return out.getvalue()


@patch.dict(os.environ, {}, clear=True)
class Setup(unittest.TestCase):
    @patch("http.client.HTTPSConnection")
    @patch("http.client.HTTPConnection")
    def test_no_implicit_route_or_connection(self, http, https):
        os.environ["GROQ_API_KEY"] = "private-value"
        summary = setup()
        self.assertIn("GROQ_API_KEY present", summary)
        self.assertIn("NVIDIA_API_KEY missing", summary)
        self.assertNotIn("private-value", summary)
        with self.assertRaises(ValueError):
            d.route()
        self.assertIn("DELEGATE_PROVIDER=groq", setup("groq"))
        self.assertIn("DELEGATE_MODEL=openai/gpt-oss-120b", setup("groq"))
        self.assertIn("https://build.nvidia.com/", setup("nvidia"))
        http.assert_not_called()
        https.assert_not_called()

    @patch("http.client.HTTPConnection")
    def test_local_models_only_on_request(self, http):
        os.environ["DELEGATE_BASE_URL"] = "https://ignored.invalid"
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"models":[{"name":"coder:7b"},{"name":"a;bad"},{"name":"remote:cloud","remote_host":"remote"}]}'
        output = setup("ollama")
        http.assert_called_once_with("127.0.0.1", 11434, timeout=2)
        http.return_value.request.assert_called_once_with("GET", "/api/tags")
        self.assertIn("DELEGATE_MODEL=coder:7b", output)
        self.assertNotIn("bad", output)
        self.assertNotIn("remote", output)
        self.assertNotIn("DELEGATE_PROVIDER", os.environ)
        http.return_value.close.assert_called_once()

    @patch("http.client.HTTPConnection")
    def test_local_unavailable_or_no_models(self, http):
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"models":[]}'
        self.assertIn("ollama pull", setup("ollama"))
        response.status = 302
        with self.assertRaisesRegex(ValueError, "HTTP 302"):
            setup("ollama")
        response.status = 200
        response.read.return_value = b'{"models": "not an array"}'
        with self.assertRaises(ValueError):
            setup("ollama")
        http.return_value.request.side_effect = ConnectionRefusedError()
        self.assertIn("Start Ollama", setup("ollama"))

    def test_custom_requires_explicit_settings(self):
        self.assertIn("DELEGATE_BASE_URL", setup("custom"))
        os.environ.update(
            DELEGATE_BASE_URL="http://remote.invalid/v1", DELEGATE_MODEL="demo"
        )
        with self.assertRaises(ValueError):
            setup("custom")
