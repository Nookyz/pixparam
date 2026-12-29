# pixparam on Windows: from installation to copying settings

How to copy settings from Pixhawk **A** (the reference) to Pixhawk **B** with terminal
commands, and how to check that the tool works with your hardware. The desktop
application does the same in a window, see the [README](../README.md#desktop-application).

> **Before you start.** Remove the propellers from both vehicles. The tool has not been
> tested on a real board or on Windows yet, so go through section 3 first.

## 1. Installation

### What you need

- A Windows computer with internet access (to install the libraries).
- Python 3.10 or newer from <https://www.python.org/downloads/>. Select
  **Add python.exe to PATH** during installation.
- A USB cable that carries data, not only power.
- Mission Planner: needed for calibration, and it installs the Pixhawk drivers.

### Copying the project

Copy the `pixparam` folder, for example to `C:\pixparam`. **Do not copy the `.venv`
folder**: it works only on the computer where it was created.

### Preparation

Open the **Command Prompt** (Start → `cmd`), not PowerShell: a policy there may forbid
activating the environment. Run:

```bat
cd /d C:\pixparam
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

`(.venv)` appears at the beginning of the line.

In every new window you need only two commands:

```bat
cd /d C:\pixparam
.venv\Scripts\activate
```

## 2. Port

1. Connect the Pixhawk by USB and wait about 10 seconds.
2. Open **Device Manager → Ports (COM & LPT)** and find the number, for example `COM5`.
   If there are several ports, unplug the cable and see which one disappears.
3. Close Mission Planner and QGroundControl completely: only one program can use the port
   at a time.

`COM5` is used everywhere below. Replace it with your number. A and B may have different
numbers.

## 3. First check

Follow the order. If a step fails, do not go on to the next one.

### 3.1. Tests without a board

```bat
python -m pytest
```

Expect `passed` and no `failed`.

### 3.2. Reading (the board does not change)

Connect **B** and read its parameters twice:

```bat
python -m pixparam dump --port COM5 -o output\test1.param
python -m pixparam dump --port COM5 -o output\test2.param
python -m pixparam diff output\test1.param output\test2.param -o output\test_diff.param
```

Expect "All parameters received" and "No differences to transfer". Some excluded
parameters, such as the barometer pressure, may differ.

### 3.3. Writing one parameter

In Copter, `RTL_LOIT_TIME` sets how many milliseconds the vehicle waits above home before
landing. It has no effect on the bench. Find its value:

```bat
findstr RTL_LOIT_TIME output\test1.param
```

Create a file with a different value, for example 6000 (if it is already 6000, use 7000):

```bat
(echo RTL_LOIT_TIME,6000)> output\one.param
python -m pixparam apply output\one.param --port COM5
```

Check that the list has exactly one parameter and type `yes`. Expect "All values were read
back from the board and match".

### 3.4. Is it saved after a reboot

Turn the power off and on and wait for the board to boot:

```bat
python -m pixparam dump --port COM5 -o output\test3.param
python -m pixparam verify output\one.param output\test3.param
```

Expect "mismatches: 0".

### 3.5. Undo

`apply` printed a line that starts with "Undo file". Use that name:

```bat
python -m pixparam apply output\backups\undo-DATE-TIME.param --port COM5
```

The previous value should be back. Now you can copy settings.

## 4. Copying settings from A to B

**Requirement:** the same board model, the same vehicle type and **the same ArduPilot
version**. You cannot copy settings between 3.6.10 and 4.6.3 this way: parameters were
renamed and their meaning may have changed. Mission Planner shows the version in the
window title after connecting.

### 4.1. Read both boards

Connect **A**:

```bat
python -m pixparam dump --port COM5 -o output\A.param
```

Disconnect A and connect **B**:

```bat
python -m pixparam dump --port COM5 -o output\B.param
```

You can also use files saved in Mission Planner (**Full Parameter List → Save to file**).

### 4.2. Find the difference

The order matters: first **B** (to), then **A** (from).

```bat
python -m pixparam diff output\B.param output\A.param -o output\A_to_B.param
```

| Output section | What it is | Goes to B? |
|---|---|---|
| Changed | value on B → value on A | yes |
| Only in configured | B does not have the parameter yet | yes |
| Only in base | only B has it | no |
| Excluded by rules | calibrations, sensor IDs, statistics | no |

Open `output\A_to_B.param` in Notepad and check:

- `SYSID_THISMAV` (`MAV_SYSID` in newer versions): the vehicle ID. Delete the line if A
  and B will work in the same network.
- `SERVO…_FUNCTION`, `MOT_PWM_TYPE`, `BATT_…`: must match the motors, ESCs and power
  sensor on B.

### 4.3. Write to B

Make sure that **B** is the one connected: the tool writes to whichever board is on this
port.

```bat
python -m pixparam apply output\A_to_B.param --port COM5
```

1. All parameters of B are saved in `output\backups\backup-….param`.
2. The list of changes is shown. Read it and type `yes`.
3. The values are written, and each one is read back.
4. If B does not have some of the parameters yet, the tool asks for a reboot. Disconnect
   USB **and the battery**, reconnect them, wait about 10 seconds and press Enter. To
   stop, type `stop`.

Parameters may appear in several stages, so the request may repeat.

### 4.4. Check

Reboot B once more:

```bat
python -m pixparam dump --port COM5 -o output\B_after.param
python -m pixparam verify output\A_to_B.param output\B_after.param
```

### 4.5. Before flying

Calibrations are not copied. Calibrate the accelerometer, compass and RC transmitter on B
in Mission Planner, then check the motor direction **without propellers**, the flight
modes and the failsafe.

## 5. Commands

| Command | What it does | Changes the board? |
|---|---|---|
| `inspect FILE.apj` | firmware details and embedded parameters | no |
| `extract FILE.apj -o FILE` | saves the parameters embedded in the firmware to a file | no |
| `dump --port COM5 -o FILE` | reads all parameters from the board | no |
| `diff TO FROM -o FILE` | compares two parameter files | no |
| `apply FILE --port COM5` | writes parameters after confirmation | **yes** |
| `verify EXPECTED ACTUAL` | checks that the values match | no |
| `build FILE.apj DIFF -o output\custom.apj` | embeds parameters in a copy of the firmware | no |

Put `python -m pixparam` before each one. All options: `python -m pixparam COMMAND --help`.

- Existing files are not overwritten. Use another name or add `--force`.
- `diff` accepts only parameter files. Get the parameters out of an `.apj` with `extract`
  first.
- `build` works only with firmware that has an area for parameters. Of your two files,
  3.6.10 (`arducopter.apj`) has it and the 4.6.3 build does not. More in the
  [README](../README.md).

## 6. Troubleshooting

| Message or symptom | What to do |
|---|---|
| `'python' is not recognized as an internal or external command` | Reinstall Python with **Add python.exe to PATH** selected and open a new window |
| `No module named pixparam` | You are not in the project folder: `cd /d C:\pixparam` |
| `No module named yaml` or "Missing dependency" | The environment is not active: `.venv\Scripts\activate`, then `pip install -r requirements.txt` |
| PowerShell says that running scripts is disabled | Use the Command Prompt, `cmd` |
| "Could not open COM5", `Access is denied` | Close Mission Planner and QGroundControl, reconnect the cable |
| "Could not open COM5", `FileNotFoundError` | The port number is different, look in Device Manager |
| The port is not in Device Manager | Try another cable or USB socket, install the drivers (they come with Mission Planner) |
| "No HEARTBEAT" | Wait for the board to boot and try again; check the port. For telemetry at 57600 add `--baud 57600` |
| "Received N of M parameters" | The link loses data: connect directly by USB, without a hub, and try again |
| "already exists" | Use another name or `--force` |
| "The vehicle is armed" | Disarm it and try again |
| "parameter not present" after a reboot | The firmware on B lacks this feature: a different version or a reduced build |
| The board got a different COM port after a reboot | Type `stop` and run the same `apply` with the new port: values already written are not written again |
| Question marks or garbage instead of letters | Run `chcp 65001` |

If the error is not in the table, save the command and all of its output.

## 7. Safety

- The tool does not flash, reset or reboot the board and does not send arm or other
  commands. It only reads parameters and, in `apply`, writes them.
- New parameters may still take effect immediately, for example move a servo. That is why
  the propellers must be off and the mechanics free to move.
- Do not delete `output\backups`, `A.param` and `B.param` until you are sure that
  everything works.
