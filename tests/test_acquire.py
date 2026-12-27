import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from review import acquire, registry


class Response(io.BytesIO):
    status = 200

    def __init__(self, body, url="https://journals.example/article"):
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body))}
        self.geturl = lambda: url


class FetchTest(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.case = Path(root.name)
        self.inbox = self.case / "inbox"
        self.inbox.mkdir()
        self.dest = self.inbox / "P1.pdf"
        self.direct = "https://journals.example/article.pdf"
        self.pdf = b"%PDF-1.7\n" + b"0" * 66000 + b"\n%%EOF\n"
        mock = patch.object(acquire, "build_opener")
        self.request = mock.start().return_value.open
        self.addCleanup(mock.stop)

    def fetch(self, **fields):
        row = dict(paper_id="P1", title="合成示例", identity="pending", **fields)
        columns = list(dict.fromkeys([*registry.CATALOG, "publisher_pdf_url"]))
        registry.write_csv(self.case / "catalog.csv", columns, [row])
        return acquire.fetch(self.case, "P1")

    def test_direct_and_no_overwrite(self):
        self.request.return_value = Response(self.pdf)
        result = self.fetch(publisher_pdf_url=self.direct, doi="10.1234/test")
        self.assertIn("待核对", result)
        self.assertEqual(self.dest.read_bytes(), self.pdf)
        self.assertFalse((self.case / "sources").exists())
        self.assertIn("未覆盖", acquire.fetch(self.case, "P1"))
        self.request.assert_called_once_with(self.direct, timeout=25)

    def test_landing_meta_and_redirect(self):
        body = b'<META content="/article.pdf" name="citation_pdf_url">'
        self.request.side_effect = [Response(body), Response(self.pdf)]
        self.assertIn("待核对", self.fetch(doi="10.1234/test"))
        self.assertEqual([c.args[0] for c in self.request.call_args_list],
                         ["https://doi.org/10.1234/test", self.direct])

    def test_access_control(self):
        self.request.side_effect = HTTPError(self.direct, 403, "no", {}, None)
        result = self.fetch(publisher_pdf_url=self.direct, doi="10.1234/test")
        self.assertIn("转浏览器", result)
        self.assertIn("https://doi.org/10.1234/test", result)
        self.assertEqual(self.request.call_count, 1)
        self.assertFalse(self.dest.exists())

    def test_non_pdf_truncated_or_oversize(self):
        self.request.side_effect = [Response(b"<html>Sign in</html>"),
                                    Response(b"%PDF-1.7\nincomplete"), Response(self.pdf)]
        with patch.object(acquire, "PDF_LIMIT", 2048):
            result = self.fetch(publisher_pdf_url=self.direct, oa_pdf_url="https://oa.example/pdf",
                                primary_url="https://journals.example/landing?temporary=xyz")
        self.assertIn("转浏览器", result)
        self.assertNotIn("xyz", result)
        self.assertEqual(list(self.inbox.iterdir()), [])

    def test_decline_unsafe_urls(self):
        self.fetch(primary_url="https://user:secret@journals.example/a",
                   publisher_pdf_url="file:///test.pdf", oa_pdf_url="https://127.0.0.1/a")
        self.request.assert_not_called()
        with self.assertRaises(ValueError):
            acquire._HTTPSRedirect().redirect_request(None, None, 302, "", {}, "http://x.example/pdf")
