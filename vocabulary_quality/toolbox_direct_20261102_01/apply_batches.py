"""Run the existing atomic maintenance tool for this reviewed batch set."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from config_defaults import flatten_config
from scripts import toolbox_colloquial_review as worker


def main():
    artifact=Path(__file__).parent
    core=ROOT.parents[2]
    config_path=core/'data/config/astrbot_plugin_anima_master_config.json'
    config=flatten_config(json.loads(config_path.read_text(encoding='utf-8-sig')))
    directory=Path(config['toolbox_vocabulary_path']).resolve()
    if directory!=(ROOT/'data/toolbox/tagdb').resolve():raise ValueError('配置未指向本批已核对的插件内副本')
    protected=[config_path,*list((core/'data/plugin_data/astrbot_plugin_anima_master').glob('noun_translation*.json'))]
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    (artifact/'protected_files.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
    before=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    folders=[artifact,ROOT/'vocabulary_quality/toolbox_direct_20261102_color01',ROOT/'vocabulary_quality/toolbox_direct_20261102_color02']
    source_tags=[]
    for folder in folders:
        lines=(folder/'candidates.tsv').read_text(encoding='utf-8').splitlines()[1:]
        tags=[line.split('\t',1)[0] for line in lines if line.strip()]
        assert len(tags)<=500 and len(tags)==len(set(tags))
        source_tags.extend(tags)
    assert len(source_tags)==len(set(source_tags))
    results=[]
    for folder in folders:
        if (folder/'applied.json').exists():raise ValueError('本批已有应用记录，不重复写入：'+folder.name)
        sys.argv=['toolbox_colloquial_review.py','--directory',str(directory),'--batch',str(folder)]
        if '--apply' in ORIGINAL_ARGV:sys.argv.append('--apply')
        capture=io.StringIO()
        with redirect_stdout(capture):worker.main()
        result=json.loads(capture.getvalue())
        result['batch']=folder.name
        results.append(result)
        print(json.dumps({k:result[k] for k in ('batch','state','changed_tags','aliases','new_aliases','conflicts','manual_edits_preserved')},ensure_ascii=False),flush=True)
    after=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(after[t]==e for t,e in before.items()),'已有本地维护发生变化'
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==v for p,v in hashes.items()),'配置或旧名词断点有变化'
    if '--apply' in ORIGINAL_ARGV:
        for folder in folders:
            record=json.loads((folder/'applied.json').read_text(encoding='utf-8'))
            assert all(after[t]==entry for t,entry in record['applied_entries'].items())
    summary={'reviewed':len(source_tags),'written':sum(r['changed_tags'] for r in results),
             'aliases':sum(r['aliases'] for r in results),'new_aliases':sum(r['new_aliases'] for r in results),
             'conflicting_aliases':sum(r['conflicts'] for r in results),'previous_overrides_preserved':len(before),
             'overrides_after':len(after),'deepseek_calls':0,'protected_files_unchanged':True,'batches':results}
    (artifact/('verified.json' if '--apply' in ORIGINAL_ARGV else 'preview_summary.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='batches'},ensure_ascii=False),flush=True)


ORIGINAL_ARGV=list(sys.argv)
if __name__=='__main__':main()
