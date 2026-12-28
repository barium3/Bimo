"""Bimo command line. Local asset paths and offline mode never download weights."""
import argparse
import json
from pathlib import Path

from . import Bimo, BimoError, Layout, Result, StyleSpace, __version__, explore
from .hub import download, resolve
from .render import sample, svg


def output_flags(p):
    p.add_argument("--svg", type=Path, help="output SVG path")
    p.add_argument("--replay", action="store_true", help="animate the exported SVG")
    p.add_argument("--json", type=Path, help="output raw trajectories")


def layout_flags(p):
    p.add_argument("--bounds", type=float, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    for key in ("font-size", "letter-spacing", "line-spacing", "padding"):
        p.add_argument("--" + key, type=float)
    p.add_argument("--direction", choices=("horizontal", "vertical", "vertical-lr"))
    p.add_argument("--align", choices=("start", "center", "end"))
    p.add_argument("--overflow", choices=("error", "shrink"))
    p.add_argument("--no-wrap", dest="wrap", action="store_false", default=None)
    p.add_argument("--record", type=Path, help="reusable JSON with vector and raw ink")
    p.add_argument("--placed", type=Path, help="export placed coordinates")
    output_flags(p)


def parser():
    cmd = argparse.ArgumentParser(prog="bimo", description=__doc__)
    cmd.add_argument("--version", action="version", version=f"Bimo {__version__}")
    cmd.add_argument("--assets", type=Path, help="local resource root (or set BIMO_HOME)")
    cmd.add_argument("--cache-dir", type=Path, help="Hugging Face cache root")
    cmd.add_argument("--offline", action="store_true", help="never contact the Hub")
    cmd.add_argument("--json-errors", action="store_true", help="report execution errors as JSON on stderr")
    actions = cmd.add_subparsers(required=True, dest="command")
    output_flags(actions.add_parser("example", help="draw a synthetic fixture without a model"))
    actions.add_parser("verify", help="verify installed resource manifests")
    fetch = actions.add_parser("download", help="cache and verify the frozen Bimo snapshot")
    fetch.add_argument("--repo-id", help="Hugging Face model ID")
    fetch.add_argument("--revision", help="SDK alias or exact Hub commit")
    fetch.add_argument("--force", action="store_true", help="refresh a damaged cache")
    move = actions.add_parser("explore", help="export a style coordinate without loading the model")
    move.add_argument("--seed", type=int, required=True)
    move.add_argument("--amount", type=float, required=True)
    move.add_argument("--style", type=Path, help="origin JSON (default uses the style pack)")
    move.add_argument("--out", type=Path, required=True)
    mix = actions.add_parser("mix", help="blend style files")
    mix.add_argument("points", nargs="+", type=Path)
    mix.add_argument("--weights", nargs="+", type=float)
    mix.add_argument("--out", type=Path, required=True)
    for operation in ("interpolate", "distance"):
        op = actions.add_parser(operation, help=f"{operation} between two style files")
        op.add_argument("a", type=Path)
        op.add_argument("b", type=Path)
        if operation == "interpolate":
            op.add_argument("--t", type=float, default=0.5)
            op.add_argument("--out", type=Path, required=True)
    write = actions.add_parser("write", help="generate native characters or component expressions")
    write.add_argument("text")
    write.add_argument("--style", type=Path, help="a 128-number JSON vector")
    write.add_argument("--save-style", type=Path)
    write.add_argument("--map-punctuation", action="store_true", default=None)
    write.add_argument("--continuous", action="store_true", default=None, help="keep page memory and predict placement")
    write.add_argument("--prefix", type=Path, help="saved record, or raw points/glyphs with an unfinished last glyph")
    write.add_argument("--complete-prefix", action="store_true", help="keep the last supplied glyph complete")
    layout_flags(write)
    layout = actions.add_parser("layout", help="reflow a saved record without loading a model")
    layout.add_argument("input", type=Path)
    layout_flags(layout)
    demo = actions.add_parser("demo", help="open the local-only interactive preview")
    demo.add_argument("--port", type=int, default=0)
    demo.add_argument("--no-browser", action="store_true")
    return cmd


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def main(argv=None):
    cmd = parser()
    args = cmd.parse_args(argv)
    try:
        options = dict(cache_dir=args.cache_dir, local_files_only=args.offline)
        if args.command == "download":
            if args.assets:
                raise BimoError("Use --cache-dir for downloads, not --assets.")
            downloaded = download(args.repo_id, revision=args.revision, force_download=args.force, **options)
            print(downloaded.root)
            return
        if args.command == "verify":
            print(json.dumps(resolve(args.assets, cache_dir=args.cache_dir, local_files_only=True).verify(), indent=2))
            return
        if args.command == "demo":
            from .web import serve
            serve(Bimo.load(args.assets, threads=1, **options), args.port, not args.no_browser)
            return
        space = StyleSpace()
        if args.command == "mix":
            points = [space.load(path) for path in args.points]
            space.save(space.mix(points, args.weights), args.out)
            return
        if args.command in ("distance", "interpolate"):
            a, b = space.load(args.a), space.load(args.b)
            if args.command == "distance":
                print(space.distance(a, b))
            else:
                space.save(space.interpolate(a, b, args.t), args.out)
            return
        spec = {k: v for k, v in vars(args).items() if k in Layout.__dataclass_fields__ and v is not None}
        if args.command == "layout":
            rows = Result.load(args.input)
            if spec:
                rows = rows.layout(**spec)
        elif args.command == "example":
            rows = sample()
        else:
            style = space.load(args.style) if args.style else "default"
            if args.command == "explore":
                if not args.style:
                    space = StyleSpace(resolve(args.assets, **options))
                space.save(explore(space.resolve(style), seed=args.seed, amount=args.amount), args.out)
                return
            prefix = None
            if args.prefix:
                try:
                    prefix = json.loads(args.prefix.read_text(encoding="utf-8-sig"))
                except (ValueError, RecursionError) as exc:
                    raise BimoError("前缀文件应为 JSON 笔迹", code="invalid_prefix") from exc
                if prefix is None:
                    raise BimoError("前缀文件不能为空", code="invalid_prefix")
            elif args.complete_prefix:
                raise BimoError("--complete-prefix 需要 --prefix", code="invalid_prefix")
            if isinstance(prefix, dict) and "schema_version" in prefix:
                prefix = Result.from_dict(prefix)
                if not args.style:
                    style = prefix.style
            pen = Bimo.load(args.assets, style=style, threads=1, **options)
            rows = pen.write(args.text, map_punctuation=args.map_punctuation, layout=spec or None,
                             continuous=args.continuous, prefix=prefix,
                             partial=False if args.complete_prefix else None,
                             style=style if args.style else None)
            if args.save_style:
                space.save(rows.style, args.save_style)
        if isinstance(rows, Result):
            if args.record:
                rows.to_json(args.record)
            if args.placed:
                save(args.placed, rows.placed)
        if args.svg:
            if isinstance(rows, Result):
                (rows.replay if args.replay else rows.to_svg)(args.svg)
            else:
                args.svg.write_text(svg(rows, replay=args.replay), encoding="utf-8")
        if args.json:
            save(args.json, rows)
        if not any(getattr(args, name, None) for name in ("svg", "json", "record", "placed")):
            print(json.dumps(rows.placed if spec or args.command == "layout" else rows,
                             ensure_ascii=False, allow_nan=False))
    except (ValueError, RuntimeError, OSError, OverflowError) as exc:
        if args.json_errors:
            err = exc if isinstance(exc, BimoError) else BimoError(str(exc), code="execution_error")
            cmd.exit(2, json.dumps(err.as_dict(), ensure_ascii=False) + "\n")
        cmd.error(str(exc))
