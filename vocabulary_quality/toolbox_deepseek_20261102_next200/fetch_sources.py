"""Read public, textual Danbooru definitions for this batch's ambiguous tags."""
import concurrent.futures
import json
from pathlib import Path
import urllib.parse
import urllib.request

TAGS = ['1other','mob_cap','cleft_of_venus','rigging','disembodied_linked_eye',
        'top-down_bottom-up','w','half_gloves','underbust','tokin_hat','vibrator',
        'animification','oekaki','bespectacled','creature','bloomers','butt_crack',
        'on_head','fish_tail','shota','bara','joints','hanging_breasts','skirt_hold']


def fetch(tag):
    url = 'https://danbooru.donmai.us/wiki_pages.json?' + urllib.parse.urlencode({'search[title]':tag,'limit':1})
    try:
        req = urllib.request.Request(url,headers={'User-Agent':'LocalVocabularyReview/1.0'})
        with urllib.request.urlopen(req,timeout=18) as response:
            data = json.load(response)
        if not isinstance(data,list) or not data or data[0].get('title') != tag:
            return {'tag':tag,'url':url,'error':'No exact wiki match'}
        return {'tag':tag,'url':url,'body':data[0]['body'],'updated_at':data[0].get('updated_at')}
    except Exception as exc:
        return {'tag':tag,'url':url,'error':str(exc)}


if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(fetch,TAGS))
    (Path(__file__).parent/'sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for row in rows:
        print(row['tag']+'\t'+row.get('body',row.get('error',''))[:1700].replace('\r','').replace('\n',' '))
