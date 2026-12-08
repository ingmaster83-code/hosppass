# -*- coding: utf-8 -*-
"""hosppass: 장기요양기관 급여종류별(시도·시군구) · 읍면동별 · 평가 A등급 페이지.
generate_pages.py 마지막에 실행된다. 단독 실행도 가능(기존 페이지에는 링크 블록만, 여러 번 돌려도 같음)."""
import re
import shutil
from collections import Counter, defaultdict
from urllib.parse import quote

import generate_pages as g

MIN_ITEMS = 3
MAX_CARDS = 200
FOLDER = g.LTC_FOLDER
MARK_START, MARK_END = "<!-- ltc-links -->", "<!-- /ltc-links -->"
RELATED = (g.ROOT / "scripts" / "related.html").read_text(encoding="utf-8").strip()

# slug => (표시, adminPttnCd, 설명). 코드는 평가결과의 급여종류와 대조해 확인한 대표 급여종류다.
TYPES = {
    "요양원": ("요양원(노인요양시설)", ("A01", "A02", "A03", "A04", "A05", "S41"), "어르신이 입소해 생활하며 돌봄을 받는 시설급여 기관(노인요양공동생활가정 포함)"),
    "방문요양": ("방문요양센터", ("B01", "C01"), "요양보호사가 집으로 찾아와 식사·세면·가사 등을 돕는 재가급여 기관"),
    "주야간보호": ("주야간보호센터(데이케어)", ("B03", "C03"), "낮이나 밤 일정 시간 동안 센터에서 돌봄을 받고 귀가하는 기관"),
    "방문목욕": ("방문목욕", ("B02", "C02"), "목욕 장비를 갖추고 집으로 찾아와 목욕을 돕는 기관"),
    "방문간호": ("방문간호센터", ("B05", "C05"), "간호사 등이 의사의 지시에 따라 집에서 간호를 제공하는 기관"),
    "단기보호": ("단기보호", ("B04", "C04"), "가족이 돌보기 어려운 기간 동안 며칠간 머물며 돌봄을 받는 기관"),
    "복지용구": ("복지용구 사업소", ("B06", "C06"), "전동침대·휠체어 같은 복지용구를 구입하거나 빌릴 수 있는 곳"),
}
CODE = {c: slug for slug, (_, codes, _) in TYPES.items() for c in codes}


def type_of(it):
    return CODE.get(it.get("adminPttnCd"), "")


def dong_of(it):
    d = it["detail"]
    parts = (d.get("address") or "").split()
    if not d.get("matched") or it["sggu_nm"][-3:] not in " ".join(parts[:4]).replace(" ", ""):
        return ""
    for t in parts[1:4]:
        if re.fullmatch(r"[가-힣]{1,8}\d{0,2}(?:읍|면|동)|[가-힣]{1,6}\d가", t):
            return t
    return ""


def load():
    facilities = (g.load_json(g.DATA_DIR / "ltc_list.json") or {}).get("items", [])
    detail = g.load_json(g.DATA_DIR / "ltc_detail.json") or {}
    grades = (g.load_json(g.DATA_DIR / "ltc_grades.json") or {}).get("items", {})
    facilities = g._drop_superseded(facilities, detail)
    regions = defaultdict(lambda: defaultdict(list))
    for it in facilities:
        if it["longTermAdminSym"] in g.LTC_MANUAL_EXCLUDE or not it.get("sido_nm") or not it.get("sggu_nm"):
            continue
        sym = str(it["longTermAdminSym"])
        regions[it["sido_nm"]][it["sggu_nm"]].append(dict(it, detail=detail.get(sym) or {}, gradeInfo=grades.get(sym) or {}))
    return regions


def card(it, root):
    html = g._ltc_card_html(it, root)
    label = type_of(it)
    return html.replace(">장기요양기관</span>", f">{label}</span>", 1) if label else html


def order(items):
    return sorted(items, key=lambda i: (i["gradeInfo"].get("grade") or "Z", i.get("adminNm", "")))


def names(items, n=4):
    return ", ".join(i["adminNm"] for i in order(items)[:n])


def facts(items):
    out = []
    kinds = Counter(type_of(i) for i in items)
    kinds.pop("", None)
    if len(kinds) > 1:
        out.append("급여종류: " + ", ".join(f"{k} {v}곳" for k, v in kinds.most_common()))
    grades = Counter((i["gradeInfo"].get("grade") or "") for i in items)
    grades.pop("", None)
    if grades:
        out.append("평가등급: " + ", ".join(f"{k}등급 {grades[k]}곳" for k in "ABCDE" if grades.get(k))
                   + f" (평가 결과가 있는 {sum(grades.values())}곳 기준)")
    tel = sum(bool(i["detail"].get("phone")) for i in items)
    if tel:
        out.append(f"전화번호 확인: {tel}곳")
    return out


def chips(pairs):
    return ('<div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 20px;">'
            + "".join(f'<a href="{u}" class="tab-btn">{g.esc(n)} <b>{v}</b></a>' for n, v, u in pairs) + "</div>")


def section(title, pairs):
    return f'<h2 class="section-title">{g.esc(title)}</h2>' + chips(pairs) if pairs else ""


def page(rel, crumbs, h1, title, desc, intro, items, links, stats=True):
    depth = rel.count("/")
    root = "../" * depth
    nav = f'<a href="{root}index.html" style="color:rgba(255,255,255,.8)">홈</a>'
    for text, url in crumbs:
        nav += '<span class="sep">›</span>' + (f'<a href="{url}" style="color:rgba(255,255,255,.8)">{g.esc(text)}</a>' if url
                                              else f'<span style="color:#fff">{g.esc(text)}</span>')
    shown = order(items)[:MAX_CARDS]
    cards = [card(i, root) for i in shown]
    if len(cards) > 30:
        cards.insert(30, g.ad_banner("ad-mid"))
    listing = f'<div class="facility-list">{"".join(cards)}</div>' if cards else ""
    if len(items) > len(shown):
        listing += f'<p style="color:var(--text-secondary);font-size:.85rem;">전체 {len(items):,}곳 중 {len(shown)}곳을 평가등급 순으로 표시합니다.</p>'
    stat_html = ('<ul style="line-height:1.8;font-size:.92rem;padding-left:20px;">' + "".join(f"<li>{g.esc(f)}</li>" for f in facts(items))
                 + "</ul>") if stats and items else ""
    faq = [
        ("바로 이용할 수 있나요?", "장기요양급여를 받으려면 국민건강보험공단의 장기요양등급 판정이 먼저 필요합니다. 신청과 상담은 공단(1577-1000)에서 할 수 있습니다."),
        ("평가등급은 무엇인가요?", "국민건강보험공단이 주기적으로 실시하는 정기평가 결과로 A가 가장 높습니다. 새로 지정됐거나 평가 대상이 아니었던 곳은 등급이 없습니다."),
        ("폐업한 곳이 있을 수 있나요?", "있을 수 있습니다. 공공데이터에 폐업 여부가 따로 없으므로 방문 전에 전화로 운영 중인지 확인하세요."),
    ]
    faq_html = "".join(f'<details style="margin-bottom:8px;"><summary style="font-weight:700;cursor:pointer;">{g.esc(q)}</summary><p>{g.esc(a)}</p></details>' for q, a in faq)
    html = f"""{g.header_html(title, desc[:155], rel, depth)}
<script src="{root}js/facility-render.js?v={g.JS_VERSION}"></script>
<section style="background:linear-gradient(135deg,#7C3AED 0%,#0D9488 100%);color:#fff;padding:32px 16px;">
  <div class="container">
    <nav class="breadcrumb" style="color:rgba(255,255,255,.7);margin-bottom:12px;">{nav}</nav>
    <h1 style="font-size:1.6rem;font-weight:800;">{g.esc(h1)}</h1>
  </div>
</section>
<div class="container" style="padding-top:20px">{g.ad_banner('ad-top')}</div>
<div class="container section">
  <div class="layout-with-sidebar">
    <div class="layout-main">
      <p style="line-height:1.8;">{g.esc(intro)}</p>
      {stat_html}
      {listing}
      {links}
      {g.guide_box('ltc')}
      <h2 class="section-title" style="margin-top:28px;">자주 묻는 질문</h2>
      {faq_html}
    </div>
    <aside><div class="sidebar-sticky">{g.ad_banner('ad-side')}</div></aside>
  </div>
</div>
{g.footer_html(root).replace("<footer", RELATED + chr(10) + "<footer", 1)}"""
    g.save_html(g.DOCS_DIR / rel, html)


def patch(path, block, anchor):
    s = path.read_text(encoding="utf-8")
    s = re.sub(re.escape(MARK_START) + ".*?" + re.escape(MARK_END), "", s, flags=re.S)
    if block and anchor in s:
        s = s.replace(anchor, MARK_START + block + MARK_END + anchor, 1)
    path.write_text(s, encoding="utf-8")


def run():
    regions = load()
    base_dir = g.DOCS_DIR / FOLDER
    for sido in regions:
        d = base_dir / sido
        if d.is_dir():
            for child in d.iterdir():
                if child.is_dir():
                    shutil.rmtree(child)
                elif child.stem in TYPES:
                    child.unlink()
    paths, count = [], Counter()

    def add(kind, rel, *args, **kw):
        page(rel, *args, **kw)
        paths.append(rel)
        count[kind] += 1

    top = f"../../../care-facility.html"
    for sido, sggus in sorted(regions.items()):
        sido_type = defaultdict(list)  # type -> [(시군구, n, 링크)]
        for sggu, items in sorted(sggus.items()):
            base = f"{FOLDER}/{sido}/{sggu}"
            crumbs = [("장기요양기관", top), (sido, "../index.html"), (sggu, f"../{quote(sggu)}.html")]
            by_type = {t: [i for i in items if type_of(i) == t] for t in TYPES}
            by_type = {t: v for t, v in by_type.items() if len(v) >= MIN_ITEMS}
            best = [i for i in items if i["gradeInfo"].get("grade") == "A"]
            dongs = defaultdict(list)
            for i in items:
                d = dong_of(i)
                if d:
                    dongs[d].append(i)
            dongs = {k: v for k, v in dongs.items() if len(v) >= MIN_ITEMS}
            ranked = sorted(dongs, key=lambda k: (-len(dongs[k]), k))

            type_links = [(t, len(v), f"{quote(t)}.html") for t, v in by_type.items()]
            if len(best) >= MIN_ITEMS:
                type_links.append(("평가 A등급", len(best), f"{quote('A등급')}.html"))
            dong_links = [(k, len(dongs[k]), f"{quote(k)}.html") for k in ranked]

            for t, lst in by_type.items():
                label, _, what = TYPES[t]
                sido_type[t].append((sggu, len(lst), f"{quote(sggu)}/{quote(t)}.html"))
                add("종류", f"{base}/{t}.html", crumbs + [(t, None)], f"{sggu} {label}",
                    f"{sido} {sggu} {label} {len(lst)}곳 - 평가등급·전화번호 | hosppass",
                    f"{sido} {sggu} {label} {len(lst)}곳. {names(lst, 3)} 등의 주소, 전화번호, 평가등급.",
                    f"{sido} {sggu}에는 {label} {len(lst)}곳이 있습니다. {what}입니다. {names(lst)} 등이 있습니다.",
                    lst, section(f"{sggu} 다른 종류", [x for x in type_links if x[0] != t]) + section(f"{sggu} 동네별 장기요양기관", dong_links[:60]))
            if len(best) >= MIN_ITEMS:
                add("A등급", f"{base}/A등급.html", crumbs + [("A등급", None)], f"{sggu} 평가 A등급 장기요양기관",
                    f"{sido} {sggu} A등급 요양원·요양센터 {len(best)}곳 | hosppass",
                    f"{sido} {sggu}에서 국민건강보험공단 평가 A등급을 받은 장기요양기관 {len(best)}곳의 주소와 전화번호.",
                    f"{sido} {sggu}에서 가장 최근 평가 결과가 A등급인 장기요양기관은 {len(best)}곳입니다. {names(best)} 등이 있습니다. 평가 시점과 급여종류를 함께 확인하세요.",
                    best, section(f"{sggu} 종류별", type_links[:-1]) + section(f"{sggu} 동네별 장기요양기관", dong_links[:60]))
            for d in ranked:
                lst = dongs[d]
                add("동", f"{base}/{d}.html", crumbs + [(d, None)], f"{sggu} {d} 요양원·요양센터",
                    f"{sido} {sggu} {d} 요양원·방문요양센터 {len(lst)}곳 | hosppass",
                    f"{sido} {sggu} {d} 장기요양기관 {len(lst)}곳. {names(lst, 3)} 등의 주소, 전화번호, 평가등급.",
                    f"{sido} {sggu} {d}에 있는 장기요양기관은 {len(lst)}곳입니다. {names(lst)} 등이 있습니다.",
                    lst, section(f"{sggu} 종류별", type_links) + section(f"{sggu} 다른 동네", [x for x in dong_links if x[0] != d][:40]))

            hub = base_dir / sido / f"{sggu}.html"
            if hub.exists():
                block = section(f"{sggu} 종류별로 보기", [(n, c, f"{quote(sggu)}/{u}") for n, c, u in type_links])
                block += section(f"{sggu} 동네별로 보기", [(n, c, f"{quote(sggu)}/{u}") for n, c, u in dong_links])
                patch(hub, block, '<div class="facility-list">')

        links = []
        for t, regs in sorted(sido_type.items(), key=lambda x: list(TYPES).index(x[0])):
            label, _, what = TYPES[t]
            total = sum(1 for v in sggus.values() for i in v if type_of(i) == t)
            links.append((t, total, f"{quote(t)}.html"))
            add("시도", f"{FOLDER}/{sido}/{t}.html", [("장기요양기관", "../../care-facility.html"), (sido, "index.html"), (t, None)],
                f"{sido} {label}", f"{sido} {label} {total:,}곳 - 시군구별 목록 | hosppass",
                f"{sido} {label} {total:,}곳을 시군구별로 확인하세요.",
                f"{sido}에는 {label} {total:,}곳이 있습니다. {what}입니다. 시군구를 고르면 기관별 평가등급과 연락처를 볼 수 있습니다.",
                [], section(f"시군구별 {label}", sorted(regs, key=lambda x: -x[1])), stats=False)
        hub = base_dir / sido / "index.html"
        if hub.exists():
            patch(hub, section(f"{sido} 종류별로 보기", links),
                  '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:8px;">')

    for p in base_dir.rglob("*.html"):
        s = p.read_text(encoding="utf-8")
        if "<!-- crosslinks-2026-11 -->" not in s and '<footer class="site-footer">' in s:
            p.write_text(s.replace("<footer", RELATED + "\n<footer", 1), encoding="utf-8")

    sm_path = g.DOCS_DIR / "sitemap.xml"
    sm = sm_path.read_text(encoding="utf-8")
    have = set(re.findall(r"<loc>([^<]+)</loc>", sm))
    lines = [f"  <url><loc>{g.SITE_URL}/{g._encode_url(p)}</loc><changefreq>monthly</changefreq><priority>0.6</priority></url>"
             for p in paths if f"{g.SITE_URL}/{g._encode_url(p)}" not in have]
    if lines:
        sm_path.write_text(sm.replace("\n</urlset>", "\n" + "\n".join(lines) + "\n</urlset>"), encoding="utf-8")
    print(f"  장기요양 {len(paths):,}개 {dict(count)}, 사이트맵 +{len(lines):,}")


if __name__ == "__main__":
    run()
