import os, json, urllib.request, urllib.parse
from pathlib import Path
from collections import Counter
from datetime import date, timedelta
from html import escape
from xml.etree import ElementTree

USER = os.environ['PROFILE_USER']
TOKEN = os.environ['GH_TOKEN']
BASE = 'https://api.github.com'

def request(path, payload=None):
    req = urllib.request.Request(BASE + path,
        data=json.dumps(payload).encode() if payload else None,
        headers={'Authorization': 'Bearer ' + TOKEN,
                 'Accept': 'application/vnd.github+json',
                 'Content-Type': 'application/json',
                 'User-Agent': 'profile-statistics'})
    with urllib.request.urlopen(req, timeout=45) as response:
        return json.load(response)

user = request('/users/' + USER)
repos = []
page = 1
while True:
    batch = request(f'/users/{USER}/repos?type=owner&per_page=100&page={page}')
    repos.extend(batch)
    if len(batch) < 100:
        break
    page += 1
repos = [r for r in repos if not r['fork'] and not r['private']]
languages = Counter()
for repo in repos:
    languages.update(request('/repos/' + urllib.parse.quote(repo['full_name'], safe='/') + '/languages'))
query = '''query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}'''
result = request('/graphql', {'query': query, 'variables': {'login': USER}})
if result.get('errors'):
    raise RuntimeError(str(result['errors']))
cal = result['data']['user']['contributionsCollection']['contributionCalendar']
weeks = cal['weeks']
days = sorted((date.fromisoformat(d['date']), d['contributionCount']) for w in weeks for d in w['contributionDays'])
longest = run = 0
previous = None
for day, count in days:
    run = (run + 1 if previous and day == previous + timedelta(days=1) else 1) if count else 0
    longest = max(longest, run)
    previous = day
current = 0
if days:
    end = len(days) - 1
    if not days[end][1]:
        end -= 1
    expected = days[end][0] if end >= 0 else None
    while end >= 0 and days[end][1] and days[end][0] == expected:
        current += 1
        expected -= timedelta(days=1)
        end -= 1

def text(x, y, value, size=16, color='#CBD5E1', anchor='start'):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}">{escape(str(value))}</text>'

def rect(x,y,w,h,color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{color}"/>'

def card(w,h,title,body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Arial,sans-serif"><title>{escape(title)}</title><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="12" fill="#0B1120" stroke="#1E3A5F"/>{text(22,34,title,20,"#22D3EE")}{body}</svg>'

stats = [('Public repositories',user['public_repos']),('Stars (non-fork repos)',sum(r['stargazers_count'] for r in repos)),('Forks (non-fork repos)',sum(r['forks_count'] for r in repos)),('Followers',user['followers']),('Annual contributions',cal['totalContributions'])]
body = ''.join(text(22,70+i*32,k)+text(398,70+i*32,v,16,'#22D3EE','end') for i,(k,v) in enumerate(stats))
images = {'github-stats.svg':card(420,260,'GitHub Statistics',body)}
total = sum(languages.values())
body = ''
for i,(lang,n) in enumerate(languages.most_common(5)):
    y=65+i*35
    pct=100*n/total
    body += text(22,y,lang,14)+text(398,y,f'{pct:.1f}%',14,'#22D3EE','end')+rect(22,y+7,376,5,'#1E293B')+rect(22,y+7,376*pct/100,5,'#0891B2')
if not total:
    body = text(22,85,'No public language data available')
images['top-languages.svg']=card(420,260,'Most Used Languages',body)
body=''
for i,(label,value) in enumerate([('Annual contributions',cal['totalContributions']),('Current streak (days)',current),('Longest streak (days)',longest)]):
    x=140+i*280
    body+=text(x,88,value,30,'#22D3EE','middle')+text(x,118,label,15,'#CBD5E1','middle')
images['streak-stats.svg']=card(840,145,'Contribution Streak (past year)',body)
body=''
peak=max((n for _,n in days),default=0)
colors=['#172538','#164E63','#0E7490','#0891B2','#22D3EE']
for i,w in enumerate(weeks):
    for d in w['contributionDays']:
        day=date.fromisoformat(d['date']); n=d['contributionCount']; level=0 if not n else min(4,1+int(3*n/max(1,peak)))
        body+=rect(22+i*14,52+((day.weekday()+1)%7)*14,11,11,colors[level])
if days:
    body+=text(22,175,f'{days[0][0]} to {days[-1][0]} | {cal["totalContributions"]} contributions',14)
images['contribution-graph.svg']=card(840,195,'Contribution Activity',body)
# Validate every SVG before replacing any existing image.
for svg in images.values():
    ElementTree.fromstring(svg)
out=Path('assets'); out.mkdir(exist_ok=True)
for name,svg in images.items():
    tmp=out/(name+'.tmp'); tmp.write_text(svg,encoding='utf-8'); tmp.replace(out/name)
    print('Generated',name)
