import base64
import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from review import issues, registry, report


class SingleFile(unittest.TestCase):
    template = registry.TEMPLATES / "public.html"

    def test_public_copy(self):
        source = self.template.read_text(encoding="utf-8")
        self.assertIn("分", report.check(source))
        rendered = Path("examples/public-demo.html").read_text(encoding="utf-8")
        css = re.search(r"@font-face\{[^}]+\}\n@font-face\{[^}]+\}", rendered)
        self.assertIsNotNone(css)
        self.assertEqual(rendered[:css.start()] + report.FONTS + rendered[css.end():], source)
        self.assertEqual(rendered.count("data:font/woff2;base64,"), 2)
        self.assertNotIn("scores.csv", rendered)
        self.assertNotIn(report.FONTS, rendered)

    def test_demo_reader_navigation(self):
        source = self.template.read_text(encoding="utf-8")
        body = source.split("<main>")[1].split("</main>")[0]
        cover, rest = body.split('<nav ', 1)
        toc, findings = rest.split('</nav>', 1)
        self.assertEqual(re.findall(r"<h2>(.*?)</h2>", cover), ["学者简介", "覆盖范围", "结果简述"])
        self.assertIn(re.search(r"<title>(.*?)</title>", source)[1], cover)
        self.assertIn('id="contents"', toc)
        sections = re.findall(r'<section [^>]*id="([^"]+)">(.*?)</section>', findings, re.S)
        self.assertTrue(sections)
        self.assertEqual(len(sections), toc.count('class="folio"'))
        for i, (anchor, section) in enumerate(sections, 1):
            heading = re.search(r'<a href="#contents"[^>]*>(\d+)</a> <span>(.*?)</span>', section)
            self.assertEqual(int(heading[1]), i)
            self.assertIn(f'href="#{anchor}"><b>{heading[1]}</b><span>{heading[2]}</span>'
                          f'<span class="folio">{i + 2}</span>', toc)
            self.assertRegex(section.split("</header>")[0], r'class="paper">.*<strong>示例甲</strong>')
        self.assertIn('<figcaption><b>图 1 ', findings)
        self.assertIn('<caption>表 1 ', findings)
        self.assertNotIn('<hr', body)

    def test_no_sidecars_or_private_links(self):
        source = self.template.read_text(encoding="utf-8")
        for added in ['<a href="input.csv">表</a>', '<a href="#missing">图</a>',
                      '<img src="https://example.org/img.png">', '<link href="x.css">',
                      '<script src="local.js"></script>', '<!-- 内部信息 -->',
                      '<p>private/cases/SYN/</p>', '<style>@import "local.css"</style>']:
            with self.subTest(added=added), self.assertRaises(ValueError):
                report.check(source.replace("</main>", added + "</main>"))
        report.check(source.replace("</main>", '<a href="#t">见表</a><p id="t">表</p></main>'))

    @unittest.skipUnless((Path.home() / "Library/Fonts/MapleMono-NF-CN-Regular.ttf").is_file()
                         and importlib.util.find_spec("fontTools") and importlib.util.find_spec("brotli"),
                         "本机未安装排版依赖")
    def test_export(self):
        from fontTools.ttLib import TTFont
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        case = registry.create("DEMO")
        with (case / "catalog.csv").open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, registry.CATALOG).writerow(
                dict(paper_id="P", title="合成", identity="verified", basis="合成数据"))
        pdf = case / "inbox/test.pdf"
        pdf.write_bytes(b"%PDF-1.4\nsynthetic example\n%%EOF")
        with patch.object(Path, "home", return_value=Path.cwd()):
            source_id = registry.register(case, "P", pdf, "article", "VoR", "test", "机构订阅，仅供内部阅览")
        file = issues.new_issue(case, "I") / "record.json"
        draft = case / "reports/internal/report.html"
        draft.write_bytes(self.template.read_bytes())
        with self.assertRaises(ValueError):
            report.render(case, ["I"])
        self.assertEqual(list((case / "reports/public").iterdir()), [])
        obj = json.loads(file.read_text())
        obj.update({k: "synthetic" for k, v in obj.items() if v == ""})
        obj.update(state="reproduced", public_materials="评论已发表论文，署名引用表中相关行",
                   evidence=[dict(source_id=source_id, locator="p1", observation="n=9")])
        obj["history"].append(dict(at=registry.now(), event="reproduced"))
        file.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError, "引用范围"):
            report.render(case, ["I"])
        obj["privacy_rights_checked"] = True
        file.write_text(json.dumps(obj))
        output = report.render(case, ["I"])
        self.assertEqual(list((case / "reports/public").iterdir()), [output])
        fonts = re.findall("font/woff2;base64,([A-Za-z0-9+/=]+)", output.read_text())
        self.assertEqual(len(fonts), 2)
        for font in fonts:
            with TTFont(io.BytesIO(base64.b64decode(font))) as f:
                self.assertIn("Maple Mono", f["name"].getDebugName(0))
                self.assertTrue(f["name"].getDebugName(13))
                self.assertTrue(report.check(draft.read_text()) <= set(map(chr, f.getBestCmap())))
