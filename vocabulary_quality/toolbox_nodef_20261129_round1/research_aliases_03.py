"""Read exact public Danbooru tag/alias metadata for three unresolved words."""
import concurrent.futures
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
TAGS = ('shirt_hold', 'maid_(fire_emblem:_three_houses)', 'hobble', 'whisp', 'hand_guard', 'wrists_extended', 'head_spikes', 'alternate_sleeve_length')
tasks = [(tag, endpoint, search) for tag in TAGS for endpoint, search in (
    ('tags', 'name'), ('tag_aliases', 'antecedent_name'), ('tag_aliases', 'consequent_name'))]


def fetch(task):
    tag, endpoint, search = task
    url = 'https://danbooru.donmai.us/' + endpoint + '.json?' + urlencode({'search[' + search + ']': tag, 'limit': 5})
    try:
        with urlopen(Request(url, headers={'User-Agent': 'Toolbox glossary semantic review'}), timeout=30) as response:
            rows = json.load(response)
        if not isinstance(rows, list):
            raise ValueError('Expected metadata list')
        fields = ('name', 'post_count', 'category', 'is_deprecated', 'antecedent_name', 'consequent_name', 'status')
        rows = [{key: row[key] for key in fields if key in row} for row in rows]
        return {'tag': tag, 'url': url, 'rows': rows}
    except Exception as exc:
        return {'tag': tag, 'url': url, 'error': type(exc).__name__ + ': ' + str(exc)[:200]}


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    records = list(pool.map(fetch, tasks))
(HERE / 'alias_evidence-03.json').write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for record in records:
    print(json.dumps(record, ensure_ascii=False))
