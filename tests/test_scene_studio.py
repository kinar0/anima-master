import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from command_router import parse_generation_size
from prompt_pipeline import PromptPipeline, PromptPipelineResult
from scene_shortcuts import expand_scene
from scene_studio import SceneStudio
from generation_task import GenerationTaskRunner


def test_qq_to_writer_to_workflow(monkeypatch, tmp_path):
    source, size, err = parse_generation_size(
        "1216x832 -r 约会装 爱音@33,58 祥子@69，45 在台场跑", [(1216, 832)])
    assert not err and size == (1216, 832)
    seen = []

    async def fake_writer(event, visual, *args, **kw):
        seen.append(visual)
        assert kw["original_user_prompt"] == visual
        # Deliberately reversed identity order and different coordinates.
        return PromptPipelineResult("2girls", {"nai_r_mode": True, "nai_characters": [
            dict(name="togawa sakiko", x=.2, y=.1, prompt="girl, running"),
            dict(name="chihaya_anon", x=.8, y=.9, prompt="girl, looking back"),
        ]})

    p = SimpleNamespace(
        _llm_diagnostics=SimpleNamespace(start_run=lambda: None),
        config={}, _int=lambda k, v: v, _bool=lambda k, v: v,
        _build_visual_prompt=fake_writer)
    response = asyncio.run(PromptPipeline.build(p, None, source, canvas_size=size))
    assert "灰格纹无袖背带" in seen[0] and "深藏青百褶长裙" in seen[0]
    assert "不得自主改动" in seen[0] and "@" not in seen[0]
    rows = response.summary["nai_characters"]
    monkeypatch.syspath_prepend(str(ROOT / "agent_tools"))
    import comfyui_operations as ops
    submitted = []
    def submit(config, outputs, graph):
        submitted.append(graph)
        return "fake", {"status": {"status_str": "success"}}
    monkeypatch.setattr(ops, "_run_prompt", submit)
    monkeypatch.setattr(ops, "_save_history_images", lambda *a: ([tmp_path/"fake.png"], 1))
    config = {"custom_workflow_enabled": True, "custom_workflow_path": "nai_api.json"}
    defaults = dict(width=1216, height=832, steps=28, cfg=5, allowed_sizes=["1216x832"], negative_prompt="")
    args = SimpleNamespace(width=1216, height=832, steps=28, cfg=None, seed=111,
                           negative_prompt=None, override_size=True,
                           nai_characters=json.dumps(rows), studio_free=True)
    assert ops.generate_payload(config, defaults, tmp_path, args, "2girls")["ok"]
    graph = submitted[0]
    gen = graph["1"]["inputs"]
    assert gen["limit_opus_free"] is False and gen["seed"] == 111
    selector = graph[gen["characterPrompts"][0]]["inputs"]
    assert (selector["character1_x"], selector["character1_y"]) == (.69, .45)
    assert (selector["character2_x"], selector["character2_y"]) == (.33, .58)
    assert "plaid" in selector["character1_uc"] and "plaid" not in selector["character2_uc"]
    assert "black shoes" in selector["character2_uc"]
    args.height = 1216
    with pytest.raises(ValueError, match="studio_opus_limits"):
        ops.generate_payload(config, defaults, tmp_path, args, "2girls")
    assert len(submitted) == 1


def test_no_touches_and_partial_coordinates():
    for s in ("爱音左手抓住祥子右手", "祥子穿校服", "爱音说“祥子@右 ”", "Text: 爱音左 祥子右"):
        assert expand_scene(s, nai=True).text == s
    scene = expand_scene("-r 爱音约会装 爱音左 祥子右 牵手", nai=True)
    assert "棕色乐福鞋" in scene.text and "黑色乐福鞋" not in scene.text
    rows = [dict(name="爱音", y=.63), dict(name="丰川祥子", y=.52)]
    scene.apply(rows)
    assert rows[0]["x"] == .3 and rows[0]["y"] == .63
    assert rows[1] == dict(name="丰川祥子", x=.7, y=.52)
    assert "乐福鞋" not in expand_scene("约会装 爱音和祥子 上半身特写", nai=True).text
    with pytest.raises(ValueError, match="ambiguous"):
        scene.apply([*rows, rows[0]])
    with pytest.raises(ValueError, match="invalid"):
        expand_scene("爱音@115,20", nai=True)


def test_dashboard_single_job(tmp_path):
    async def run():
        output = tmp_path / "image.png"
        output.write_bytes(b"mock")
        async def generate(event, prompt, **kwargs):
            assert event.get_sender_id() == "anima-studio"
            assert kwargs["studio_seed"] == 250
            return dict(ok=True, seed=250, outputs=[str(output)])
        host = SimpleNamespace(config={}, _reserve_generation_call=lambda e: "",
            _enter_generation_queue=lambda: None, _leave_generation_queue=lambda: None,
            _generation_task=SimpleNamespace(generate_payload=generate))
        studio = SceneStudio(host)
        data = dict(prompt="-r 约会装 爱音左 祥子右", size="1216x832", seed="250")
        assert studio.start(data)["state"] == "running"
        with pytest.raises(ValueError, match="上一张"):
            studio.start(data)
        await studio.task
        assert studio.job["state"] == "done"
        assert studio.job["image"].startswith("data:image/png;base64,")
        with pytest.raises(ValueError):
            studio.start(dict(data, size="2048x2048"))
    asyncio.run(run())


def test_direct_task_has_no_planner_and_preserves_interactions(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "agent_tools"))
    import comfyui_operations as ops
    graphs = []

    def capture(config, folder, graph):
        graphs.append(graph)
        return "test-job", {"status": {"status_str": "success"}}

    monkeypatch.setattr(ops, "_run_prompt", capture)
    monkeypatch.setattr(ops, "_save_history_images", lambda *args: ([tmp_path/"fake.png"], 1))
    summary = {}
    def unexpected(*a, **kw):
        pytest.fail("manual generation must not call the prompt planner or reference handlers")

    async def build(event, text, **kwargs):
        pipeline = SimpleNamespace(config={}, _build_visual_prompt=unexpected)
        result = await PromptPipeline.build(pipeline, event, text, **kwargs)
        summary.update(result.summary)
        return result.final_prompt

    async def invoke(argv):
        assert "--studio-free" in argv
        def opt(k):
            return argv[argv.index(k)+1]
        assert "在海边跑" in opt("--prompt") and "source#" not in opt("--prompt")
        args = SimpleNamespace(
            width=int(opt("--width")), height=int(opt("--height")), override_size=True,
            seed=int(opt("--seed")), steps=int(opt("--steps")), cfg=None, negative_prompt=None,
            nai_characters=opt("--nai-characters"), studio_free=True)
        return ops.generate_payload(
            {"custom_workflow_enabled": True, "custom_workflow_path": "nai_api.json"},
            dict(width=1024, height=1536, steps=28, cfg=5, allowed_sizes=[], negative_prompt=""),
            tmp_path, args, opt("--prompt"))

    def default(k, v):
        return v
    runner = GenerationTaskRunner(
        task_recorder=SimpleNamespace(build_generation_start=lambda **kw: {"task_id": "direct"},
            mark_prompt_built=lambda *a: None, mark_completed=lambda *a, **kw: None,
            write=lambda *a: None), image_inputs=None, reference_context=None,
        is_allowed=lambda e: True, ensure_ready=lambda e: asyncio.sleep(0, result={"ok": True}),
        wants_reference_image=unexpected, augment_reference_image=unexpected, augment_quoted_spell=unexpected,
        build_prompt=build, prompt_summary=lambda: summary, run_tool=invoke,
        get_bool=default, get_int=default, get_float=default, get_str=default, shorten=lambda s,n: s[:n])
    text, size, error = parse_generation_size(
        "-T 1216x832 约会装 祥子@69,45 爱音@33.5,58 在海边跑 | 爱音：回头, target#holding_hands | 祥子: source#holding_hands",
        [(1216,832)])
    assert not error and size == (1216,832)
    payload = asyncio.run(runner.generate_payload(object(), text, steps=28, studio_seed=432))
    assert payload["ok"] and len(graphs) == 1
    assert summary["prompt_llm_attempt_count"] == 0 and not summary["nai_r_mode"]
    graph = graphs[0]
    g = graph["1"]["inputs"]
    assert (g["width"], g["height"], g["steps"], g["limit_opus_free"], g["seed"]) == (1216,832,28,False,432)
    sel = graph[g["characterPrompts"][0]]["inputs"]
    assert (sel["character1_x"], sel["character1_y"]) == (.69, .45)
    assert (sel["character2_x"], sel["character2_y"]) == (.335, .58)
    sakiko, anon = [graph[sel[f"character{i}"][0]]["inputs"]["comfyui_prompt"] for i in (1,2)]
    assert "source#holding_hands" in sakiko and "black loafers" in sakiko
    assert "回头, target#holding_hands" in anon and "pinafore dress" in anon


@pytest.mark.parametrize("bad", ["-T 爱音@-1,30", "-T 约会装", "-T 爱音左 爱音右", "-T 爱音左 | 祥子:smile", "-T -r 爱音左"])
def test_direct_never_falls_back_to_llm(bad):
    assert not asyncio.run(PromptPipeline.build(SimpleNamespace(config={}), None, bad)).final_prompt


def test_direct_single_character_crop_and_style():
    p = SimpleNamespace(config={"artist_presets":{"other":"artist:other", "style":"artist:demo"}})
    result = asyncio.run(PromptPipeline.build(p, None, "-T -s2 约会装 爱音@30,60 上半身特写"))
    assert "artist:demo" in result.final_prompt
    row, = result.summary["nai_characters"]
    assert row["name"] == "chihaya_anon" and "loafers" not in row["prompt"]


@pytest.mark.parametrize("override", [
    {"width": 1536}, {"steps": 29}, {"n_samples": 2}, {"reference_image": ["3", 0]},
    {"model": "unknown"}, {"width": -1, "height": -1},
])
def test_direct_limits_checked_before_submission(monkeypatch, tmp_path, override):
    monkeypatch.syspath_prepend(str(ROOT / "agent_tools"))
    import comfyui_operations as ops
    node = dict(model="NAI Diffusion V5 Full", width=1216, height=832, steps=28)
    node.update(override)
    monkeypatch.setattr(ops, "workflow", lambda *a, **kw: {"1": {"class_type": "NovelAIGenerator", "inputs": node}})
    monkeypatch.setattr(ops, "_run_prompt", lambda *a: pytest.fail("must not submit"))
    args = SimpleNamespace(width=1216, height=832, steps=28, cfg=None, seed=123,
                           negative_prompt=None, override_size=True, studio_free=True)
    with pytest.raises(ValueError, match="studio_"):
        ops.generate_payload({}, dict(width=1216, height=832, steps=28, cfg=5, allowed_sizes=[],
                                      negative_prompt=""), tmp_path, args, "2girls")


@pytest.mark.parametrize("text,expected_size", [
    ("-t 1216x832 约会装 爱音@30,60 海边", (1216, 832)),
    ("1216x832 -t 约会装 爱音@30,60 海边", (1216, 832)),
    ("-s2 -t 1216x832 约会装 爱音@30,60 海边", (1216, 832)),
    ("1216x832 -s2 -T 约会装 爱音@30,60 海边", (1216, 832)),
    ("-t -s2 约会装 爱音@30,60 海边 --尺寸 1344x768", (1344, 768)),
])
def test_lowercase_t_and_flag_size_order_independence(text, expected_size):
    cleaned, size, err = parse_generation_size(text, [(1216, 832), (1344, 768)])
    assert not err and size == expected_size
    p = SimpleNamespace(config={"artist_presets": {"other": "artist:other", "style": "artist:demo"}})
    result = asyncio.run(PromptPipeline.build(p, None, cleaned))
    assert result.final_prompt
    assert result.summary["nai_direct_mode"] is True
    assert result.summary["prompt_llm_attempt_count"] == 0
    row, = result.summary["nai_characters"]
    assert row["name"] == "chihaya_anon"
    assert (row["x"], row["y"]) == (.3, .6)


@pytest.mark.parametrize("conflict", [
    "-T -r 爱音@30,60 海边",
    "-r -T 爱音@30,60 海边",
    "-t -R 爱音@30,60 海边",
    "-R -t 爱音@30,60 海边",
    "-s1 -r -t 爱音@30,60 海边",
    "1216x832 -r -t 爱音@30,60 海边",
    "-r 1216x832 -t 爱音@30,60 海边",
])
def test_direct_and_r_are_mutually_exclusive_in_any_order(conflict):
    cleaned, _, err = parse_generation_size(conflict, [(1216, 832)])
    assert not err
    def unexpected(*a, **kw):
        pytest.fail("conflicting flags must never invoke the LLM writer")
    p = SimpleNamespace(config={}, _build_visual_prompt=unexpected)
    result = asyncio.run(PromptPipeline.build(p, None, cleaned))
    assert not result.final_prompt
    assert result.summary["skipped_reason"] == "scene_mode_conflict"


def test_studio_loads_wardrobe_characters_and_switches_sizes_within_1mp(tmp_path):
    async def run():
        output = tmp_path / "image.png"
        output.write_bytes(b"mock")
        seen = {}
        async def generate(event, prompt, **kwargs):
            seen["prompt"] = prompt
            seen["kwargs"] = kwargs
            return dict(ok=True, seed=77, outputs=[str(output)])
        fake_resolver = SimpleNamespace(wardrobe_snapshot=lambda: {
            "outfits": [{
                "key": "soyo_casual",
                "aliases": ["素世私服"],
                "ownerTags": ["nagasaki_soyo"],
                "tags": ["white_cardigan", "long_skirt"],
                "appearanceTags": ["brown_hair", "blue_eyes"],
            }],
            "outfitSets": [{
                "profileKey": "set_idol",
                "alias": "偶像服",
                "tag": "idol_outfit",
                "componentTags": ["frilled_dress"],
            }],
        })
        host = SimpleNamespace(
            config={},
            _services=SimpleNamespace(danbooru_resolver=fake_resolver),
            _reserve_generation_call=lambda e: "",
            _enter_generation_queue=lambda: None,
            _leave_generation_queue=lambda: None,
            _generation_task=SimpleNamespace(generate_payload=generate),
        )
        studio = SceneStudio(host)
        opts = await studio.options()
        ids = {c["id"] for c in opts["characters"]}
        assert {"chihaya_anon", "togawa_sakiko", "nagasaki_soyo"}.issubset(ids)
        assert opts["outfitSets"][0]["label"] == "偶像服"
        assert opts["maxPixels"] == 1024 * 1024

        # Any valid multiple-of-64 resolution <= 1024*1024 is accepted.
        actors = [{
            "name": "素世",
            "tag_name": "nagasaki_soyo",
            "x": 28,
            "y": 54,
            "identity_tags": "nagasaki_soyo, brown_hair, blue_eyes",
            "outfit_tags": "white_cardigan, long_skirt",
            "detail": "smiling",
        }]
        job = studio.start({"prompt": "-t 素世@28,54 海边散步", "size": "1344x768", "seed": "77", "actors": actors})
        assert job["state"] == "running"
        await studio.task
        assert studio.job["state"] == "done"
        assert seen["kwargs"]["width"] == 1344 and seen["kwargs"]["height"] == 768
        assert seen["kwargs"]["studio_actors"] == actors

        # Over 1024*1024 or conflict is rejected.
        with pytest.raises(ValueError, match="1024×1024"):
            studio.start({"prompt": "-t 素世@28,54 海边", "size": "1024x1536", "seed": "1"})
        with pytest.raises(ValueError, match="不能同时使用"):
            studio.start({"prompt": "-r -t 素世@28,54 海边", "size": "1024x1024", "seed": "1"})
        with pytest.raises(ValueError, match="64"):
            studio.start({"prompt": "-t 素世@28,54 海边", "size": "1000x1000", "seed": "1"})
    asyncio.run(run())


def test_direct_plan_accepts_arbitrary_studio_actors():
    actors = [
        {
            "name": "素世",
            "tag_name": "nagasaki_soyo",
            "x": 30,
            "y": 55,
            "identity_tags": "nagasaki_soyo, brown_hair, blue_eyes",
            "outfit_tags": "white_cardigan, long_skirt",
            "detail": "holding tea",
        },
        {
            "name": "立希",
            "tag_name": "shiina_taki",
            "x": 70,
            "y": 50,
            "identity_tags": "shiina_taki, black_hair, purple_eyes",
            "outfit_tags": "black_jacket",
            "detail": "looking sideways",
        },
    ]
    result = asyncio.run(PromptPipeline.build(
        SimpleNamespace(config={}), None, "-t cafe afternoon", studio_actors=actors
    ))
    assert "2girls" not in result.final_prompt
    assert result.summary["prompt_llm_attempt_count"] == 0
    rows = result.summary["nai_characters"]
    assert [r["name"] for r in rows] == ["nagasaki_soyo", "shiina_taki"]
    assert not rows[0]["prompt"].startswith("girl,")
    assert "white_cardigan" in rows[0]["prompt"] and "holding tea" in rows[0]["prompt"]
    assert "black_jacket" in rows[1]["prompt"] and "looking sideways" in rows[1]["prompt"]

    # Mixed or explicit boy/girl subjects produce accurate count tags without forcing girl.
    mixed = [
        {"name": "爱音", "x": 30, "y": 55, "use_date_outfit": True},
        {"name": "少年", "tag_name": "custom_boy", "x": 70, "y": 50, "identity_tags": "boy, black_hair"},
    ]
    mixed_res = asyncio.run(PromptPipeline.build(
        SimpleNamespace(config={}), None, "-t street", studio_actors=mixed
    ))
    assert "1girl, 1boy" in mixed_res.final_prompt
    assert "2girls" not in mixed_res.final_prompt
    assert mixed_res.summary["nai_characters"][1]["prompt"].startswith("boy,")


def test_studio_collect_to_project_inbox(tmp_path):
    import base64

    collect_dir = tmp_path / "inbox"
    src_img = tmp_path / "gen_001.png"
    src_img.write_bytes(b"\x89PNG\r\n\x1a\nmock-src")
    host = SimpleNamespace(config={"studio_collect_dir": str(collect_dir)})
    studio = SceneStudio(host)

    opts = asyncio.run(studio.options())
    assert opts["collectDir"] == str(collect_dir)

    res1 = studio.collect({
        "tag": "P261/蓝发:糊脸",
        "note": "蓝发糊脸感觉对，但爱音太笑了",
        "sourcePath": str(src_img),
        "command": "/anm 1216x832 -T 约会装 爱音@33,58 祥子@69,45 海边",
        "size": "1216x832",
        "seed": "42",
        "artist": "naiflat",
        "manual": True,
        "prompt": "海边",
        "actors": [{"name": "爱音", "x": 33, "y": 58}],
    })
    assert res1["ok"] is True
    saved1 = Path(res1["path"])
    assert saved1.is_file() and saved1.read_bytes() == src_img.read_bytes()
    assert "/" not in saved1.name and ":" not in saved1.name

    b64 = base64.b64encode(b"mock-webp-bytes").decode("ascii")
    res2 = studio.collect({
        "tag": "P262",
        "note": "导入对照图",
        "image": f"data:image/webp;base64,{b64}",
    })
    saved2 = Path(res2["path"])
    assert saved2.is_file() and saved2.suffix == ".webp"
    assert saved2.read_bytes() == b"mock-webp-bytes"

    jsonl_lines = (collect_dir / "inbox.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(jsonl_lines) == 2
    rec1 = json.loads(jsonl_lines[0])
    assert rec1["tag"] == "P261/蓝发:糊脸"
    assert rec1["note"] == "蓝发糊脸感觉对，但爱音太笑了"
    assert rec1["seed"] == "42"

    md_text = (collect_dir / "选图记录.md").read_text(encoding="utf-8")
    assert "取景台选图收件箱" in md_text
    assert saved1.name in md_text and saved2.name in md_text
    assert "蓝发糊脸感觉对，但爱音太笑了" in md_text

    with pytest.raises(ValueError, match="缺少可保存的图片数据"):
        studio.collect({"tag": "P263"})
