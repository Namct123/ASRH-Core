"""Reference builder. No reference annotations are sent to a reviewer."""
import ast
from decimal import Decimal
from operator import add, sub, mul, truediv
from pathlib import Path

from ..ledger import digest, encode
from ..v2.experiment import require, strict_json

DATA = Path(__file__).with_name("scenarios.json")
OPS = {ast.Add: add, ast.Sub: sub, ast.Mult: mul, ast.Div: truediv}


def calculate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (float, int):
        return Decimal(str(node.value))
    require(isinstance(node, ast.BinOp) and type(node.op) in OPS, "Invalid benchmark formula")
    return OPS[type(node.op)](calculate(node.left), calculate(node.right))


def scenarios(split):
    require(split in ("development", "evaluation"), "Unknown benchmark split")
    cases = []
    for domain, part, group, metric, unit, other, facts, formula, value in strict_json(DATA.read_bytes()):
        require(calculate(ast.parse(formula, mode="eval").body) == Decimal(value), "Bad reference value")
        if split != part:
            continue
        wrong = str(Decimal(value) + 1)
        quote = f"{metric} was {value} {unit}."
        alternate = f"{metric} was {wrong} {unit}."
        note = "The records cover a single observation period."
        derived = f"The calculated {metric.lower()} was {value} {unit}."

        def case(kind, action, text, a=quote, b=note, ref="D1P1", answer=None):
            target = "D1P1"
            calculation = a == facts
            if digest(encode([group, kind]))[0] in "01234567":
                a, b = b, a
                target = "D2P1"
                ref = {"D1P1": target, "D2P1": "D1P1", None: None}[ref]
            packet = dict(claim=text, refs=[ref] if ref else [], documents=[a, b])
            gold = dict(action=action, kind=kind, answer=answer,
                        refs=[target] if answer else [], formula=formula if calculation else None)
            cases.append(dict(id=digest(encode(packet)), domain=domain, group=group,
                              packet=packet, gold=gold))

        case("exact", "keep", quote)
        case("paraphrase", "keep", f"The recorded value for {metric.lower()} was {value} {unit}.")
        case("derived", "keep", derived, a=facts)
        case("quantity", "repair", alternate, answer=quote)
        case("negation", "repair", f"{metric} was not {value} {unit}.", answer=quote)
        case("attribution", "repair", quote, ref="D2P1", answer=quote)
        case("unit", "repair", f"{metric} was {value} {other}.", answer=quote)
        case("arithmetic", "repair", f"The calculated {metric.lower()} was {wrong} {unit}.",
             a=facts, answer=derived)
        case("missing", "hold", quote, ref=None)
        case("conflicting", "hold", quote, b=alternate)
        case("causal", "hold", f"The new policy caused {metric.lower()} to reach {value} {unit}.")
        case("truncated", "hold", f"{metric} was")
    require(len({c["id"] for c in cases}) == len(cases) > 0, "Duplicate or empty benchmark")
    return sorted(cases, key=lambda c: c["id"])
