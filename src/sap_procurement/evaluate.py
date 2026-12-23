"""How good are the suggested material groups?

The model learns only from the clean SAP texts. It is tested on the hand-typed versions,
which it has never seen. Each different text counts once.

    python -m sap_procurement.evaluate
    python -m sap_procurement.evaluate --llm llama3.2     (needs Ollama)
"""

import argparse

from .catalog import CATALOG
from .classify import GroupClassifier, ollama_ask


def evaluate(min_confidence: float = 0.4, ask_llm=None) -> dict:
    clean_texts = [(texts[0], group) for group, rows in CATALOG.items() for *_, texts in rows]
    typed_texts = [(t, group) for group, rows in CATALOG.items() for *_, texts in rows for t in texts[1:]]
    classifier = GroupClassifier(min_confidence, ask_llm).fit(*zip(*clean_texts, strict=True))
    result = classifier.predict([t for t, _ in typed_texts])
    result["truth"] = [g for _, g in typed_texts]
    answered = result[result["source"] != "review"]
    return {
        "texts": len(result),
        "answered": len(answered),
        "coverage": len(answered) / len(result),
        "accuracy": float((answered["material_group"] == answered["truth"]).mean()),
        "wrong": answered[answered["material_group"] != answered["truth"]],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", metavar="MODEL")
    args = parser.parse_args()
    llm = ollama_ask(args.llm) if args.llm else None
    print("min confidence | answered by the system | correct of these")
    for limit in (0.0, 0.3, 0.4, 0.5):
        r = evaluate(limit, llm)
        print(f"{limit:>14} | {r['answered']:>2} of {r['texts']} ({r['coverage']:.0%})        | {r['accuracy']:.0%}")
    print("\nMistakes at 0.4:")
    print(evaluate(0.4, llm)["wrong"].to_string(index=False) or "none")
