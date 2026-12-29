# pixparam

Finds the difference between the parameters of a configured Pixhawk (ArduPilot) and the
defaults of its firmware, then applies it: writes it to a board (`apply`) or embeds it in
a copy of the firmware (`build`).

The tool **does not flash the board, reset its parameters, reboot it or send commands**
(arm included). Over MAVLink it sends only parameter requests and, in `apply`,
`PARAM_SET`.

Exception: the *Finish flashing* page of the desktop application resets the parameters and
reboots the board after you confirm it. The terminal commands never do this.

**Guides**

- [Copy one Pixhawk to another, step by step](docs/GUIDE.uk.md) (in Ukrainian)
- [Terminal commands on Windows](docs/WINDOWS.md)
- [Panel for your own PySide6 application](docs/QT_PLUGIN.md)

## Installation

Python 3.10 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest                 # no board needed
```

Port: `COM5` on Windows, `/dev/ttyACM0` on Linux, `/dev/cu.usbmodem*` on macOS.
On Linux you may need `sudo usermod -aG dialout $USER` and a new login.
Close Mission Planner and QGroundControl before `dump` and `apply`: only one program can
use the port at a time.

## Desktop application

```bash
pip install -r requirements.txt -r requirements-qt.txt
python -m pixparam_qt
```

| Page | What it does | Command |
|---|---|---|
| Read a board | reads the parameters of a board and saves them to a file | `dump` |
| Compare | compares two boards and lets you choose what to transfer | `diff` |
| Write to a board | shows the changes, writes them and reads them back | `apply` |
| Check | checks a board or a file against expected values | `verify` |
| Firmware file | details of an `.apj` and its embedded parameters | `inspect`, `extract` |
| Embed in firmware | embeds parameters in a copy of the firmware | `build` |
| Finish flashing | activates the embedded parameters after flashing | none |

To copy settings from one board to another, choose *Copy settings to another board* on
the start page: the application guides you through the steps. It keeps backups in
`~/pixparam-backups`.

## Terminal, step by step

Run the commands from the project folder and replace `COM5` with your port.

### 1. Inspect the firmware

```bash
python -m pixparam inspect input/firmware.apj
```

This prints `board_id`, the version, size, signature and embedded parameters. If the
firmware has no area for embedded parameters, `build` will not work, but `apply` will.

To save the embedded parameters to a file:

```bash
python -m pixparam extract input/firmware.apj -o output/embedded.param
```

The command looks in two places: the `defaults.parm` file in ROMFS and the PARMDEF area.
If both exist, PARMDEF wins for names found in both, as in the firmware itself. Choose a
single source with `--source romfs` or `--source parmdef`. These are only the embedded
values, not the full parameter list of a board; use `dump` for that.

### 2. Save the settings of the board

```bash
python -m pixparam dump --port COM5 -o output/configured.param
```

Keep this file safe: it also holds the calibrations, which a reset erases.

### 3. Take the base (manually)

An `.apj` can embed only individual overrides. Only the board itself knows the full list
of defaults. **Remove the propellers**, then:

1. Flash `input/firmware.apj` with Mission Planner (*Load custom firmware*) or
   QGroundControl.
2. Reset the parameters to defaults in the ground station and reboot the board.
3. Close the ground station and run:

```bash
python -m pixparam dump --port COM5 -o output/base.param
```

It is safer to do this on a spare board of the same model.

### 4. Find the difference

```bash
python -m pixparam diff output/base.param output/configured.param -o output/diff.param
```

Review the output, especially the list of excluded parameters.

- "Only in configured" is included in the diff. These are usually parameters that become
  visible after a feature is enabled.
- "Only in base" is not included: there is nothing to transfer.

### 5a. Write the difference to a board

```bash
python -m pixparam apply output/diff.param --port COM5
```

1. All current parameters are saved in `output/backups/`.
2. The changes are shown and you are asked to confirm.
3. Switches (`*_ENABLE`, `*_TYPE`) are written first, then the rest. Every value is read
   back.
4. If some parameters have not appeared yet, the tool asks **you** to turn the power off
   and on, then reconnects and continues.

To restore the previous values, run `apply` with `output/backups/undo-….param`. It holds
only the changed parameters. The full copy, `backup-….param`, is not suitable for `apply`
(it contains the internal `FORMAT_VERSION`); use it for reference and with `diff`.

### 5b. Or embed the difference in the firmware

```bash
python -m pixparam build input/firmware.apj output/diff.param -o output/custom.apj
```

Parameters that are already embedded are kept; for names found in both, the diff wins.
Flash `output/custom.apj` manually.

**Values saved on the board override embedded ones.** For the embedded values to take
effect the parameters must be reset, which erases calibrations. After the reset, calibrate
the accelerometer, compass and RC transmitter again.

### 6. Check the result

```bash
python -m pixparam dump --port COM5 -o output/after.param
python -m pixparam verify output/diff.param output/after.param
```

`--strict` also treats extra parameters in the board's file as an error.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success, no mismatches |
| 1 | `verify`: mismatches found; `apply`: cancelled or not everything applied; `extract`: no embedded parameters |
| 2 | error: no connection, bad file, signed firmware, bad arguments |
| 130 | interrupted with Ctrl+C |

`diff` returns 0 even when it finds differences.

## Exclusions

The rules are in `exclude.yaml`: a reason and regular expressions that must match the
whole name. That is why `INS_GYR_ID` is excluded and `INS_GYRO_FILTER` is not. To use your
own file: `diff --exclude FILE`; to disable exclusions: `diff --no-exclude`.

The airspeed sensor offset and ratio, device and CAN node IDs detected by the board, and
the `*_TOTAL` counters are excluded too. If you set `ARSPD_RATIO` by hand, remove it from
the rules.

`FORMAT_VERSION` and `SYSID_SW_MREV` are never transferred: writing `FORMAT_VERSION` can
trigger a full parameter reset.

## Embedded parameters and apj_tool.py

- Only ArduPilot's `apj_tool.py` reads and changes the parameter area. A copy is in
  `third_party/ardupilot/` (GPLv3). `inspect` prints a link to the file from the commit of
  your firmware; download it and pass it with `--apj-tool PATH`.
- **ROMFS.** Parameters can also be embedded as a `defaults.parm` file when the firmware
  is built. `inspect` and `extract` read it; `build` does not change it.
- **Not every firmware has the area.** Among the official Copter builds for Pixhawk1 it is
  present in 4.0.7, 4.3.8 and 4.4.4, and absent from 4.5.0, 4.5.7 and 4.7.3. For newer
  versions, build the firmware at <https://custom.ardupilot.org> with the option
  *Enable apj_tool parameter area*.
- **CRC.** Some firmware has a descriptor with a CRC of the image. `apj_tool.py` does not
  update it, and a bootloader that checks the firmware will not start such a file. So
  `build` recalculates the CRC the way the ArduPilot build system does. It is a checksum,
  not a signature.
- **Signed firmware** cannot be modified: `inspect` and `build` report it and stop.
  `extract` only reads the file, so it works.
- The firmware silently skips embedded parameters with names it does not know. `verify`
  reveals this after flashing.

## How numbers are compared

Values are converted to float32, as on the board. Integers are compared exactly,
fractions with a relative tolerance of 1e-6 and an absolute one of 1e-8 (`--rel-tol`,
`--abs-tol`). MAVLink sends integers as float32 too, so numbers above 16,777,216 may lose
their low digits.

## What has and has not been tested

Tested without a board:

- pytest suite with synthetic firmware and a board simulator that speaks real MAVLink,
  including over UDP;
- `inspect` and `build` on the official Copter 4.0.7, 4.3.8 and 4.4.4 for Pixhawk1;
- reading ROMFS on the official Copter 4.0.7, 4.5.7 and 4.6.3 for Pixhawk1 and 4.6.3 for
  CubeOrange, and `extract` on a 4.6.3 build with an embedded `defaults.parm`;
- exclusion rules on 6699 names from the official Copter, Plane and Rover lists;
- the desktop application with the same board simulator.

**Not tested on a real board:**

- `dump` and `apply` over USB or a serial port, including on Windows;
- reconnecting after the power is turned off;
- the parameter reset and reboot on the *Finish flashing* page;
- booting a board with firmware made by `build`;
- CRC recalculation on real firmware with a descriptor: the algorithm was checked against
  the ArduPilot code, but tested only on a synthetic file.

For the first run, remove the propellers, start with `dump`, then try `apply` with a
single harmless parameter.

## Project structure

```
pixparam/            code: cli, params, exclude, diffing, apj, romfs, builder, mav, applier
pixparam_qt/         PySide6/QML application and plugin
third_party/         apj_tool.py from ArduPilot
exclude.yaml         exclusion rules
docs/                guides
tests/               tests and the board simulator
input/, output/      your firmware and the results
```
