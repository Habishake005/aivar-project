from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from simpleeval import EvalWithCompoundTypes

from app.tools.mock_tools import INTERNAL_DOMAINS


VALID_ACTIONS = {"block", "require_hitl", "log_and_allow"}


def is_external_domain(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1].casefold()
    return domain not in {item.casefold() for item in INTERNAL_DOMAINS}


def contains(haystack: str, needle: str) -> bool:
    return needle.casefold() in haystack.casefold()


@dataclass
class Rule:
    id: str
    tool: str
    action: str
    condition: str | None
    reason: str


@dataclass
class PolicyDecision:
    outcome: str
    matched_rule: str | None
    reason: str | None


@dataclass
class Policy:
    rules: list[Rule]
    default_action: str

    @classmethod
    def from_yaml(cls, path: str) -> "Policy":
        with Path(path).open(encoding="utf-8") as policy_file:
            document = yaml.safe_load(policy_file) or {}

        default_action = document.get("default_action")
        if default_action not in VALID_ACTIONS:
            raise ValueError(f"Invalid default action: {default_action!r}")

        rules = []
        for raw_rule in document.get("rules", []):
            action = raw_rule.get("action")
            if action not in VALID_ACTIONS:
                raise ValueError(
                    f"Invalid action {action!r} for rule {raw_rule.get('id')!r}"
                )
            rules.append(
                Rule(
                    id=raw_rule["id"],
                    tool=raw_rule["tool"],
                    action=action,
                    condition=raw_rule.get("condition"),
                    reason=raw_rule["reason"],
                )
            )
        return cls(rules=rules, default_action=default_action)

    def evaluate(self, tool: str, params: dict[str, Any]) -> PolicyDecision:
        for rule in self.rules:
            if rule.tool != tool:
                continue
            if rule.condition and not self._condition_matches(rule.condition, params):
                continue
            return PolicyDecision(
                outcome=rule.action,
                matched_rule=rule.id,
                reason=rule.reason,
            )
        return PolicyDecision(
            outcome=self.default_action,
            matched_rule=None,
            reason=None,
        )

    @staticmethod
    def _condition_matches(condition: str, params: dict[str, Any]) -> bool:
        evaluator = EvalWithCompoundTypes(
            names={"params": params},
            functions={
                "is_external_domain": is_external_domain,
                "contains": contains,
            },
        )
        try:
            return bool(evaluator.eval(condition))
        except Exception:
            return False
