import pytest

from pixparam.errors import ToolError
from pixparam.exclude import load_rules

EXCLUDED = """
COMPASS_OFS_X COMPASS_OFS2_Y COMPASS_DIA3_Z COMPASS_ODI_X COMPASS_MOT_X COMPASS_SCALE
COMPASS_SCALE2 COMPASS_DEV_ID COMPASS_DEV_ID2 COMPASS_PRIO1_ID COMPASS_DEC COMPASS_PMOT1_X
INS_ACCOFFS_X INS_ACC2OFFS_Y INS_ACCSCAL_Z INS_ACC3SCAL_X INS_GYROFFS_X INS_GYR2OFFS_Y
INS_ACC_ID INS_GYR_ID INS_GYR2_ID INS_ACC1_CALTEMP INS_TCAL1_ACC1_X INS_TCAL2_TMAX
INS4_ACC_ID INS4_GYROFFS_X INS4_TCAL_GYR3_Z INS4_ACC_CALTEMP
BARO1_GND_PRESS BARO2_DEVID BARO_GND_TEMP BARO_ALT_OFFSET
AHRS_TRIM_X AHRS_TRIM_Y AHRS_TRIM_Z STAT_BOOTCNT STAT_RUNTIME
RC1_MIN RC16_MAX RC3_TRIM BRD_SERIAL_NUM BATT_SERIAL_NUM BATT2_SERIAL_NUM
ARSPD_OFFSET ARSPD2_RATIO ARSPD_DEVID FORMAT_VERSION MIS_TOTAL
""".split()

KEPT = """
INS_GYRO_FILTER INS_ACCEL_FILTER INS_HNTCH_ENABLE INS_HNTCH_FREQ INS_USE INS_ENABLE_MASK
INS_POS1_X INS_GYR_CAL INS_GYRO_RATE INS_FAST_SAMPLE INS_TCAL_OPTIONS INS_TRIM_OPTION
COMPASS_USE COMPASS_ENABLE COMPASS_ORIENT COMPASS_EXTERNAL COMPASS_AUTODEC COMPASS_LEARN
COMPASS_OFFS_MAX COMPASS_CAL_FIT BARO_PRIMARY BARO_PROBE_EXT BARO1_WCF_FWD
AHRS_ORIENTATION AHRS_EKF_TYPE RC1_DZ RC7_OPTION RC1_REVERSED SERVO1_MIN SERVO1_TRIM
RCMAP_ROLL BRD_SAFETY_DEFLT SERIAL1_BAUD ARSPD_TYPE BATT_CAPACITY CAN_SLCAN_SERNUM
""".split()


@pytest.fixture(scope="module")
def rules():
  return load_rules()


@pytest.mark.parametrize("name", EXCLUDED)
def test_board_specific_excluded(rules, name):
  assert rules.reason(name)


@pytest.mark.parametrize("name", KEPT)
def test_ordinary_settings_kept(rules, name):
  assert rules.reason(name) is None


@pytest.mark.parametrize(
  "text",
  [
    "",
    "rules: 1",
    "rules: [{reason: x}]",
    "rules: [{reason: x, patterns: []}]",
    "rules: [{reason: x, patterns: ['(']}]",
    "rules: [{reason: x, pattern: ['A']}]",
    "rules: [",
  ],
)
def test_bad_rules(tmp_path, text):
  path = tmp_path / "e.yaml"
  path.write_text(text)
  with pytest.raises(ToolError):
    load_rules(path)
