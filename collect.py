"""Run local E5 and Qwen3 for distinct prompts, saving every completed request."""

import itertools
import json
from concurrent.futures import ThreadPoolExecutor

from leaf import CACHE, CACHE_FILE, CLASSES, QUESTION, check, generate, key, retrieve


def collect(codes):
    docs = retrieve(QUESTION, codes, True)
    result = generate(QUESTION, docs)
    return key(QUESTION, codes), dict(result, evidence=docs)


if __name__ == "__main__":
    combinations = [c for n in (1, 2) for c in itertools.permutations(CLASSES, n)]
    pending = [c for c in combinations if key(QUESTION, c) not in CACHE]
    if pending:
        retrieve(QUESTION, pending[0], True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for name, result in pool.map(collect, pending):
                CACHE[name] = result
                temp = CACHE_FILE.with_suffix(".tmp")
                temp.write_text(json.dumps(CACHE, ensure_ascii=False, indent=2), encoding="utf8")
                temp.replace(CACHE_FILE)
                print(
                    len(CACHE), result["raw"], check(result["evidence"], result["raw"]), flush=True
                )
