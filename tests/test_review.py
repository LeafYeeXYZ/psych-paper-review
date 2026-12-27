import csv
import io
import itertools
import json
import os
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from review import issues, pairs, registry, scores


class Pairs(unittest.TestCase):
    def test_align_units(self):
        output, log = io.StringIO(), io.StringIO()
        pairs.run("examples/studies.csv", output, log)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual(len(rows), 8)
        self.assertIn("2 对可比较人数", log.getvalue())
        self.assertTrue(all(r["a_paper_id"] != r["b_paper_id"] for r in rows))
        self.assertEqual(sorted(r["cmp_n"] for r in rows),
                         ["different"] + ["not_aligned"] * 6 + ["same"])
        plans = [r for r in rows if r["b_denominator"] == "target"]
        self.assertEqual(len(plans), 4)
        self.assertTrue(all(r["cmp_site"] == "unknown" and r["cmp_n"] == "not_aligned"
                            for r in plans))

    def test_missing_not_equal(self):
        a = {k: "" for k in pairs.DIMENSIONS}
        self.assertEqual(set(pairs.compare(a, a).values()), {"unknown"})


class Scores(unittest.TestCase):
    def run_one(self, **kwargs):
        row = dict(n="9", low="1", high="5", items="1", mean="1.3", sd="0.9",
                   scheme="complete_equal", location="表1")
        return scores.check({**row, **kwargs})[0]

    def test_examples(self):
        rows = registry.read_csv(Path("examples/scores.csv"), scores.FIELDS)
        for row, wanted in zip(rows[:4], ["incompatible", "compatible", "compatible", "compatible"]):
            self.assertEqual(scores.check(row)[0], wanted)
        with self.assertRaises(ValueError):
            scores.check(rows[4])

    def test_precision(self):
        self.assertEqual(self.run_one(mean="1.30", sd=""), "incompatible")
        self.assertEqual(self.run_one(mean="1.3", sd=""), "compatible")
        self.assertEqual(self.run_one(n="4", mean="1.2", sd=""), "compatible")  # 1.25
        self.assertEqual(self.run_one(n="300", mean="3.0", sd="1.0"), "unresolved")
        self.assertEqual(self.run_one(n="300", mean="1.0", sd="4.0"), "incompatible")

    def test_known_distributions(self):
        for items in (1, 2):
            for n in range(2, 7):
                for totals in itertools.combinations_with_replacement(range(-items, items + 1), n):
                    values = [x / items for x in totals]
                    result = self.run_one(n=str(n), low="-1", high="1", items=str(items),
                                          mean=f"{mean(values):.2f}", sd=f"{stdev(values):.2f}")
                    self.assertEqual(result, "compatible", values)


class Case(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(directory.name)
        home = patch.object(Path, "home", return_value=Path.cwd())
        home.start()
        self.addCleanup(home.stop)
        self.downloads = Path.home() / "Downloads"
        self.downloads.mkdir()
        self.case = registry.create("SYN")
        with (self.case / "catalog.csv").open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, registry.CATALOG).writerows([
                dict(paper_id="P1", title="甲", work_type="article", identity="pending"),
                dict(paper_id="P2", title="乙", work_type="article", identity="pending",
                     publisher_pdf_url="https://journals.example/full.pdf")
            ])
        self.source = self.case / "inbox" / "first.pdf"
        self.content = b"%PDF-1.5\nsynthetic header"
        self.source.write_bytes(self.content)
        self.key = registry.register(self.case, "P1", self.source, "article", "VoR", "synthetic", "internal")

    def test_library(self):
        self.assertIn("待找全文 1", registry.status(self.case))
        queue = (self.case / "queue.md").read_text()
        self.assertIn("乙", queue)
        self.assertIn("https://journals.example/full.pdf", queue)
        papers = registry.catalog(self.case)
        self.assertEqual(papers["P1"]["identity"], "pending")
        files = registry.sources(self.case, papers)
        self.assertEqual(len(files), 1)
        stored = Path(next(iter(files.values()))["path"])
        self.assertTrue(stored.is_relative_to("private/library"))
        with self.assertRaises(ValueError):
            registry.create("SYN")
        self.source.write_bytes(b"%PDF-2.0")
        self.assertIn("文件校验通过 1", registry.status(self.case))
        stored.write_bytes(b"%PDF-2.0")
        with self.assertRaisesRegex(ValueError, "文件已变更"):
            registry.status(self.case)

    def test_abstract(self):
        with (self.case / "catalog.csv").open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, registry.CATALOG).writerow(
                dict(paper_id="P3", title="摘要", work_type="abstract", identity="pending"))
        self.assertIn("待找全文 1 · 待查摘要 1", registry.status(self.case))

    def test_validation(self):
        with self.assertRaises(ValueError):
            registry.create("../SYN")
        rows = list(registry.catalog(self.case).values())
        rows[0]["doi"] = "https://doi.org/10.9999/ABC"
        rows[1]["doi"] = "10.9999/abc"
        with self.assertRaisesRegex(ValueError, "DOI 重复"):
            registry.validate_catalog(rows)
        with self.assertRaises(ValueError):
            self.add(self.case / "catalog.csv")
        file = self.case / "inbox" / "login.pdf"
        file.write_text("<html>Access denied</html>")
        with self.assertRaises(ValueError):
            self.add(file)

    def add(self, file):
        return registry.register(self.case, "P2", file, "article", "VoR", "synthetic", "local only")

    def test_cleanup_on_add(self):
        self.assertFalse(self.source.exists())
        file = self.source.parent / "batch/paper.pdf"
        file.parent.mkdir()
        copy = self.downloads / "renamed.pdf"
        other = self.downloads / file.name
        other.write_bytes(b"%PDF-1.5\nother")
        retained = [self.downloads / name for name in
                    (".hidden", "a.part", "b.crdownload", "c.download", "d.tmp", "folder/a.pdf")]
        retained += [self.source.parent / "batch.download/partial.pdf",
                     self.case / "runs/input.pdf", registry.create("OTHER") / "inbox/input.pdf"]
        for path in [file, copy, *retained]:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"%PDF-1.5\npaper")
        link = self.downloads / "link.pdf"
        link.symlink_to(retained[-1].resolve())
        (self.source.parent / "linked").symlink_to(retained[-1].parent.resolve(), target_is_directory=True)
        self.add(file)
        self.assertFalse(file.exists())
        self.assertFalse(copy.exists())
        self.assertTrue(link.is_symlink())
        self.assertEqual(other.read_bytes(), b"%PDF-1.5\nother")
        self.assertTrue(all(p.is_file() for p in retained))

    def test_cleanup_preview_and_retry(self):
        copy = self.downloads / "again.pdf"
        for path in (copy, self.source):
            path.write_bytes(self.content)
        paths = {copy, self.source.resolve()}
        self.assertEqual({p.resolve() for p in registry.clean(self.case)}, paths)
        self.assertTrue(all(p.exists() for p in paths))
        self.assertEqual({p.resolve() for p in registry.clean(self.case, apply=True)}, paths)
        self.assertFalse(any(p.exists() for p in paths))
        self.assertEqual(registry.clean(self.case, apply=True), [])

    def test_cleanup_requires_valid_archive_and_match(self):
        self.source.write_bytes(self.content)
        catalog = self.case / "catalog.csv"
        catalog.write_text(catalog.read_text().replace("甲", "丙"))
        self.assertEqual(registry.clean(self.case, apply=True), [])
        self.assertTrue(self.source.exists())
        registry.match(self.case, self.key, "verified", "核对首页", "VoR", "test", "internal")
        self.assertFalse(self.source.exists())
        self.source.write_bytes(self.content)
        record = registry.sources(self.case, registry.catalog(self.case))[self.key]
        Path(record["path"]).write_bytes(b"%PDF-1.4\nchanged")
        with self.assertRaisesRegex(ValueError, "文件已变更"):
            registry.clean(self.case, apply=True)
        self.assertTrue(self.source.exists())

    def test_cleanup_failure_keeps_record(self):
        self.source.write_bytes(b"%PDF-1.4\nnext")
        with patch.object(registry, "save_json", side_effect=OSError), self.assertRaises(OSError):
            self.add(self.source)
        self.assertTrue(self.source.exists())
        with patch.object(Path, "unlink", side_effect=PermissionError), patch("sys.stderr", new=io.StringIO()) as log:
            key = self.add(self.source)
        self.assertTrue(log.getvalue())
        self.assertTrue(self.source.exists())
        self.assertIn(key, registry.sources(self.case, registry.catalog(self.case)))

    def test_match_and_reject(self):
        key = self.key
        with self.assertRaises(ValueError):
            registry.match(self.case, key, "verified", "核对首页", "VoR", "test", "unknown")
        registry.match(self.case, key, "verified", "核对首页", "VoR", "test", "internal")
        self.assertIn("待核对材料 0", registry.status(self.case))
        same = self.case / "inbox" / "copy.pdf"
        same.write_bytes(self.content)
        with self.assertRaisesRegex(ValueError, "同一全文"):
            self.add(same)
        registry.match(self.case, key, "rejected", "更正错误匹配")
        self.assertEqual(registry.clean(self.case, apply=True), [])
        self.assertTrue(same.exists())
        self.assertIn("待找全文 2", registry.status(self.case))
        self.add(same)
        self.assertIn("待找全文 1", registry.status(self.case))
        history = registry.sources(self.case, registry.catalog(self.case))[key]["history"]
        self.assertEqual([entry["match"] for entry in history], ["verified", "verified"])

    def test_date(self):
        self.assertFalse(issues.reproduced({"event": "reproduced", "at": "x"}))
        self.assertFalse(issues.reproduced({"event": "reproduced", "at": "2026-01-01"}))

    def test_issue_and_version_control(self):
        file = self.case / "inbox" / "paper.pdf"
        file.write_bytes(b"%PDF-1.4\nexample")
        key = self.add(file)
        file.write_bytes(b"%PDF-1.4\nexample")
        with self.assertRaisesRegex(ValueError, "已有相同材料"):
            self.add(file)
        file.write_bytes(b"%PDF-1.4\ncorrection")
        self.assertNotEqual(key, self.add(file))
        self.assertIn("待找全文 0", registry.status(self.case))
        record = issues.new_issue(self.case, "I01") / "record.json"
        with self.assertRaises(ValueError):
            issues.preflight(self.case, "I01")
        data = json.loads(record.read_text())
        data.update({k: "synthetic" for k, v in data.items() if v == ""})
        data.update(evidence=[dict(source_id=key, locator="p1", observation="x")],
                    state="reproduced", independent_check="separate derivation", privacy_rights_checked=True)
        data["history"].append(dict(at=registry.now(), event="reproduced"))
        record.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "身份未核实"):
            issues.preflight(self.case, "I01")
        rows = registry.catalog(self.case)
        rows["P2"].update(identity="verified", basis="synthetic")
        with (self.case / "catalog.csv").open("w") as f:
            writer = csv.DictWriter(f, registry.CATALOG)
            writer.writeheader()
            writer.writerows(rows.values())
        self.assertIn("未发布", issues.preflight(self.case, "I01"))
        data["independent_check"] = ""
        record.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "independent_check"):
            issues.preflight(self.case, "I01")
        file = self.case / "catalog.csv"
        file.write_text(file.read_text().replace("乙", "丙"))
        self.assertIn("待核对材料 2", registry.status(self.case))
        with self.assertRaisesRegex(ValueError, "尚未核对材料"):
            issues.preflight(self.case, "I01")
