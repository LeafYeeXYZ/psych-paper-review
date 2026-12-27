"""在本机把封闭的 HTML 草稿排成可单独传阅的文件。"""
import base64
import io
import re
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from .issues import preflight
from .registry import TEMPLATES, catalog, sources

FONTS = "/* FONT_SUBSETS */"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.in_body = False
        self.anchors = set()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "link", "base", "iframe", "object", "form", "embed", "video", "audio"):
            raise ValueError(f"单文件不接受 {tag}")
        if tag == "body":
            self.in_body = True
        for k, v in attrs:
            v = (v or "").strip()
            if k.startswith("on") or k in ("srcset", "poster", "ping", "srcdoc", "action", "xlink:href"):
                raise ValueError(f"不支持属性 {k}")
            if k == "http-equiv" and v.lower() != "content-security-policy":
                raise ValueError("不允许自动跳转")
            if k == "id":
                self.anchors.add(v)
            if k == "href":
                if v.startswith("#"):
                    self.links.add(v[1:])
                elif tag != "a" or urlsplit(v).scheme not in ("https", "http") or not urlsplit(v).hostname:
                    raise ValueError("来源须为文内锚点或公开网页，不能依赖本地文件")
            if k == "src" and not (tag == "img" and re.fullmatch(
                    r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+", v)):
                raise ValueError("图片须内嵌或使用行内 SVG")

    def handle_data(self, data):
        if self.in_body:
            self.text.append(data)

    def handle_comment(self, data):
        raise ValueError("删除草稿注释后再生成")


def check(html):
    # 对本地撰写的报告做静态依赖检查。仍需复核正文、隐藏内容及发布权限。
    if html.count(FONTS) != 1 or "default-src 'none'" not in html:
        raise ValueError("从 templates/public.html 复制新的草稿，保留 CSP 和字体插槽")
    if re.search(r"@import|url\s*\(|/Users/|file://|private/(?:cases|library)/", html, re.I):
        raise ValueError("草稿含外部资源引用或内部路径")
    page = Page()
    page.feed(html)
    page.close()
    if not page.text or page.links - page.anchors:
        raise ValueError("缺正文或文内链接失效")
    return set(" ".join("".join(page.text).split())) | {" "}


def font_css(chars, fonts):
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
        import brotli  # noqa: F401
    except ImportError as exc:
        raise ValueError("单文件排版需要 fonttools 与 brotli") from exc

    for weight, style in ((400, "Regular"), (700, "Bold")):
        path = fonts / f"MapleMono-NF-CN-{style}.ttf"
        with TTFont(path, recalcTimestamp=False) as font:
            if font["name"].getDebugName(1) != "Maple Mono NF CN":
                raise ValueError("请检查 Maple Mono NF CN 字体版本")
            missing = chars - set(map(chr, font.getBestCmap()))
            if missing:
                raise ValueError(f"本地字体缺字 {''.join(sorted(missing))}")
            options = subset.Options()
            options.drop_tables = [*options.drop_tables, "meta"]
            options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 9, 11, 13, 14]
            options.layout_features = []
            sub = subset.Subsetter(options=options)
            sub.populate(text="".join(sorted(chars)))
            sub.subset(font)
            for field, value in {1: "Report Text", 3: f"ReportText-{style}",
                                 4: f"Report Text {style}", 6: f"ReportText-{style}"}.items():
                font["name"].setName(value, field, 3, 1, 1033)
            font.flavor = "woff2"
            buf = io.BytesIO()
            font.save(buf)
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
        yield (f'@font-face{{font-family:"Maple Mono NF CN";font-weight:{weight};'
               f'src:url(data:font/woff2;base64,{encoded}) format("woff2")}}')


def build(draft, output, fonts=None):
    html = draft.read_text(encoding="utf-8")
    # 打印页码由 CSS 生成，不一定出现在正文里。
    chars = check(html) | set("0123456789")
    css = "\n".join(font_css(chars, fonts or Path.home() / "Library/Fonts"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "report.html"
        staged.write_text(html.replace(FONTS, css), encoding="utf-8")
        staged.replace(output)
    return output


def render(case, keys):
    if not keys:
        raise ValueError("列出正文涉及的复核记录编号")
    files = sources(case, catalog(case))
    for key in keys:
        preflight(case, key, files)
    path = case / "reports"
    return build(path / "internal/report.html", path / "public/report.html")


def demo():
    return build(TEMPLATES / "public.html", Path("examples/public-demo.html"))
