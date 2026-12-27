import argparse
import csv

from . import issues, pairs, registry, report, scores


def main():
    parser = argparse.ArgumentParser(prog="python3 -m review", description="论文核查 · 仅 fetch 主动联网，不发布")
    commands = parser.add_subparsers(required=True, dest="command")
    for command, help_text in [
        ("init", "建立个案"),
        ("fetch", "单篇下载到 inbox，受限时给出浏览器入口"),
        ("status", "核验来源和校验和，刷新待获取清单"),
        ("add", "从个案 inbox 登记已核对匹配的材料"),
        ("match", "确认或排除材料与题录的对应关系，保留变更历史"),
        ("clean", "核验归档并预览 inbox 与下载目录中的重复副本"),
        ("issue", "建立单项复核记录"),
        ("preflight", "校验公开稿所依据的复核记录"),
        ("report", "核查记录并从内部草稿生成单文件 HTML"),
        ("demo", "从合成模板重建内嵌字体的示例"),
        ("scores", "核查等权整数得分的均值及样本标准差"),
        ("pairs", "逐对比较已整理的跨论文研究单元"),
    ]:
        p = commands.add_parser(command, help=help_text)
        if command == "demo":
            continue
        if command in ("scores", "pairs"):
            p.add_argument("csv")
            continue
        p.add_argument("case")
        if command == "report":
            p.add_argument("issues", nargs="+")
        if command == "fetch":
            p.add_argument("paper")
        if command == "clean":
            p.add_argument("--apply", action="store_true", help="删除核验一致的副本")
        if command in ("add", "match"):
            for opt in ("origin", "version", "rights"):
                p.add_argument("--" + opt, required=command == "add")
        if command == "match":
            p.add_argument("source")
            p.add_argument("decision", choices=("verified", "rejected"))
            p.add_argument("--reason", required=True)
        if command == "add":
            p.add_argument("paper")
            p.add_argument("path", help="仓库根目录起算的 inbox 文件路径")
            p.add_argument("--kind", choices=registry.KINDS, default="article")
            p.add_argument("--matched", action="store_true", required=True,
                           help="确认已核对文件与论文的对应关系")
        if command in ("issue", "preflight"):
            p.add_argument("issue")
    args = parser.parse_args()
    try:
        if args.command == "demo":
            return print(report.demo())
        if args.command == "scores":
            return scores.run(args.csv)
        if args.command == "pairs":
            return pairs.run(args.csv)
        case = registry.case_dir(args.case)
        if args.command == "init":
            registry.create(args.case)
        if not (case / "catalog.csv").is_file():
            raise ValueError("个案尚未建立")
        if args.command == "report":
            return print(report.render(case, args.issues))
        if args.command == "clean":
            copies = registry.clean(case, apply=args.apply)
            for path in copies:
                print(path)
            count = sum(p.is_relative_to(case / "inbox") for p in copies)
            return print(f"{'已清理' if args.apply else '可清理'} {len(copies)} 份 · "
                         f"inbox {count} · Downloads {len(copies) - count}")
        if args.command == "fetch":
            from . import acquire
            return print(acquire.fetch(case, args.paper))
        if args.command == "issue":
            return print(issues.new_issue(case, args.issue))
        if args.command == "preflight":
            return print(issues.preflight(case, args.issue))
        if args.command == "match":
            registry.match(case, args.source, args.decision, args.reason,
                           args.version, args.origin, args.rights)
        if args.command == "add":
            print(registry.register(case, args.paper, args.path, args.kind, args.version,
                                    args.origin, args.rights))
        print(case, registry.status(case))
    except (OSError, ValueError, TypeError, KeyError, csv.Error) as exc:
        parser.exit(1, f"检查未完成 · {exc}\n")


if __name__ == "__main__":
    main()
