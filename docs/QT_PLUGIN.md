# PySide6 / QML plugin

The `BoardSetupPanel` panel works with a board that is already flashed: it activates the
parameters embedded in the `.apj` and checks them. It does not flash the firmware itself.

## Setup

Copy the `pixparam`, `pixparam_qt` and `third_party` folders into your application (they
must be next to each other) and install the dependencies:

```bash
pip install -r requirements.txt -r requirements-qt.txt
```

In Python, before loading QML:

```python
import pixparam_qt

pixparam_qt.register(engine)  # QQmlApplicationEngine or QQuickView.engine()
```

In QML:

```qml
import Pixparam

BoardSetupPanel {
  port: "COM5"                          // optional, can be selected in the panel
  firmware: "file:///C:/fw/copter.apj"  // the file the board was flashed with
  onCompleted: (ok, summary) => console.log(ok, summary)
}
```

To open the confirmation right after your own flashing step, call `requestStart()`. Close
the port first: it must be free.

The same function in a standalone application: `python -m pixparam_qt`, the
*Finish flashing* page. Unlike the panel, it saves a backup first.

## What happens

1. The embedded parameters (ROMFS and PARMDEF) are read from the `.apj`.
2. The panel checks that the board runs firmware from the same commit.
3. The parameters are reset. If the vehicle is armed, there is no reset.
4. The board reboots. It is found again by its USB serial number, so the COM port number
   may change.
5. The parameters are read again and compared with the embedded ones.

If a check in steps 1-2 fails, the board does not change. You can cancel without
consequences only before the reset.

**The panel does not save a backup, and the reset erases calibrations.** If you may need the
previous values, save them first with `python -m pixparam dump`. Calibrate the
accelerometer, compass and RC transmitter afterwards.

## Limitations

- Not tested on a real board, only on a simulator. Remove the propellers for the first
  run.
- The commit does not distinguish two builds of the same version with different
  parameters. If the board was flashed with another such build, the check in step 5 shows
  it, but only after the reset.
- For PyInstaller, add the folders `pixparam_qt/Pixparam` and `pixparam_qt/PixparamApp`
  and the files `exclude.yaml` and `third_party/ardupilot/apj_tool.py` to `datas`, keeping
  their relative locations.
