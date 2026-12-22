import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artist_cfg import active_artist_cfg, apply_all_cfg, parse_cfg
from artist_management import edit, snapshot
from artist_gallery import _samples
from generation_task import GenerationTaskRunner

CONFIG = dict(artist_presets=["A=@a", "B=@b"], default_artist_tags="@default",
              active_artist_preset="A", artist_cfg=4, artist_cfg_scales=["A=0", "B=6.5"])

@pytest.mark.parametrize("index,expected", [(None, 0), (1, 4), (2, 0), (3, 6.5), (99, 4)])
def test_selection(index, expected):
    assert active_artist_cfg(CONFIG, index) == expected

def test_legacy_invalid_and_dictionary_zero():
    assert active_artist_cfg({}) is None
    assert active_artist_cfg(dict(CONFIG, artist_cfg_scales=["A=nan"])) == 4
    assert active_artist_cfg(dict(CONFIG, artist_cfg_scales={"A": 0})) == 0
    for value in (True, float("inf"), float("nan"), -1, 31, "bad"):
        with pytest.raises(ValueError): parse_cfg(value)

def test_edit_delete_and_uniform_roundtrip():
    config = dict(CONFIG)
    updates, _ = edit(config, dict(action="update", name="A", positive="@a", negative="", cfg="2.5", revision=snapshot(config)["revision"]))
    config.update(updates)
    assert active_artist_cfg(config) == 2.5
    updates, _ = edit(config, dict(action="cfg_all", cfg="0", revision=snapshot(config)["revision"]))
    config.update(updates)
    assert config["artist_cfg_scales"] == []
    assert [sample.cfg for sample in _samples(config)] == [0, 0, 0]
    assert apply_all_cfg(dict(CONFIG, artist_cfg_apply_all=True))["artist_cfg_scales"] == []
    assert apply_all_cfg(dict(CONFIG, artist_cfg=-1, artist_cfg_apply_all=True))["artist_cfg_scales"] == []
    updates, _ = edit(CONFIG, dict(action="delete", name="A", revision=snapshot(CONFIG)["revision"]))
    assert updates["artist_cfg_scales"] == ["B=6.5"]
    assert snapshot(CONFIG)["revision"] != snapshot(dict(CONFIG, artist_cfg=3))["revision"]

@pytest.mark.parametrize("explicit,expected", [(None, 0), (3, 3), (0, 0)])
@pytest.mark.parametrize("prepared", [False, True])
def test_runner_passes_cfg_override(explicit, expected, prepared):
    submitted = AsyncMock(return_value={"ok": True, "outputs": []})
    recorder = Mock(); recorder.build_generation_start.return_value = {"task_id": "test"}
    runner = GenerationTaskRunner(task_recorder=recorder, image_inputs=Mock(), reference_context=Mock(),
        is_allowed=lambda _: True, ensure_ready=AsyncMock(return_value={"ok": True}),
        wants_reference_image=lambda _: False, augment_reference_image=AsyncMock(return_value="girl"),
        augment_quoted_spell=lambda _, p:p, build_prompt=AsyncMock(return_value="1girl"),
        prompt_summary=lambda: {"artist_cfg": 0}, run_tool=submitted,
        get_bool=lambda _,d:d, get_int=lambda _,d:d, get_float=lambda _,d:d,
        get_str=lambda _,d:d, shorten=lambda t,n:t[:n])
    kwargs = dict(prepared_prompt="1girl", prepared_prompt_summary={"artist_cfg":0}) if prepared else {}
    result = asyncio.run(runner.generate_payload(object(), "girl", cfg=explicit, **kwargs))
    args = submitted.call_args.args[0]
    assert result["ok"] and "--override-cfg" in args
    assert float(args[args.index("--cfg")+1]) == expected

@pytest.mark.parametrize("nai", [False, True])
def test_cfg_only_custom_graph(nai):
    from agent_tools.comfyui_workflows import _apply_custom_workflow_inputs, anima_t2i_workflow
    graph = {"1":{"class_type":"NovelAIGenerator", "inputs":{
        "prompt":"old", "negative_prompt":"old", "width":832, "height":1216,
        "steps":28,"cfg_scale":5,"sampler":"nai_sampler","scheduler":"native"}}} if nai else anima_t2i_workflow({}, "old", "old", 832,1216,28,5,123)
    import copy
    before = copy.deepcopy(graph)
    _apply_custom_workflow_inputs(graph, {"_override_cfg":True}, "new", "bad", 1024,1024,40,0,456)
    for key,node in graph.items():
        if node["class_type"] in {"KSampler", "NovelAIGenerator"}:
            field = "cfg_scale" if nai else "cfg"
            assert node["inputs"][field] == 0
            assert node["inputs"]["steps"] == before[key]["inputs"]["steps"]
            for option in ("sampler", "sampler_name", "scheduler", "width", "height"):
                assert node["inputs"].get(option) == before[key]["inputs"].get(option)


@pytest.mark.parametrize("nai", [False, True])
def test_helper_submits_cfg_zero_without_changing_steps(tmp_path, monkeypatch, nai):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "agent_tools"))
    import comfyui_operations
    submitted = []
    def submit(config, outputs, graph):
        submitted.append(graph)
        return "test-id", {"status": {"status_str": "success"}}
    monkeypatch.setattr(comfyui_operations, "_run_prompt", submit)
    monkeypatch.setattr(comfyui_operations, "_save_history_images", lambda *a: ([tmp_path / "test.png"], 1))
    config = {"custom_workflow_enabled":True, "custom_workflow_path":"nai_api.json"} if nai else {}
    defaults = dict(width=832,height=1216,steps=20,cfg=5,allowed_sizes=["832x1216"],negative_prompt="bad")
    args = SimpleNamespace(width=None,height=None,steps=None,cfg=0,seed=123,negative_prompt=None,override_size=False,override_cfg=True)
    result = comfyui_operations.generate_payload(config, defaults, tmp_path, args, "1girl")
    assert result["ok"]
    node = next(n for n in submitted[0].values() if n["class_type"] == ("NovelAIGenerator" if nai else "KSampler"))
    assert node["inputs"]["cfg_scale" if nai else "cfg"] == 0
    if nai:
        import json
        source = json.loads((Path(__file__).resolve().parents[1] / "nai_api.json").read_text(encoding="utf-8"))
        original = next(n for n in source.values() if n.get("class_type") == "NovelAIGenerator")
        assert node["inputs"]["steps"] == original["inputs"]["steps"]
