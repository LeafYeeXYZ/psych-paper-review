"""单篇全文候选下载。文件留在 inbox，归属及版本另行核对。"""
import ipaddress
import os
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from . import registry

PDF_LIMIT = 64 * 1024 * 1024


def _https(url):
    try:
        p = urlsplit(url)
        host = (p.hostname or "").rstrip(".")
        if (p.scheme != "https" or p.username is not None or p.port not in (443, None)
                or "." not in host or host.endswith((".local", ".localhost"))
                or "\\" in url or any(ord(c) <= 32 for c in url)):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return not host.rsplit(".", 1)[-1].isdigit()
    except ValueError:
        return False


class _HTTPSRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _https(newurl):
            raise ValueError("不接受此重定向")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Landing(HTMLParser):
    pdf = ""

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "meta" and (data.get("name") or "").lower() == "citation_pdf_url":
            self.pdf = (data.get("content") or "").strip()


def _download(opener, url, dest, follow_meta=True):
    with opener.open(url, timeout=25) as response:
        if response.status != 200:
            return f"HTTP {response.status}"
        first = response.read(1024)
        if first.lstrip().startswith(b"%PDF-"):
            size = int(response.headers.get("Content-Length") or 0)
            if size > PDF_LIMIT:
                return "PDF 超出大小限制"
            with TemporaryDirectory(dir=dest.parent) as tmp:
                staged = Path(tmp) / "candidate.pdf"
                with staged.open("xb") as file:
                    chunk, tail = first, b""
                    while chunk:
                        if file.tell() + len(chunk) > PDF_LIMIT:
                            return "PDF 超出大小限制"
                        file.write(chunk)
                        tail = (tail + chunk)[-1024:]
                        chunk = response.read(65536)
                    if (size and size != file.tell()) or not tail.rstrip().endswith(b"%%EOF"):
                        return "PDF 可能不完整"
                os.link(staged, dest)
                return ""
        if not follow_meta:
            return "响应不是 PDF"
        parser = _Landing()
        parser.feed((first + response.read(1024 * 1024)).decode("utf-8", errors="replace"))
        link = urljoin(response.geturl(), parser.pdf)
        if not parser.pdf or not _https(link) or link in (url, response.geturl()):
            return "未找到可直接下载的 PDF"
    return _download(opener, link, dest, follow_meta=False)


def fetch(case: Path, paper_id: str) -> str:
    row = registry.catalog(case).get(registry.check_id(paper_id))
    if not row:
        raise ValueError("请先登记题录")
    dest = case / "inbox" / (paper_id + ".pdf")
    if dest.exists() or dest.is_symlink():
        return f"已有同名文件，未覆盖。请核对 {dest}"
    doi = registry.normalize_doi(row["doi"])
    landing = "https://doi.org/" + quote(doi, safe="/") if doi else ""
    urls = [row.get("publisher_pdf_url", ""), row["oa_pdf_url"], row["primary_url"], landing]
    choices = list(dict.fromkeys(u.strip() for u in urls if _https(u.strip())))
    opener = build_opener(ProxyHandler({}), _HTTPSRedirect())
    reason = "无可用 HTTPS 入口"
    for url in choices:
        try:
            reason = _download(opener, url, dest)
            if not reason:
                source = urlsplit(url)._replace(query="", fragment="").geturl()
                return f"待核对 {dest} · 入口 {source} · 未登记，请查首页、版本与许可"
        except HTTPError as exc:
            if exc.fp is not None:
                exc.close()
            reason = f"HTTP {exc.code}"
            if exc.code in (401, 403, 407, 429):
                break
        except FileExistsError:
            return f"已有同名文件，未覆盖。请核对 {dest}"
        except (OSError, HTTPException, ValueError) as exc:
            reason = type(exc).__name__
    entry = landing or (row["primary_url"] if row["primary_url"] in choices else next(iter(choices), ""))
    entry = urlsplit(entry)._replace(query="", fragment="").geturl() if entry else "按题名检索图书馆"
    return f"{paper_id} · {reason}。AI 转浏览器使用机构认证会话打开 {entry}，核对并下载全文到 {case / 'inbox'}"
