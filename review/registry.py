"""个案独立登记，原件按内容归档。"""
import csv
import hashlib
import html
import json
import os
import re
import shutil
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote, urlsplit

CATALOG = ("paper_id year lang title authors journal doi primary_url oa_pdf_url source_db "
           "identity basis work_type publisher_pdf_url pmid pmcid openalex_id role_hint citation_hint").split()
TABLES = {
    "searches": "date source query filters hits export notes",
    "coverage": "paper_id unit method eligible checked skipped result run issue_ids notes",
    "studies": "paper_id study wave group denominator n site dates measures disclosure locator",
    "updates": "paper_id date checked_at notice relation decision",
}
KINDS = ("article", "supplement", "notice", "data", "code", "registration")
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


def check_id(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise ValueError(f"无效编号 {value!r}，使用英文字母、数字、连字符或下划线")
    return value


def case_dir(key):
    return Path("private/cases") / check_id(key)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not set(required) <= set(fields):
            raise ValueError(f"{path} 表头重复或缺列 {sorted(set(required) - set(fields))}")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError(f"{path} 行列错位")
        return rows


def write_csv(path, fields, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fields)
        writer.writeheader()
        writer.writerows(rows)


def save_json(path, obj, replace=False):
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "record"
        staged.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if replace:
            staged.replace(path)
        else:
            os.link(staged, path)


def filled(x):
    return isinstance(x, str) and x.strip().lower() not in (
        "", "todo", "tbd", "pending", "unknown", "待填", "待核", "未知")


def snapshot(paper):
    return {k: normalize_doi(paper[k]) if k == "doi" else paper[k].strip()
            for k in ("title", "year", "journal", "authors", "doi")}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def local(path, parent=Path(".")):
    path = path.resolve()
    if not path.is_relative_to(parent.resolve()) or not path.is_relative_to(Path.cwd()):
        raise ValueError("路径越出允许目录")
    return path.relative_to(Path.cwd())


def normalize_doi(value):
    doi = re.sub(r"^(?:https?://(?:dx[.])?doi[.]org/|doi:\s*)", "", value.strip(), flags=re.I)
    if doi and not re.fullmatch(r"10[.][0-9]{4,9}/\S+", doi):
        raise ValueError(f"需核对 DOI {doi}")
    return doi.lower()


def validate_catalog(rows):
    papers = {}
    dois = {}
    for row in rows:
        key = check_id(row["paper_id"])
        if key in papers or not row["title"].strip():
            raise ValueError(f"{key} 编号重复或缺少标题")
        if row["identity"] not in ("pending", "verified", "excluded"):
            raise ValueError(f"{key} 身份状态错误")
        if row["identity"] != "pending" and not filled(row["basis"]):
            raise ValueError(f"{key} 缺少身份核对依据")
        doi = normalize_doi(row["doi"])
        if doi and doi in dois:
            raise ValueError(f"{key} 与 {dois[doi]} DOI 重复，核实版本后合并题录")
        if doi:
            dois[doi] = key
        papers[key] = row
    return papers


def catalog(case):
    return validate_catalog(read_csv(case / "catalog.csv", CATALOG))


def check_file(path, kind):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"文件缺失或为空 {path}")
    if kind == "article" or path.suffix.lower() == ".pdf":
        with path.open("rb") as f:
            if not f.read(1024).lstrip().startswith(b"%PDF-"):
                raise ValueError(f"非 PDF 文件头 {path}")


def create(key):
    case = case_dir(key)
    if case.exists():
        raise ValueError(f"不会覆盖已有个案 {case}")
    case.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=case.parent) as tmp:
        work = Path(tmp) / "case"
        for folder in ("inbox", "sources", "runs", "issues", "reports/internal", "reports/public"):
            (work / folder).mkdir(parents=True)
        shutil.copyfile(TEMPLATES / "scope.md", work / "scope.md")
        for name, fields in TABLES.items():
            write_csv(work / (name + ".csv"), fields.split(), [])
        write_csv(work / "catalog.csv", CATALOG, [])
        work.rename(case)
    return case


def register(case, paper, path, kind, version, origin, rights):
    papers = catalog(case)
    if paper not in papers:
        raise ValueError("请先将论文登记到 catalog.csv")
    if kind not in KINDS or not all(x.strip() for x in (origin, version, rights)):
        raise ValueError("材料类型、版本、来源或许可信息无效")
    if Path(path).is_symlink() or (case / "inbox").is_symlink():
        raise ValueError("请将实际文件放入 inbox，勿使用符号链接")
    path = local(Path(path), case / "inbox")
    check_file(path, kind)
    sha = digest(path)
    source_id = f"{paper}-{kind}-{sha[:16]}"
    dest = case / "sources" / (source_id + ".json")
    if dest.exists():
        raise ValueError(f"已有相同材料 {source_id}，请核对登记信息")
    reject_duplicate(paper, kind, sha, sources(case, papers))
    target = library_path(sha, ".pdf" if kind == "article" else path.suffix)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with TemporaryDirectory(dir=target.parent) as tmp:
            staged = Path(tmp) / "copy"
            shutil.copyfile(path, staged)
            if digest(staged) != sha:
                raise ValueError("复制时文件发生变化，已停止")
            os.link(staged, target)
    if digest(target) != sha:
        raise ValueError("归档文件内容不符，请保留现场并检查")
    save_json(dest, dict(source_id=source_id, paper_id=paper, kind=kind, path=str(target),
                         sha256=sha, version=version, origin=origin, rights=rights,
                         registered_at=now(), match="verified", matched_to=snapshot(papers[paper])))
    _after_archive(case, sha, target)
    return source_id


def library_path(sha, ext):
    ext = ext.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,12}", ext):
        ext = ".bin"
    return Path("private/library") / sha[:2] / (sha + ext)


def reject_duplicate(paper, kind, sha, existing):
    for s in existing.values():
        if (kind == s["kind"] == "article" and sha == s["sha256"]
                and paper != s["paper_id"] and s["match"] == "verified"):
            raise ValueError(f"同一全文已核对为 {s['paper_id']}，请排查重复题录或错误匹配")


def match(case, key, decision, reason, version=None, origin=None, rights=None):
    papers = catalog(case)
    records = sources(case, papers)
    item = records[key]
    if not filled(reason) or decision not in ("verified", "rejected"):
        raise ValueError("请填写匹配决定及具体依据")
    if decision == "verified":
        reject_duplicate(item["paper_id"], item["kind"], item["sha256"], records)
        if not all(filled(x) for x in (version, origin, rights)):
            raise ValueError("核实材料时需同时提供版本、来源与使用权限")
    path = case / "sources" / (key + ".json")
    original = json.loads(path.read_text(encoding="utf-8"))
    previous = original.pop("history", [])
    previous.append({**original, "changed_at": now(), "reason": reason})
    item.update(history=previous, match=decision, matched_to=None)
    if decision == "verified":
        item.update(version=version, origin=origin, rights=rights,
                    matched_to=snapshot(papers[item["paper_id"]]))
    save_json(path, item, replace=True)
    if decision == "verified":
        _after_archive(case, item["sha256"], Path(item["path"]))


def sources(case, papers):
    records = {}
    for file in sorted((case / "sources").glob("*.json")):
        s = json.loads(file.read_text(encoding="utf-8"))
        key = s["source_id"]
        path = local(Path(s["path"]))
        if (s["paper_id"] not in papers or key != file.stem or s["kind"] not in KINDS
                or path != library_path(s["sha256"], path.suffix)
                or key != f"{s['paper_id']}-{s['kind']}-{s['sha256'][:16]}"
                or s["match"] not in ("pending", "verified", "rejected")):
            raise ValueError(f"来源记录不一致 {file}")
        check_file(path, s["kind"])
        if digest(path) != s["sha256"]:
            raise ValueError(f"文件已变更 {path}，请另存新版本并保留原记录")
        if s["match"] == "verified":
            if s.get("matched_to") != snapshot(papers[s["paper_id"]]):
                s["match"] = "pending"
            else:
                reject_duplicate(s["paper_id"], s["kind"], s["sha256"], records)
        records[key] = s
    return records


def _skip_copy(name):
    return name.startswith(".") or name.lower().endswith((".part", ".crdownload", ".download", ".tmp"))


def _clean_copies(case, archives, apply):
    if not archives:
        return []
    sizes = {p.stat().st_size for p in archives.values()}
    copies, errors = [], []
    inbox = case / "inbox"
    for root in (inbox, Path.home() / "Downloads"):
        try:
            if not stat.S_ISDIR(root.lstat().st_mode) or root.resolve() != root.absolute():
                raise OSError(f"清理目录不是普通目录或经过符号链接 {root}")
        except FileNotFoundError:
            continue
        except OSError as exc:
            errors.append(exc)
            continue
        for folder, dirs, names in os.walk(root, onerror=errors.append):
            dirs[:] = [d for d in dirs if root == inbox and not _skip_copy(d)]
            for name in sorted(names):
                if _skip_copy(name):
                    continue
                path = Path(folder) / name
                try:
                    before = path.lstat()
                    if not stat.S_ISREG(before.st_mode) or before.st_size not in sizes:
                        continue
                    sha = digest(path)
                    archive = archives.get(sha)
                    if archive is None:
                        continue
                    if apply:
                        if (archive.resolve() != archive.absolute() or archive.samefile(path)
                                or digest(archive) != sha):
                            raise OSError(f"归档异常，保留副本 {path}")
                        after = path.lstat()
                        if (not os.path.samestat(before, after) or before.st_size != after.st_size
                                or before.st_mtime_ns != after.st_mtime_ns
                                or before.st_ctime_ns != after.st_ctime_ns):
                            raise OSError(f"比对时文件变化，保留副本 {path}")
                        path.unlink()
                    copies.append(path)
                except OSError as exc:
                    errors.append(exc)
    if errors:
        raise OSError("清理未完成 · " + " · ".join(map(str, errors)))
    return copies


def _after_archive(case, sha, target):
    try:
        _clean_copies(case, {sha: target}, apply=True)
    except OSError as exc:
        print(f"材料已登记，{exc}。重试 python3 -m review clean {case.name} --apply", file=sys.stderr)


def clean(case, apply=False):
    records = sources(case, catalog(case))
    archives = {r["sha256"]: Path(r["path"]) for r in records.values() if r["match"] == "verified"}
    return _clean_copies(case, archives, apply)


def link(name, url):
    if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).netloc:
        return ""
    return f"[{name}]({quote(url, safe=':/?&=%+.,_~-')})"


def label(row):
    text = " ".join((row["year"] + " · " + row["title"]).split())
    return html.escape(text).replace("[", "&#91;")


def status(case):
    papers = catalog(case)
    files = sources(case, papers)
    have = {s["paper_id"] for s in files.values() if s["kind"] == "article" and s["match"] != "rejected"}
    pending = [s for s in files.values() if s["match"] == "pending"]
    todo = [r for k, r in papers.items() if k not in have and r["identity"] != "excluded"]
    count = sum(r["identity"] == "verified" for r in papers.values())
    abstracts = [r for r in todo if r["work_type"] == "abstract"]
    full = [r for r in todo if r["work_type"] != "abstract"]
    summary = (f"题录 {len(papers)} · 身份已核 {count} · 有 PDF {len(have)} · "
               f"待找全文 {len(full)} · 待查摘要 {len(abstracts)} · "
               f"待核对材料 {len(pending)} · 文件校验通过 {len(files)}")
    lines = ["# 全文获取清单", "", "下载后放入 [inbox](inbox/)，可保留原文件名。", ""]
    for heading, group in (("待下载全文", full), ("另查会议摘要，未必有全文", abstracts)):
        if not group:
            continue
        lines.extend([f"## {heading}（{len(group)}）", ""])
        for i, row in enumerate(group, 1):
            doi = normalize_doi(row["doi"])
            url = "https://doi.org/" + doi if doi else row["primary_url"]
            refs = [link("出版社 PDF", row["publisher_pdf_url"]), link("原文", url)]
            if row["oa_pdf_url"] not in (url, row["publisher_pdf_url"]):
                refs.append(link("OA 候选", row["oa_pdf_url"]))
            entry = " · ".join(filter(None, refs)) or "待检索"
            lines.append(f"{i}. {row['paper_id']} · {entry}  \n   {label(row)}")
        lines.append("")
    lines.extend(["## 材料登记", "", summary, ""])
    if pending:
        lines.extend(["<details><summary>待核对的原件与版本</summary>", ""])
    for s in pending:
        path = quote(os.path.relpath(s["path"], case))
        lines.append(f"- {label(papers[s['paper_id']])}  \n"
                     f"  [原件]({path}) · [登记](sources/{s['source_id']}.json) · `{s['source_id']}`")
    if pending:
        lines.extend(["", "</details>"])
    (case / "queue.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary
