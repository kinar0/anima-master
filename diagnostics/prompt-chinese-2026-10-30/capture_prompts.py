"""Capture assembled taskbooks with fixed neutral responses; no network calls."""
import json
import sys
from pathlib import Path

source_root, output = map(Path, sys.argv[1:3])
sys.path[:0] = [str(source_root.resolve()), str((source_root / "tests").resolve())]
from test_prompt_direct_writer import run, plan, semantic_character
from danbooru_semantic import build_semantic_plan_repair_prompt, DEFAULT_SEMANTIC_PLAN_SYSTEM_PROMPT

semantic = {"characters": [semantic_character("角色甲", "白衬衫"), semantic_character("角色乙", "黑色外套")]}
ordinary = ("{Count: 2girls}{Characters: character_a, character_b}{Copyright: }"
            "{Identity: character_a has pink hair | character_b has blue hair}"
            "{Details: character_a wears a white shirt and waves | character_b wears a black coat and smiles}"
            "{Tags: white background}{Nltags: }")
nai = plan([("character_a", "girl, white_shirt, waving, 角色甲穿白衬衫挥手。", .3),
            ("character_b", "girl, black_coat, smiling, 角色乙穿黑外套微笑。", .7)],
           "2girls, white background, 角色甲和角色乙站在白底前。")
cases = []
for name, prefix, initial, repaired in [
    ("ordinary", "", ordinary, None),
    ("ordinary_repair", "", "{Count: 2girls}", ordinary),
    ("nai", "-r ", nai, None),
    ("nai_repair", "-r ", "{invalid", nai),
]:
    request = prefix + "角色甲穿白衬衫挥手，角色乙穿黑色外套微笑，简单白底"
    result, calls = run(request, semantic, initial, {"debug_prompt_enabled": True}, repair=repaired)
    if not result.final_prompt:
        raise RuntimeError((name, result.summary.get("llm_error")))
    cases.append(dict(name=name, request=request, calls=calls, final_prompt=result.final_prompt,
                      characters=result.summary.get("nai_characters", []),
                      output_mode=result.summary.get("prompt_output_mode")))
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(dict(cases=cases, semantic_repair={
    "system": DEFAULT_SEMANTIC_PLAN_SYSTEM_PROMPT,
    "prompt": build_semantic_plan_repair_prompt("角色甲站立", "{}", ("invalid_object",)),
}), ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Captured {len(cases)} neutral prompt paths; no provider calls")
