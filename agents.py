"""Two bounded model roles, with deterministic evidence checks at the boundary."""
import json
from urllib.request import Request, urlopen

from diagnostics import RULES, candidates


def ollama(model):
    def generate(role, task):
        payload = json.dumps({
            "model": model, "stream": False, "format": "json", "options": {"temperature": 0},
            "system": role + " Return one JSON object. Use only the supplied evidence.",
            "prompt": json.dumps(task, sort_keys=True),
        }).encode()
        request = Request("http://127.0.0.1:11434/api/generate", data=payload,
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            result = json.loads(response.read(65536))
        if not isinstance(result, dict) or result.get("done") is not True:
            raise ValueError("incomplete generation")
        return json.loads(result["response"])
    return generate


def triage(facts, generate=None):
    """The model may veto a conclusion. It cannot authorize a new action."""
    eligible = candidates(facts)
    record = {"facts": facts, "mode": "model" if generate else "rules",
              "eligible": eligible, "trace": []}

    def defer(reason):
        return dict(record, decision="review", reason=reason,
                    action="Collect more evidence before changing the board.")

    if len(eligible) != 1:
        return defer("ambiguous" if eligible else "insufficient")
    label = eligible[0]
    keys, _, action = RULES[label]
    if generate:
        try:
            proposal = generate("You are a fault analyst.", {
                "facts": facts, "hypotheses": {k: list(v[0]) for k, v in RULES.items()},
                "task": "Choose one label or abstain. Cite exactly its evidence keys.",
                "format": {"label": "string", "cite": ["key"]},
            })
            if (not isinstance(proposal, dict) or set(proposal) != {"label", "cite"}
                    or proposal["label"] != label or not isinstance(proposal["cite"], list)
                    or sorted(proposal["cite"]) != sorted(keys)):
                return defer("unsupported proposal")
            record["trace"].append({"analyst": proposal})
            vote = generate("You are a skeptical test engineer.", {
                "facts": facts, "proposal": proposal, "next_test": action,
                "task": "Approve only if evidence supports this next test. A hypothesis is provisional.",
                "format": {"approve": "JSON boolean", "label": "repeat the proposed label"},
            })
            if (not isinstance(vote, dict) or set(vote) != {"approve", "label"}
                    or vote["label"] != label or vote["approve"] is not True):
                return defer("reviewer veto")
            record["trace"].append({"reviewer": vote})
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return defer("model unavailable or malformed response")
    return dict(record, decision=label, evidence=list(keys), action=action)
