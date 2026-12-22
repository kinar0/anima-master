import asyncio
import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artist_cfg import active_artist_sampling, workflow_sampling_names, apply_all_cfg
from artist_management import edit, snapshot
from artist_gallery import _samples

CONFIG = dict(artist_presets=["A=@a", "B=@b"], default_artist_tags="@d", active_artist_preset="A",
              artist_sampler="k_euler", artist_scheduler="exponential",
              artist_samplers=["A=k_euler_ancestral"], artist_schedulers=["A=karras"])

def test_selection_and_independent_inheritance():
    assert active_artist_sampling(CONFIG) == dict(sampler="k_euler_ancestral",scheduler="karras")
    assert active_artist_sampling(CONFIG, 1) == dict(sampler="k_euler",scheduler="exponential")
    assert active_artist_sampling(CONFIG, 3) == dict(sampler="k_euler",scheduler="exponential")
    assert active_artist_sampling(dict(CONFIG, artist_schedulers=[]))["scheduler"] == "exponential"
    assert active_artist_sampling({}) == dict(sampler="",scheduler="")
    assert workflow_sampling_names("k_euler_ancestral","karras", nai=False) == ("euler_ancestral","karras")
    assert workflow_sampling_names("euler_ancestral","karras", nai=True) == ("k_euler_ancestral","karras")
    with pytest.raises(ValueError, match="not_supported_by_nai"):
        workflow_sampling_names("er_sde","normal",nai=True)
    with pytest.raises(ValueError, match="not_supported_by_comfyui"):
        workflow_sampling_names("ddim_v3","native",nai=False)

def test_management_roundtrip_clear_and_cache():
    config = dict(CONFIG)
    before = _samples(config)
    updates,_ = edit(config,dict(action="update",name="B",positive="@b",negative="",sampler="k_euler_ancestral",scheduler="karras",revision=snapshot(config)["revision"]))
    config.update(updates)
    assert active_artist_sampling(config,3)["sampler"] == "k_euler_ancestral"
    after = _samples(config)
    assert before[1].filename == after[1].filename
    assert before[2].filename != after[2].filename
    updates,_ = edit(config,dict(action="sampling_all",sampler="k_euler",scheduler="karras",revision=snapshot(config)["revision"]))
    assert updates["artist_samplers"] == updates["artist_schedulers"] == []
    assert "artist_cfg" not in updates
    assert apply_all_cfg(dict(CONFIG,artist_sampling_apply_all=True))["artist_samplers"] == []
    updates,_ = edit(CONFIG,dict(action="delete",name="A",revision=snapshot(CONFIG)["revision"]))
    assert updates["artist_samplers"] == updates["artist_schedulers"] == []
    with pytest.raises(ValueError):
        edit(CONFIG,dict(action="sampling_all",sampler="bad name",revision=snapshot(CONFIG)["revision"]))

@pytest.mark.parametrize("nai",[False,True])
def test_helper_submits_pair_and_preserves_other_parameters(tmp_path, monkeypatch, nai):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"agent_tools"))
    import comfyui_operations
    submitted=[]
    monkeypatch.setattr(comfyui_operations,"_run_prompt",lambda c,o,g:(submitted.append(g) or "id", {"status":{"status_str":"success"}}))
    monkeypatch.setattr(comfyui_operations,"_save_history_images",lambda *a:([tmp_path/"image.png"],1))
    config=dict(custom_workflow_enabled=True,custom_workflow_path="nai_api.json") if nai else {}
    defaults=dict(width=832,height=1216,steps=20,cfg=5,allowed_sizes=["832x1216"],negative_prompt="bad")
    args=SimpleNamespace(width=None,height=None,steps=None,cfg=None,seed=123,negative_prompt=None,
        artist_sampler="k_euler_ancestral",artist_scheduler="karras")
    assert comfyui_operations.generate_payload(config,defaults,tmp_path,args,"1girl")["ok"]
    node=next(n for n in submitted[0].values() if n["class_type"]==("NovelAIGenerator" if nai else "KSampler"))
    assert node["inputs"]["sampler" if nai else "sampler_name"] == ("k_euler_ancestral" if nai else "euler_ancestral")
    assert node["inputs"]["scheduler"]=="karras"
    if nai:
        original=json.loads((Path(__file__).resolve().parents[1]/"nai_api.json").read_text(encoding="utf-8"))["1"]["inputs"]
        for field in ("steps","cfg_scale","width","height"):
            assert node["inputs"][field]==original[field]
    else:
        assert node["inputs"]["steps"]==20 and node["inputs"]["cfg"]==5

@pytest.mark.parametrize("optimized,prompt",[(False,"girl"),(True,"原样 1girl")])
def test_pipeline_session_request_and_retry(tmp_path,optimized,prompt):
    from artist_session_settings import ArtistSessionSettings
    from prompt_pipeline import PromptPipeline
    from generation_task import GenerationTaskRunner
    settings=ArtistSessionSettings(tmp_path/"sessions.json"); settings.set("group","B")
    config=dict(CONFIG,prompt_optimize_enabled=optimized)
    pipeline=PromptPipeline(context=Mock(),config=config,logger=Mock(),danbooru_resolver=Mock(),researcher=Mock(),
        get_bool=lambda k,d:config.get(k,d),get_int=lambda k,d:config.get(k,d),get_float=lambda k,d:config.get(k,d),
        get_str=lambda k,d:config.get(k,d),shorten=lambda t,n=600:t[:n])
    pipeline.artist_session_settings=settings
    event=SimpleNamespace(unified_msg_origin="group")
    result=asyncio.run(pipeline.build(event,prompt))
    assert result.summary["artist_sampling"]["sampler"]=="k_euler"
    result=asyncio.run(pipeline.build(event,"-s2 "+prompt))
    assert result.summary["artist_sampling"]["sampler"]=="k_euler_ancestral"
    assert settings.get("group")=="B"
    recorder=Mock();recorder.build_generation_start.return_value={"task_id":"test"}
    submitted=AsyncMock(return_value={"ok":True,"outputs":[]})
    runner=GenerationTaskRunner(task_recorder=recorder,image_inputs=Mock(),reference_context=Mock(),is_allowed=lambda _:True,
        ensure_ready=AsyncMock(return_value={"ok":True}),wants_reference_image=lambda _:False,
        augment_reference_image=AsyncMock(return_value="girl"),augment_quoted_spell=lambda _,p:p,
        build_prompt=AsyncMock(return_value="1girl"),prompt_summary=lambda:result.summary,run_tool=submitted,
        get_bool=lambda _,d:d,get_int=lambda _,d:d,get_float=lambda _,d:d,get_str=lambda _,d:d,shorten=lambda t,n:t[:n])
    for prepared in (False,True):
        kw=dict(prepared_prompt="1girl",prepared_prompt_summary=result.summary) if prepared else {}
        assert asyncio.run(runner.generate_payload(event,"girl",**kw))["ok"]
        args=submitted.call_args.args[0]
        assert args[args.index("--artist-sampler")+1]=="k_euler_ancestral"
        assert args[args.index("--artist-scheduler")+1]=="karras"


@pytest.mark.parametrize("node_class", ["KSampler", "KSamplerAdvanced"])
def test_custom_comfy_sampling_only_changes_requested_fields(node_class):
    from agent_tools.comfyui_workflows import anima_t2i_workflow, _apply_custom_workflow_inputs
    graph=anima_t2i_workflow({},"old","bad",832,1216,28,5,123)
    node=next(n for n in graph.values() if n["class_type"]=="KSampler")
    node["class_type"]=node_class
    before=copy.deepcopy(node["inputs"])
    _apply_custom_workflow_inputs(graph,dict(_artist_sampler="k_euler_ancestral",_artist_scheduler="karras"),
        "new","bad",1024,1024,40,10,456)
    assert node["inputs"]["sampler_name"]=="euler_ancestral"
    assert node["inputs"]["scheduler"]=="karras"
    for field in ("steps","cfg"):
        assert node["inputs"][field]==before[field]
