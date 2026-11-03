"""Restore reviewed aliases freed by this batch, without touching earlier edits."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview,key
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def main():
    artifact=Path(__file__).parent
    if (artifact/'reconciled.json').exists():raise ValueError('本批收尾已完成')
    first=json.loads((artifact/'application_record.json').read_text(encoding='utf-8'))
    original=json.loads(Path(first['history_file']).read_text(encoding='utf-8'))['entries']
    report=json.loads((artifact/'applied.json').read_text(encoding='utf-8'))
    directory=ROOT/'data/toolbox/tagdb'
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    current,owners,revision=service.current(directory)
    overlay_path=directory/'local_overrides.json'
    overlay=json.loads(overlay_path.read_text(encoding='utf-8'))['entries']
    assert all(overlay[t]==e for t,e in original.items())
    own={r['tag']:r['entry'] for r in first['changes']}
    notes=json.loads(service.review.decisions_path.read_text(encoding='utf-8'))
    proposals={t:n['aliases'] for t,n in notes.items() if n['state'] in {'proposed','modified'}}
    proposed_owners=defaultdict(set)
    for tag,aliases in proposals.items():
        for alias in aliases:proposed_owners[key(alias)].add(tag)
    changes=[]
    for tag,aliases in proposals.items():
        if tag in original:continue
        if tag in overlay and overlay[tag]!=own.get(tag):continue
        accepted=[a for a in aliases if not (owners[key(a)]-{tag}) and proposed_owners[key(a)]=={tag}]
        if not accepted:continue
        entry=own.get(tag) or {k:current[tag][k] for k in ('aliases','definition','trap','contrasts','categories','disabled')}
        if entry['aliases']==accepted:continue
        # This pass only adds reviewed aliases; it must not remove anything written in the first pass.
        if not set(entry['aliases'])<=set(accepted) and tag in own:raise ValueError('词库在收尾前变化，请另行审查')
        changes.append({'tag':tag,'entry':{**entry,'aliases':accepted}})
    print(json.dumps({'reconcile_tags':len(changes),'aliases_added':sum(len(r['entry']['aliases'])-len(own.get(r['tag'],{}).get('aliases',[])) for r in changes)},ensure_ascii=False),flush=True)
    if '--apply' not in sys.argv:return
    committed=service.library.save_many(directory,changes,base_revision=revision) if changes else {}
    after=json.loads(overlay_path.read_text(encoding='utf-8'))['entries']
    assert all(after[t]==e for t,e in original.items())
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==v for p,v in report['protected_file_hashes'].items())
    result={'changes':changes,**committed,'previous_overrides_preserved':len(original),
            'new_entries_this_turn':len(set(after)-set(original)),
            'overrides_after':len(after),'aliases_in_changed_entries':sum(len(after[t]['aliases']) for t in set(after)-set(original))}
    (artifact/'reconciled.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('new_entries_this_turn','overrides_after','aliases_in_changed_entries')},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
