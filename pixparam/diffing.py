"""Compare two parameter sets."""

from __future__ import annotations

from dataclasses import dataclass, field

from .exclude import Excluder
from .params import ABS_TOL, REL_TOL, values_equal


@dataclass
class DiffResult:
  changed: dict[str, tuple[float, float]] = field(default_factory=dict)
  only_base: dict[str, float] = field(default_factory=dict)
  only_configured: dict[str, float] = field(default_factory=dict)
  # name -> (base value, configured value, reason)
  excluded: dict[str, tuple[float | None, float | None, str]] = field(default_factory=dict)

  def to_apply(self) -> dict[str, float]:
    out = {name: new for name, (_, new) in self.changed.items()}
    out.update(self.only_configured)
    return out


def compute_diff(
  base: dict[str, float],
  configured: dict[str, float],
  excluder: Excluder,
  rel: float = REL_TOL,
  abs_: float = ABS_TOL,
) -> DiffResult:
  result = DiffResult()
  for name in sorted(base.keys() | configured.keys()):
    old, new = base.get(name), configured.get(name)
    if old is not None and new is not None and values_equal(old, new, rel, abs_):
      continue
    reason = excluder.reason(name)
    if reason:
      result.excluded[name] = (old, new, reason)
    elif new is None:
      result.only_base[name] = old
    elif old is None:
      result.only_configured[name] = new
    else:
      result.changed[name] = (old, new)
  return result


@dataclass
class VerifyResult:
  mismatched: dict[str, tuple[float, float]]
  missing: dict[str, float]
  extra: dict[str, float]


def compare_expected(
  expected: dict[str, float],
  actual: dict[str, float],
  rel: float = REL_TOL,
  abs_: float = ABS_TOL,
) -> VerifyResult:
  return VerifyResult(
    mismatched={
      n: (v, actual[n])
      for n, v in sorted(expected.items())
      if n in actual and not values_equal(v, actual[n], rel, abs_)
    },
    missing={n: v for n, v in sorted(expected.items()) if n not in actual},
    extra={n: v for n, v in sorted(actual.items()) if n not in expected},
  )
