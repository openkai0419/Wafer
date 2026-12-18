import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "_wiki" / "tools"))

from wikitools.parts import WikiError  # noqa: E402
from wikitools.site import build  # noqa: E402


def run_build(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    out = (args.out or root / "site").resolve()
    try:
        site = build(root, out)
    except WikiError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(f"built {len(site.pages)} pages, {len(site.index)} index rows -> {out}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wafer wiki tools")
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="build the site from _wiki")
    build_parser.add_argument("--root", type=Path, default=ROOT / "_wiki")
    build_parser.add_argument("--out", type=Path)
    build_parser.set_defaults(run=run_build)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
