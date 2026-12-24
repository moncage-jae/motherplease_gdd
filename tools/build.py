#!/usr/bin/env python3
"""마더 플리즈 기획서 사이트 만들기와 검사.

하는 일
  1. data/assets.json 으로 에셋 리스트 페이지(site/assets.html)를 만든다.
  2. 검색용 목록(site/assets/search-index.js)을 만들고, 문서 머리의 미완성 항목 수를 채운다.
  3. 깨진 링크, 없는 그림, 중복된 주소(id), 잘못 적은 제작 상태를 찾는다.
     제목 번호가 건너뛰거나, 링크에 적은 번호가 도착하는 제목의 번호와 다른 곳도 찾는다. 하나라도 있으면 실패로 끝난다.

쓰는 법 (추가 설치 필요 없음)
  python tools/build.py          만들고 검사
  python tools/build.py --check  검사만. 다시 만들어야 하는 파일이 있어도 실패
"""
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
PAGE = SITE / 'gdd.html'
# 한 페이지 안에서 탭으로 나뉜 문서. 절의 id는 앞쪽 이름으로 시작한다 (예: system-4-2)
DOCS = [('intro', '게임 소개서'), ('scenario', '시나리오 기획서'), ('design', '디자인 바이블'), ('system', '시스템 기획서')]
# 제작 상태: 이름 -> (표시 색, 표의 줄 색, 설명)
STATES = {
    '적용 완료': ('st-done', '', '게임에서 불러 쓰고 있다'),
    '제작 완료 · 미적용': ('st-wait', '', '파일은 있지만 게임에서 쓰지 않는다'),
    '대체 에셋 사용 중': ('st-sub', 'sub', '전용 에셋이 없어 다른 에셋을 빌려 쓴다'),
    '미제작': ('st-none', 'none', '파일이 없다'),
    '참고 · 이전 버전': ('st-ref', '', '시안이거나 더는 쓰지 않는 파일이다'),
}
MISSING = ('미제작', '대체 에셋 사용 중')
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


def clean(text):
    text = re.sub(r'\s+', ' ', text).strip()
    return re.sub(r'\s*\[(TBD|WIP|검토필요|삭제예정)\]', '', text)


class Doc(HTMLParser):
    """한 페이지에서 제목별 본문, id, 링크를 모은다."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.sections, self.errors = [], [], [], []
        self._stack, self._skip, self._main, self._head = [], 0, False, None
        self.feed(source)
        self.close()
        if self._stack:
            self.errors.append('닫히지 않은 태그: ' + ', '.join(self._stack[-3:]))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])
        for key in ('href', 'src'):
            if a.get(key):
                self.links.append(a[key])
        if tag == 'main':
            self._main = True
        if self._main and tag in ('h2', 'h3', 'h4') and a.get('id'):
            self.sections.append({'id': a['id'], 'title': '', 'text': ''})
            self._head = tag
        if tag in ('script', 'style', 'svg') or a.get('class') == 'mermaid':
            self._skip += 1
            self._stack.append(tag + '!')
        elif tag not in VOID:
            self._stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == self._head:
            self._head = None
        if tag == 'main':
            self._main = False
        if not self._stack or self._stack[-1].rstrip('!') != tag:
            self.errors.append(f'{self.getpos()[0]}행: 짝이 맞지 않는 </{tag}>')
            names = [t.rstrip('!') for t in self._stack]
            if tag not in names:
                return
            while self._stack[-1].rstrip('!') != tag:
                self._pop()
        self._pop()

    def _pop(self):
        if self._stack.pop().endswith('!'):
            self._skip -= 1

    def handle_data(self, data):
        if self._skip or not self.sections or not self._main:
            return
        self.sections[-1]['title' if self._head else 'text'] += data if self._head else data + ' '


def badge(state, count=None):
    return f'<span class="st {STATES[state][0]}">{state}{"" if count is None else f" {count}"}</span>'


def build_assets(data, home):
    """폴더마다 펼치는 목록과 표를 만든다. 위쪽 메뉴는 첫 화면의 것을 그대로 쓴다."""
    problems, total, body = [], dict.fromkeys(STATES, 0), []
    for group in data['groups']:
        body.append(f'<section><h2 id="{group["id"]}">{html.escape(group["title"])}</h2>')
        for folder in group['folders']:
            count, rows = dict.fromkeys(STATES, 0), []
            for number, (file, what, state, *note) in enumerate(folder['files'], 1):
                if state not in STATES:
                    problems.append(f'assets.json: {folder["path"]}/{file}의 제작 상태 "{state}"는 없는 이름')
                    continue
                count[state] += 1
                total[state] += 1
                cls = f' class="{STATES[state][1]}"' if STATES[state][1] else ''
                memo = f' <small>{html.escape(note[0])}</small>' if note else ''
                rows.append(f'<tr{cls} data-state="{state}"><td>{number}</td><td><code>{html.escape(file)}</code></td><td>{html.escape(what)}</td><td>{badge(state)}{memo}</td></tr>')
            marks = ''.join(badge(s, count[s]) for s in MISSING if count[s])
            body.append(f'<details class="asset-dir" id="{folder["path"].replace("/", "-")}"><summary><code>{html.escape(folder["path"])}</code><small>{html.escape(folder["name"])} · {len(rows)}개</small>{marks}</summary>'
                        '<div class="table-wrapper"><table><thead><tr><th>번호</th><th>파일명</th><th>내용</th><th>제작 상태</th></tr></thead><tbody>'
                        + '\n'.join(rows) + '</tbody></table></div></details>')
        body.append('</section>')
    top = home[:home.index('<main')]
    top = top.replace('<title>마더 플리즈 기획서</title>', '<title>마더 플리즈 에셋 리스트</title>').replace('data-page="home"', 'data-page="assets"')
    top = re.sub(r'(<meta name="description" content=")[^"]*', r'\1마더 플리즈의 그림, 소리, 글꼴 파일명과 제작 상태입니다.', top)
    top = top.replace('<a href="assets.html">', '<a href="assets.html" aria-current=page>')
    legend = ''.join(f'<tr><td>{badge(s)}</td><td>{STATES[s][2]}</td><td>{total[s]}</td></tr>' for s in STATES)
    page = (top + '<div class="layout"><nav id="toc" class="toc" aria-label="이 문서의 목차"></nav>\n<main id="main"><header class="doc-head"><h1>에셋 리스트</h1>'
            '<p class="lede">개발 폴더의 순서대로 정리했다. 폴더를 누르면 파일 표가 펼쳐진다. 아직 없는 파일의 이름은 임시로 정한 것이다.</p>'
            f'<div class="doc-meta"><span>{data["date"]}</span></div></header>\n'
            f'<section><h2 id="state">제작 상태</h2><div class="table-wrapper"><table><thead><tr><th>표시</th><th>뜻</th><th>항목 수</th></tr></thead><tbody>{legend}</tbody></table></div>'
            '<div class="asset-tools"><button type="button" data-assets="open">모두 펼치기</button><button type="button" data-assets="close">모두 접기</button>'
            '<button type="button" data-assets="missing" aria-pressed="false">만들어야 할 것만 보기</button></div></section>\n'
            + '\n'.join(body) + '\n</main></div>\n<script src="assets/search-index.js" defer></script>\n<script src="assets/site.js" defer></script>\n</body>\n</html>\n')
    return page, problems


def build_index(doc, assets):
    names = dict(DOCS)
    rows = [{'u': f'gdd.html#{s["id"]}', 'd': names[s['id'].split('-')[0]], 'h': clean(s['title']), 't': clean(s['text'])} for s in doc.sections]
    for group in assets['groups']:
        for f in group['folders']:
            text = ' · '.join(f'{r[0]} {r[1]} ({r[2]})' for r in f['files'])
            rows.append({'u': f'assets.html#{f["path"].replace("/", "-")}', 'd': '에셋', 'h': f'{f["name"]} {f["path"]}', 't': text})
    body = ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows)
    return '// tools/build.py 가 만든 파일이다. 직접 고치지 않는다.\nwindow.GDD_INDEX = [\n' + body + '\n];\n'


def split_docs(text):
    """탭으로 나뉜 문서를 이름별로 잘라 낸다."""
    return {k: body for k, body in re.findall(r'<article class="doc" id="(\w+)".*?>(.*?)</article>', text, re.S)}


def version_of(body):
    return re.search(r'class="version">([^<]+)', body)[1]


def build_summary(text):
    """문서마다 머리의 미완성 항목 수를 본문에서 세어 채운다. 표시를 설명하는 표(.legend)는 세지 않는다."""
    def fill(match):
        body = re.sub(r'<div class="legend">.*?</table></div>\s*</div>', '', match[0], flags=re.S)
        counts = (('정하지 않음', body.count('status-tbd"') + body.count('status-wip"')), ('검토 필요', body.count('status-review"')),
                  ('기획과 다름', body.count('st-sub"')), ('미구현', body.count('st-none"')), ('미확인', body.count('st-ref"')))
        words = ' · '.join(f'{name} {n}' for name, n in counts if n) or '미완성 항목 없음'
        return re.sub(r'(class="doc-summary">)[^<]*', rf'\g<1>{words}', match[0], count=1)
    return re.sub(r'<article class="doc".*?</article>', fill, text, flags=re.S)


def build_home(source, bodies):
    """첫 화면 문서 목록의 버전 표시를 각 문서에서 읽어 채운다."""
    for key, _ in DOCS:
        source = re.sub(rf'(data-doc="{key}".*?<small>)[^<]*(</small>)', rf'\g<1>{version_of(bodies[key])}\g<2>', source)
    return source


def check(pages):
    problems = []
    ids = {}
    for path, doc in pages.items():
        dup = sorted({i for i in doc.ids if doc.ids.count(i) > 1})
        if dup:
            problems.append(f'{path.name}: 같은 id가 여러 번 있음 {dup[:5]}')
        ids[path.resolve()] = set(doc.ids)
        if path.parent == SITE:
            problems += [f'{path.name}: {e}' for e in doc.errors[:5]]
    for path, doc in pages.items():
        for link in doc.links:
            u = urlsplit(link)
            if u.scheme or link.startswith('//'):
                continue
            if u.path.startswith('/'):
                if path.name != '404.html':
                    problems.append(f'{path.name}: /로 시작하는 주소는 GitHub Pages에서 깨진다 {link}')
                continue
            target = (path.parent / unquote(u.path)).resolve() if u.path else path.resolve()
            if not target.is_file():
                problems.append(f'{path.name}: 없는 파일 {link}')
            elif u.fragment and target in ids and unquote(u.fragment) not in ids[target]:
                problems.append(f'{path.name}: 없는 위치 {link}')
    return problems


def check_numbers(bodies):
    """제목 번호가 1씩 이어지는지, 링크 글자의 번호가 도착하는 제목과 같은지 본다."""
    problems, titles = [], {}
    for key, name in DOCS:
        chapter, section = 0, 0
        for tag, anchor, title in re.findall(r'<(h[23])[^>]*\bid="([^"]*\d)"[^>]*>(.*?)</h[23]>', bodies[key], re.S):
            number = re.match(r'\d+(?:\.\d+)?', re.sub(r'<[^>]+>', '', title).strip())
            number = number[0] if number else ''
            titles[anchor] = number
            if tag == 'h2':
                chapter, section = chapter + 1, 0
                expected = str(chapter)
            else:
                section += 1
                expected = f'{chapter}.{section}'
            if number != expected or anchor != f'{key}-{expected.replace(".", "-")}':
                problems.append(f'{name}: 제목 번호 {number or "없음"}, id {anchor} 자리는 {expected}이어야 함')
    for key, name in DOCS:
        for anchor, label in re.findall(r'<a [^>]*href="#([^"]*\d)"[^>]*>(.*?)</a>', bodies[key], re.S):
            written = re.search(r'(\d+(?:\.\d+)?)장?$', re.sub(r'<[^>]+>', '', label).strip())
            real = titles.get(anchor)
            if written and real and written[1] != real:
                problems.append(f'{name}: 링크에는 {written[1]}, 도착한 제목은 {real} (#{anchor})')
    return problems


def check_versions(bodies):
    """문서마다 큰 제목과 변경 이력 첫 줄의 버전이 같은지 본다."""
    problems = []
    for key, name in DOCS:
        version = version_of(bodies[key])
        for place, pattern in (('큰 제목', r'class="ver">([^<]+)'), ('변경 이력', rf'id="{key}-changes".*?<tbody>\s*<tr><td>([^<]+)')):
            found = re.search(pattern, bodies[key], re.S)
            if not found or found[1] != version:
                problems.append(f'{name}: {place}의 버전이 {version}과 다름')
    return problems


def report(problems):
    """GitHub Actions 실행 화면에 결과를 적는다. 내 컴퓨터에서는 아무 일도 하지 않는다."""
    path = os.environ.get('GITHUB_STEP_SUMMARY')
    if not path:
        return
    lines = ['## 배포하지 않았습니다', '사이트는 이전 상태 그대로입니다. 아래를 고쳐서 다시 올려 주세요.', ''] if problems else ['## 검사를 통과했습니다', '']
    lines += [f'- {p}' for p in problems]
    with open(path, 'a', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def main():
    check_only = '--check' in sys.argv
    assets = json.loads((ROOT / 'data' / 'assets.json').read_text(encoding='utf-8'))
    gdd = build_summary(PAGE.read_text(encoding='utf-8'))
    bodies = split_docs(gdd)
    home = build_home((SITE / 'index.html').read_text(encoding='utf-8'), bodies)
    assets_page, problems = build_assets(assets, home)
    made = {
        PAGE: gdd,
        SITE / 'assets.html': assets_page,
        SITE / 'assets' / 'search-index.js': build_index(Doc(gdd), assets),
        SITE / 'index.html': home,
    }
    for path, text in made.items():
        if path.is_file() and path.read_text(encoding='utf-8') == text:
            continue
        if check_only:
            problems.append(f'{path.relative_to(ROOT)}: 다시 만들어야 함 (python tools/build.py 실행)')
        else:
            path.write_text(text, encoding='utf-8', newline='\n')
    pages = {p: Doc(p.read_text(encoding='utf-8')) for p in sorted(SITE.rglob('*.html'))}
    problems += check(pages) + check_numbers(bodies) + check_versions(bodies)
    for p in problems:
        print('문제:', p)
    report(problems)
    links = sum(len(d.links) for d in pages.values())
    print(f'페이지 {len(pages)}개, 링크와 그림 {links}개, 문제 {len(problems)}건')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
