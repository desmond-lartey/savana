"""Command line of savana; also the bridge used by the QGIS plugin.

Every command prints one line ``SAVANA_RESULT: {json}`` at the end, so a
caller can read the result even when a step prints progress messages.

    savana catalogue                       # themes and steps (JSON)
    savana describe landchange.intensity   # method of one step
    savana session --workdir W --set aoi=projects/p/assets/park study_name=kogyae
    savana run landsystems.classify --workdir W --params '{"tag": "v6"}'
    savana tasks --workdir W               # Earth Engine task states
    savana auth --project my-project       # check / start Earth Engine sign-in
    savana chat --workdir W < turn.json    # one AI-assistant turn (JSON on stdin)

API keys are never passed on the command line: the assistant reads them from
the environment, as GeoAgent does.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from typing import Any

MARK = "SAVANA_RESULT: "


def _emit(obj: Any) -> None:
    sys.stdout.write("\n" + MARK + json.dumps(obj, default=str) + "\n")
    sys.stdout.flush()


def _parse_set(items: list[str]) -> dict[str, str]:
    out = {}
    for it in items or []:
        k, sep, v = it.partition("=")
        if not sep:
            raise SystemExit(f"--set expects key=value, got {it!r}")
        out[k.strip()] = v.strip()
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="savana", description="savana: savanna land systems and change.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalogue", help="themes and steps as JSON")
    d = sub.add_parser("describe", help="explain one step")
    d.add_argument("step")
    s = sub.add_parser("session", help="show or change the study settings")
    s.add_argument("--workdir", default=".")
    s.add_argument("--set", nargs="*", default=[])
    r = sub.add_parser("run", help="run one step")
    r.add_argument("step")
    r.add_argument("--workdir", default=".")
    r.add_argument("--params", default="{}", help="JSON object of parameters")
    t = sub.add_parser("tasks", help="Earth Engine task states of this study")
    t.add_argument("--workdir", default=".")
    a = sub.add_parser("auth", help="check Earth Engine access (and sign in if asked)")
    a.add_argument("--project", default="")
    a.add_argument("--authenticate", action="store_true")
    c = sub.add_parser("chat", help="one AI turn; JSON {message, history, provider, model, allow_run} on stdin")
    c.add_argument("--workdir", default=".")
    sub.add_parser("version")
    args = p.parse_args(argv)

    try:
        if args.cmd == "version":
            from . import __version__

            _emit({"version": __version__})
        elif args.cmd == "catalogue":
            from .themes import catalogue

            _emit({"themes": catalogue()})
        elif args.cmd == "describe":
            from .themes import describe

            text = describe(args.step)
            print(text)
            _emit({"text": text})
        elif args.cmd == "session":
            from .session import Session

            sess = Session.load(args.workdir)
            if args.set:
                sess.update(**_parse_set(args.set))
                sess.save()
            data = {k: v for k, v in sess.__dict__.items() if k != "results"}
            data["steps_run"] = list(sess.results)
            _emit(data)
        elif args.cmd == "run":
            from .session import Session, run_step

            sess = Session.load(args.workdir)
            res = run_step(args.step, sess, **json.loads(args.params or "{}"))
            print(res.message)
            _emit({"ok": True, "step": args.step, **res.to_dict()})
        elif args.cmd == "tasks":
            from . import ee_utils
            from .session import Session

            sess = Session.load(args.workdir)
            sess.ee()
            ids = [t["id"] for res in sess.results.values() for t in res.get("tasks", []) if t.get("id")]
            _emit({"tasks": ee_utils.task_status(ids)})
        elif args.cmd == "auth":
            from . import ee_init

            if args.authenticate:
                ee_init.authenticate()
            ee_init.initialize(project=args.project or None, force=True)
            import ee

            ee.Number(1).getInfo()
            _emit({"ok": True, "project": args.project})
        elif args.cmd == "chat":
            from .agent import chat_turn

            req = json.loads(sys.stdin.read() or "{}")
            out = chat_turn(args.workdir, req.get("message", ""), req.get("history"), req.get("provider"),
                            req.get("model"), bool(req.get("allow_run", False)))
            _emit(out)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        _emit({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
