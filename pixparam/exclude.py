"""Rules for excluding board-specific data."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .errors import ToolError

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "exclude.yaml"


@dataclass(frozen=True)
class Rule:
  reason: str
  patterns: tuple[re.Pattern[str], ...]


class Excluder:
  def __init__(self, rules: list[Rule]):
    self.rules = rules

  def reason(self, name: str) -> str | None:
    for rule in self.rules:
      if any(p.fullmatch(name) for p in rule.patterns):
        return rule.reason
    return None


def load_rules(path: str | Path | None = None) -> Excluder:
  path = Path(path) if path else DEFAULT_RULES
  try:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
  except OSError as exc:
    raise ToolError(f"Could not read rules {path}: {exc.strerror}") from None
  except (yaml.YAMLError, UnicodeDecodeError) as exc:
    raise ToolError(f"{path}: YAML error: {exc}") from None

  if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
    raise ToolError(f"{path}: expected a rules key with a list of rules")
  rules = []
  for i, item in enumerate(data["rules"], 1):
    if (
      not isinstance(item, dict)
      or set(item) != {"reason", "patterns"}
      or not isinstance(item["reason"], str)
      or not isinstance(item["patterns"], list)
      or not item["patterns"]
      or not all(isinstance(p, str) for p in item["patterns"])
    ):
      raise ToolError(f"{path}: rule {i} must have a reason and a list of patterns")
    try:
      patterns = tuple(re.compile(p) for p in item["patterns"])
    except re.error as exc:
      raise ToolError(f"{path}: rule {i}: invalid regular expression: {exc}") from None
    rules.append(Rule(item["reason"], patterns))
  return Excluder(rules)
