"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import apj, romfs
from .applier import apply_params, check_values, risk
from .builder import build
from .diffing import compare_expected, compute_diff
from .errors import ToolError
from .exclude import Excluder, load_rules
from .params import ABS_TOL, FORBIDDEN, REL_TOL, format_value, load_file, write_file


def _val(value: float | None) -> str:
  return "none" if value is None else format_value(value)


def _say(text: str = "") -> None:
  print(text, flush=True)


NO_AREA = """\
The firmware has no area for embedded parameters (PARMDEF): build will not work with it.
Official ArduPilot builds 4.5 and newer usually lack it. Options:
  - build the firmware at https://custom.ardupilot.org with the option
    "Enable apj_tool parameter area" (FORCE_APJ_DEFAULT_PARAMETERS=1);
  - keep the firmware as is and transfer parameters with the apply command."""


def cmd_inspect(args: argparse.Namespace) -> int:
  fw = apj.load_firmware(args.apj)
  meta = fw.meta
  _say(f"File:            {fw.path}")
  _say(f"board_id:        {meta['board_id']}")
  _say(f"Board:           {meta.get('summary', 'not specified')}")
  _say(f"Version:         {', '.join(fw.versions) or 'not found in the image'}")
  _say(f"Commit:          {meta.get('git_identity', 'not specified')}")
  _say(f"Image size:      {len(fw.image)} bytes")
  if meta.get("extf_image_size"):
    _say(f"External flash:  {meta['extf_image_size']} bytes")
  if fw.signed:
    _say("Signature:       present")
    apj.require_unsigned(fw)
  _say("Signature:       none")
  if fw.descriptor is None:
    _say("Image CRC:       no descriptor, no check needed")
  else:
    _say(f"Image CRC:       {'OK' if fw.descriptor.crc_ok else 'MISMATCH'}")
  url = apj.apj_tool_url(fw)
  if url:
    _say(f"apj_tool.py of the same version: {url}")

  _say()
  embedded = apj.read_embedded(apj.load_apj_tool(args.apj_tool), fw.path)
  if embedded is None:
    _say(NO_AREA)
    _inspect_romfs(fw)
    return 0
  params = apj.parse_embedded(embedded.text)
  _say(
    f"Embedded parameters: {len(params.values)}, {embedded.used} of {embedded.max_len} bytes used"
  )
  for name, value in sorted(params.values.items()):
    flag = "  @READONLY" if name in params.read_only else ""
    _say(f"  {name} = {format_value(value)}{flag}")
  if params.ignored:
    _say("Lines the firmware will not parse:")
    for line in params.ignored:
      _say(f"  {line!r}")
  _inspect_romfs(fw)
  return 0


def _inspect_romfs(fw: apj.Firmware) -> None:
  text = romfs.read_defaults(fw)
  if text is None:
    _say(f"\nDefaults file in ROMFS ({romfs.DEFAULTS_NAME}): not found")
    return
  params = apj.parse_embedded(text)
  _say(f"\nDefaults file in ROMFS ({romfs.DEFAULTS_NAME}): {len(params.values)} parameters")
  _say("  To save them to a file, use the extract command.")


def cmd_extract(args: argparse.Namespace) -> int:
  if Path(args.output).exists() and not args.force:
    raise ToolError(f"{args.output} already exists; choose another name or use --force")
  fw = apj.load_firmware(args.apj)
  # In the order the firmware loads them: later values override earlier ones.
  found: dict[str, apj.EmbeddedParams] = {}
  if args.source in ("all", "romfs"):
    text = romfs.read_defaults(fw)
    if text is not None:
      found[f"ROMFS ({romfs.DEFAULTS_NAME})"] = apj.parse_embedded(text)
  if args.source in ("all", "parmdef"):
    embedded = apj.read_embedded(apj.load_apj_tool(args.apj_tool), fw.path)
    if embedded is not None:
      found["PARMDEF area"] = apj.parse_embedded(embedded.text)

  values: dict[str, float] = {}
  read_only: set[str] = set()
  for source, params in found.items():
    _say(f"{source}: {len(params.values)} parameters")
    for line in params.ignored:
      _say(f"  line skipped, the firmware will not parse it: {line!r}")
    for name in sorted(values.keys() & params.values.keys()):
      if values[name] != params.values[name]:
        _say(f"  {name}: {_val(values[name])} -> {_val(params.values[name])}  [overrides ROMFS]")
    values.update(params.values)
    read_only = (read_only - params.values.keys()) | params.read_only
  if not values:
    _say("No embedded parameters found, no file created.")
    return 1

  comments = [f"Embedded defaults from {fw.path.name}, source: {', '.join(found)}"]
  if read_only:
    comments.append(f"@READONLY in the firmware: {', '.join(sorted(read_only))}")
    _say(f"Marked @READONLY: {', '.join(sorted(read_only))}")
  write_file(args.output, values, comments, force=args.force)
  _say(f"Parameters written: {len(values)}, file {args.output}")
  _say("These are only the defaults built into the file, not all parameters of a board.")
  return 0


def cmd_diff(args: argparse.Namespace) -> int:
  base, configured = load_file(args.base), load_file(args.configured)
  excluder = Excluder([]) if args.no_exclude else load_rules(args.exclude)
  result = compute_diff(base.values, configured.values, excluder, args.rel_tol, args.abs_tol)

  _say(f"Base:       {args.base} ({base.fmt}, {len(base.values)} parameters)")
  _say(f"Configured: {args.configured} ({configured.fmt}, {len(configured.values)} parameters)")
  _say(f"\nChanged: {len(result.changed)}")
  for name, (old, new) in result.changed.items():
    _say(f"  {name}: {_val(old)} -> {_val(new)}")
  _say(f"\nOnly in configured (included in the diff): {len(result.only_configured)}")
  for name, value in result.only_configured.items():
    _say(f"  {name} = {_val(value)}")
  _say(f"\nOnly in base (not included in the diff): {len(result.only_base)}")
  for name, value in result.only_base.items():
    _say(f"  {name} = {_val(value)}")
  _say(f"\nExcluded by rules: {len(result.excluded)}")
  for name, (old, new, reason) in result.excluded.items():
    _say(f"  {name}: {_val(old)} -> {_val(new)}  [{reason}]")

  values = result.to_apply()
  if not values:
    _say("\nNo differences to transfer, no file created.")
    return 0
  forbidden = FORBIDDEN & values.keys()
  if forbidden:
    raise ToolError(f"These parameters must not be transferred: {', '.join(sorted(forbidden))}")
  write_file(
    args.output,
    values,
    [f"Difference {args.base} -> {args.configured}"],
    force=args.force,
  )
  _say(f"\nParameters written: {len(values)}, file {args.output}")
  return 0


def _progress(done: int, total: int) -> None:
  if done % 50 == 0 or done == total:
    print(f"\r  read {done} of {total}", end="", file=sys.stderr, flush=True)
    if done == total:
      print(file=sys.stderr)


def _connect(args: argparse.Namespace, writable: bool, timeout: float = 15.0):
  # Imported here so that commands without a board work without pymavlink.
  try:
    from .mav import ParamLink, open_connection
  except ImportError as exc:
    raise ToolError(f"Missing dependency: {exc.name}") from None
  link = ParamLink(
    open_connection(args.port, args.baud),
    writable=writable,
    sysid=args.sysid,
    progress=_progress,
  )
  try:
    link.wait_vehicle(timeout)
  except BaseException:
    link.close()
    raise
  return link


def _dump_comments(link) -> list[str]:
  now = datetime.now().astimezone().isoformat(timespec="seconds")
  return [f"Taken {now}, sysid {link.sysid}, {link.vehicle_name}"]


def cmd_dump(args: argparse.Namespace) -> int:
  if Path(args.output).exists() and not args.force:
    raise ToolError(f"{args.output} already exists; choose another name or use --force")
  link = _connect(args, writable=False)
  try:
    _say(f"Autopilot: sysid {link.sysid}, {link.vehicle_name}")
    values = link.fetch_all()
    write_file(args.output, values, _dump_comments(link), force=args.force)
  finally:
    link.close()
  _say(f"All parameters received: {len(values)}, file {args.output}")
  return 0


def _warn_board_specific(values: dict[str, float]) -> None:
  """List board-specific data in the diff; it may have been kept on purpose."""
  rules = load_rules()
  found = {n: r for n in sorted(values) if (r := rules.reason(n))}
  if found:
    _say(f"WARNING: the file contains board-specific data ({len(found)}):")
    for name, reason in found.items():
      _say(f"  {name} = {_val(values[name])}  [{reason}]")


FLASH_STEPS = """\
Next steps are manual (this tool does not flash the board or reset parameters):
  1. Make a backup: python -m pixparam dump --port PORT -o output/backup.param
  2. Remove the propellers and flash the file with Mission Planner (Load custom firmware)
     or QGroundControl.
  3. Values already saved on the board override embedded ones. For the embedded ones to take effect,
     reset the parameters in the ground station and reboot the board. The reset erases calibrations:
     the sensors and the RC transmitter must be calibrated again.
  4. Check the result: take a dump and compare it with the verify command."""


def cmd_build(args: argparse.Namespace) -> int:
  diff = load_file(args.diff)
  _warn_board_specific(diff.values)
  result = build(
    Path(args.apj),
    diff.values,
    Path(args.output),
    apj.load_apj_tool(args.apj_tool),
    Path.cwd() / "output",
    force=args.force,
    allow_bad_crc=args.allow_bad_crc,
  )
  _say(f"Embedded values replaced: {len(result.replaced)}")
  for name, (old, new) in result.replaced.items():
    _say(f"  {name}: {_val(old)} -> {_val(new)}")
  _say(f"Added: {len(result.added)}")
  for name, value in result.added.items():
    _say(f"  {name} = {_val(value)}")
  locked = sorted(result.read_only & diff.values.keys())
  if locked:
    _say(f"@READONLY flag kept: {', '.join(locked)}")
  _say(f"{result.used} of {result.max_len} bytes used")
  if result.crc_updated:
    _say("Image CRC recalculated")
  _say(f"Done, the output was read back and verified: {args.output}\n")
  _say(FLASH_STEPS)
  return 0


def _report_mismatches(result) -> None:
  for name, (want, got) in result.mismatched.items():
    _say(f"  {name}: expected {_val(want)}, on the board {_val(got)}")
  for name, want in result.missing.items():
    _say(f"  {name}: expected {_val(want)}, parameter not present")


def cmd_verify(args: argparse.Namespace) -> int:
  expected, actual = load_file(args.expected).values, load_file(args.actual).values
  result = compare_expected(expected, actual, args.rel_tol, args.abs_tol)
  bad = len(result.mismatched) + len(result.missing)
  _say(f"Checked: {len(expected)}, mismatches: {bad}")
  _report_mismatches(result)
  if result.extra:
    _say(f"{args.actual} has {len(result.extra)} more parameters that are not in the expected file")
    if args.strict:
      for name, value in result.extra.items():
        _say(f"  {name} = {_val(value)}")
  return 1 if bad or (args.strict and result.extra) else 0


def _ask(prompt: str) -> str:
  try:
    return input(prompt).strip().lower()
  except EOFError:  # no input available: treat as refusal, not consent
    return "stop"


def cmd_apply(args: argparse.Namespace) -> int:
  desired = load_file(args.diff).values
  check_values(desired)
  link = _connect(args, writable=True)
  try:
    _say(f"Autopilot: sysid {link.sysid}, {link.vehicle_name}")
    if link.armed:
      raise ToolError("The vehicle is armed. Writing is not possible.")

    current = link.fetch_all()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = Path(args.backup_dir) / f"backup-{stamp}.param"
    write_file(backup, current, _dump_comments(link))
    _say(f"Backup: {backup} ({len(current)} parameters)\n")

    plan = compare_expected(desired, current)
    if not plan.mismatched and not plan.missing:
      _say("All values are already on the board, nothing to write.")
      return 0
    _say(f"Will be changed: {len(plan.mismatched)}")
    for name, (want, got) in plan.mismatched.items():
      why = risk(name)
      _say(f"  {name}: {_val(got)} -> {_val(want)}" + (f"  CAUTION: {why}" if why else ""))
    if plan.missing:
      _say(f"Not on the board yet: {len(plan.missing)} (may appear after a feature is enabled)")
      for name, want in plan.missing.items():
        why = risk(name)
        _say(f"  {name}: {_val(want)}" + (f"  CAUTION: {why}" if why else ""))
    _warn_board_specific(desired)

    _say("\nRemove the propellers: new settings may take effect immediately.")
    if _ask('Write to the board? Type "yes": ') != "yes":
      _say("Cancelled, nothing was written to the board.")
      return 1

    undo = None
    if plan.mismatched:
      # The full backup is unsuitable for undo: it holds internal parameters
      # and counters that the board changes by itself.
      undo = Path(args.backup_dir) / f"undo-{stamp}.param"
      write_file(undo, {n: got for n, (_, got) in plan.mismatched.items()})
      _say(f"Undo file: {undo}")

    def reboot():
      nonlocal link
      link.close()
      _say("\nReboot the board yourself: disconnect and reconnect power (USB and battery).")
      while True:
        if _ask('When the board has booted, press Enter (or type "stop"): ') == "stop":
          return None
        try:
          link = _connect(args, writable=True, timeout=30.0)
          return link
        except ToolError as exc:
          _say(f"Could not connect: {exc}")

    outcome = apply_params(link, desired, current, reboot, _say)
  finally:
    link.close()

  _say(f"\nWrites performed: {outcome.written}")
  if not outcome.ok:
    _say(f"Not everything was applied{': ' + outcome.stopped if outcome.stopped else ''}")
    _report_mismatches(outcome.result)
    if undo:
      _say(f"Restore the previous values: python -m pixparam apply {undo} --port {args.port}")
    return 1
  _say("All values were read back from the board and match.")
  _say(
    "Reboot the board once more and check that everything was saved:\n"
    f"  python -m pixparam dump --port {args.port} -o output/after.param\n"
    f"  python -m pixparam verify {args.diff} output/after.param"
  )
  return 0


def _tolerance(text: str) -> float:
  value = float(text)
  if not 0 <= value < 1:
    raise argparse.ArgumentTypeError("tolerance must be at least 0 and less than 1")
  return value


def _add_tolerances(p: argparse.ArgumentParser) -> None:
  p.add_argument("--rel-tol", type=_tolerance, default=REL_TOL, help="relative tolerance")
  p.add_argument("--abs-tol", type=_tolerance, default=ABS_TOL, help="absolute tolerance")


def _add_apj_tool(p: argparse.ArgumentParser) -> None:
  p.add_argument("--apj-tool", help="path to apj_tool.py from the matching ArduPilot version")


def _add_link(p: argparse.ArgumentParser) -> None:
  p.add_argument("--port", required=True, help="COM5, /dev/ttyACM0 or udpin:0.0.0.0:14550")
  p.add_argument("--baud", type=int, default=115200)
  p.add_argument("--sysid", type=int, help="vehicle ID, if there are several on the link")


def build_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(
    prog="pixparam", description="Transfer parameters of a Pixhawk running ArduPilot"
  )
  sub = parser.add_subparsers(dest="command", required=True)

  p = sub.add_parser("inspect", help="show firmware details and embedded parameters")
  p.add_argument("apj")
  _add_apj_tool(p)
  p.set_defaults(func=cmd_inspect)

  p = sub.add_parser("extract", help="save parameters embedded in the firmware to a file")
  p.add_argument("apj")
  p.add_argument("-o", "--output", required=True)
  p.add_argument(
    "--source",
    choices=("all", "romfs", "parmdef"),
    default="all",
    help="where to look (default: all, PARMDEF overrides ROMFS as in the firmware)",
  )
  p.add_argument("--force", action="store_true", help="overwrite an existing file")
  _add_apj_tool(p)
  p.set_defaults(func=cmd_extract)

  p = sub.add_parser("diff", help="find the difference between two parameter files")
  p.add_argument("base", help="parameters right after flashing and reset")
  p.add_argument("configured", help="parameters of the configured board")
  p.add_argument("-o", "--output", required=True)
  p.add_argument("--exclude", help="rules file (default: exclude.yaml)")
  p.add_argument("--no-exclude", action="store_true", help="do not apply exclusions")
  p.add_argument("--force", action="store_true", help="overwrite an existing file")
  _add_tolerances(p)
  p.set_defaults(func=cmd_diff)

  p = sub.add_parser("dump", help="download all parameters from the board (read-only)")
  _add_link(p)
  p.add_argument("-o", "--output", required=True)
  p.add_argument("--force", action="store_true", help="overwrite an existing file")
  p.set_defaults(func=cmd_dump)

  p = sub.add_parser("build", help="embed a diff into a copy of the firmware")
  p.add_argument("apj")
  p.add_argument("diff")
  p.add_argument("-o", "--output", required=True, help=".apj file inside output/")
  p.add_argument("--force", action="store_true", help="overwrite an existing file")
  p.add_argument("--allow-bad-crc", action="store_true", help="accept firmware with a wrong CRC")
  _add_apj_tool(p)
  p.set_defaults(func=cmd_build)

  p = sub.add_parser("verify", help="check parameters; exit code 1 on mismatches")
  p.add_argument("expected")
  p.add_argument("actual")
  p.add_argument("--strict", action="store_true", help="treat extra parameters as an error")
  _add_tolerances(p)
  p.set_defaults(func=cmd_verify)

  p = sub.add_parser("apply", help="write a diff to the board: backup, confirmation, verification")
  p.add_argument("diff")
  _add_link(p)
  p.add_argument("--backup-dir", default="output/backups")
  p.set_defaults(func=cmd_apply)
  return parser


def main(argv: list[str] | None = None) -> int:
  for stream in (sys.stdout, sys.stderr):
    # A Windows console may lack some characters: do not crash on them.
    if hasattr(stream, "reconfigure"):
      stream.reconfigure(errors="replace")
  args = build_parser().parse_args(argv)
  try:
    return args.func(args)
  except ToolError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    return 2
  except KeyboardInterrupt:
    print("\nInterrupted", file=sys.stderr)
    return 130
