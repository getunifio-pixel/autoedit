#!/usr/bin/env python3
"""autoedit - add images, b-roll clips, people cutouts and date captions to a recording.

Commands:
  autoedit transcribe <recording> [--script script.txt]   (step 1 only)
  autoedit plan <recording> [--script script.txt]         (steps 1 to 3)
  autoedit render                                         (step 4: full video from shotlist.json)
  autoedit preview                                        (step 4: first 60 seconds only)
  autoedit fcp                                            (step 5: Final Cut Pro project from shotlist.json)
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))

from common import AutoEditError  # noqa: E402


def build_parser():
    p = argparse.ArgumentParser(
        prog="autoedit",
        description="Add images, b-roll, people cutouts and date captions to a recording of you reading a script.",
    )
    sub = p.add_subparsers(dest="command", metavar="command")

    t = sub.add_parser("transcribe", help="write transcript.json from a recording (step 1)")
    t.add_argument("recording", help="your recording: mp4, mov, m4a, wav or mp3")
    t.add_argument("--script", help="the script you read (script.txt), to fix names and spellings")
    t.add_argument("--fresh", action="store_true", help="transcribe again even if transcript.json exists")

    pl = sub.add_parser("plan", help="transcribe, plan the visuals, and download assets (steps 1 to 3)")
    pl.add_argument("recording", help="your recording: mp4, mov, m4a, wav or mp3")
    pl.add_argument("--script", help="the script you read (script.txt), to fix names and spellings")
    pl.add_argument("--fresh", action="store_true", help="transcribe again even if transcript.json exists")

    sub.add_parser("render", help="build the final video from the current shotlist.json (step 4)")
    sub.add_parser("preview", help="build only the first 60 seconds, to check quickly (step 4)")
    sub.add_parser("fcp", help="write a Final Cut Pro project (final.fcpxml) from shotlist.json (step 5)")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0

    try:
        if args.command == "transcribe":
            from transcribe import run_transcribe_command
            run_transcribe_command(args.recording, args.script, args.fresh)
        elif args.command == "plan":
            from plan import run_plan_command
            run_plan_command(args.recording, args.script, args.fresh)
        elif args.command == "render":
            from render import run_render_command
            run_render_command(preview=False)
        elif args.command == "preview":
            from render import run_render_command
            run_render_command(preview=True)
        elif args.command == "fcp":
            from fcpxml import run_fcp_command
            run_fcp_command()
    except AutoEditError as e:
        print()
        print("ERROR: " + str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped by you.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
