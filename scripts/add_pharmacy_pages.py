# -*- coding: utf-8 -*-
"""hosppass: 약국 전용 페이지(시도·시군구·읍면동)와 일요일·심야·공휴일 영업 약국 페이지.
generate_pages.py 마지막에 실행된다. 단독 실행도 가능(기존 페이지에는 링크 블록만, 여러 번 돌려도 같음)."""
import json
import re
import shutil
from collections import defaultdict
from datetime import date
from urllib.parse import quote

import generate_pages as g

MIN_ITEMS = 3
MAX_CARDS = 200
MARK_START, MARK_END = "<!-- pharmacy-links -->", "<!-- /pharmacy-links -->"
OUT = g.DOCS_DIR / "약국"
RELATED = (g.ROOT / "scripts" / "related.html").read_text(encoding="utf-8").strip()
ASOF = date.fromtimestamp((g.DATA_DIR / "pharmacy_hours.json").stat().st_mtime).isoformat()
CITIES = ("수원", "성남", "안양", "안산", "고양", "용인", "청주", "천안", "전주", "포항", "창원", "부천")


def opened(h, day):
    v = (h or {}).get(day)
    return bool(v) and v["start"] != v["end"]


def late(h):
    return any(opened(h, d) and (h[d]["end"] >= "22:00" or h[d]["end"] < h[d]["start"]) for d in "월화수목금")


# slug => (표시, 판정, 설명)
FILTERS = {
    "일요일": ("일요일 영업 약국", lambda h: opened(h, "일"), "일요일 영업시간이 등록된"),
    "심야": ("심야(밤 10시 이후) 약국", late, "평일 밤 10시 이후까지 영업시간이 등록된"),
    "공휴일": ("공휴일 영업 약국", lambda h: opened(h, "공휴일"), "공휴일 영업시간이 등록된"),
}


def label(sido, sggu):
    if sggu.startswith(sido) and len(sggu) > len(sido) + 1:
        sggu = sggu[len(sido):]
    for c in CITIES:
        if sggu.startswith(c) and sggu.endswith("구") and len(sggu) > len(c) + 1:
            return f"{c}시 {sggu[len(c):]}"
    return sggu


def card(item, root):
    html = g._facility_card_html(item, True, root)
    h = item.get("hours") or {}
    if opened(h, "공휴일"):
        extra = f'· 공휴일 {h["공휴일"]["start"]}~{h["공휴일"]["end"]} '
        html = html.replace('<span style="margin-left:6px;color:var(--warning)', extra + '<span style="margin-left:6px;color:var(--warning)', 1)
    return html


def chips(pairs):
    return ('<div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 20px;">'
            + "".join(f'<a href="{u}" class="tab-btn">{g.esc(n)} <b>{v}</b></a>' for n, v, u in pairs) + "</div>")


def section(title, pairs):
    return f'<h2 class="section-title">{g.esc(title)}</h2>' + chips(pairs) if pairs else ""


def facts(items):
    out = []
    for name, (_, test, _) in FILTERS.items():
        n = sum(test(i.get("hours")) for i in items)
        out.append(f"{ {'일요일': '일요일 영업', '심야': '평일 밤 10시 이후 영업', '공휴일': '공휴일 영업'}[name] }: {n}곳")
    sat = sum(opened(i.get("hours"), "토") for i in items)
    out.append(f"토요일 영업: {sat}곳")
    none = sum(not i.get("hours") for i in items)
    if none:
        out.append(f"영업시간 미등록: {none}곳")
    return out


def page(rel, crumbs, h1, title, desc, intro, items, links, stats=True):
    depth = rel.count("/")
    root = "../" * depth
    nav = f'<a href="{root}index.html" style="color:rgba(255,255,255,.8)">홈</a>'
    for text, url in crumbs:
        nav += '<span class="sep">›</span>' + (f'<a href="{url}" style="color:rgba(255,255,255,.8)">{g.esc(text)}</a>' if url
                                              else f'<span style="color:#fff">{g.esc(text)}</span>')
    shown = sorted(items, key=lambda i: i.get("name", ""))[:MAX_CARDS]
    cards = [card(i, root) for i in shown]
    if len(cards) > 30:
        cards.insert(30, g.ad_banner("ad-mid"))
    listing = f'<div class="facility-list">{"".join(cards)}</div>' if cards else ""
    if len(items) > len(shown):
        listing += f'<p style="color:var(--text-secondary);font-size:.85rem;">전체 {len(items):,}곳 중 {len(shown)}곳을 표시합니다. 아래 동네별 목록에서 나머지를 확인하세요.</p>'
    stat_html = ('<ul style="line-height:1.8;font-size:.92rem;padding-left:20px;">' + "".join(f"<li>{g.esc(f)}</li>" for f in facts(items))
                 + "</ul>") if stats and items else ""
    faq = [
        ("표시된 영업시간대로 문을 여나요?", f"국립중앙의료원에 등록된 시간({ASOF} 수집)입니다. 명절·공휴일과 당번 일정은 달라질 수 있으니 방문 전에 전화로 확인하세요."),
        ("지금 문 연 약국이 없으면 어떻게 하나요?", "해열진통제·감기약·소화제 등 일부 안전상비의약품은 지정된 편의점에서 살 수 있습니다. 증상이 심하면 119에 상담하거나 응급실을 이용하세요."),
    ]
    faq_html = "".join(f'<details style="margin-bottom:8px;"><summary style="font-weight:700;cursor:pointer;">{g.esc(q)}</summary><p>{g.esc(a)}</p></details>' for q, a in faq)
    html = f"""{g.header_html(title, desc[:155], rel, depth)}
<script src="{root}js/facility-render.js?v={g.JS_VERSION}"></script>
<section style="background:linear-gradient(135deg,var(--primary) 0%,#0891B2 100%);color:#fff;padding:32px 16px;">
  <div class="container">
    <nav class="breadcrumb" style="color:rgba(255,255,255,.7);margin-bottom:12px;">{nav}</nav>
    <h1 style="font-size:1.6rem;font-weight:800;">💊 {g.esc(h1)}</h1>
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
      <h2 class="section-title" style="margin-top:28px;">자주 묻는 질문</h2>
      {faq_html}
    </div>
    <aside><div class="sidebar-sticky">{g.ad_banner('ad-side')}</div></aside>
  </div>
</div>
{g.footer_html(root).replace("<footer", RELATED + chr(10) + "<footer", 1)}"""
    g.save_html(g.DOCS_DIR / rel, html)


def names(items, n=4):
    return ", ".join(i["name"] for i in sorted(items, key=lambda i: i.get("name", ""))[:n])


def patch(path, block, anchor):
    s = path.read_text(encoding="utf-8")
    s = re.sub(re.escape(MARK_START) + ".*?" + re.escape(MARK_END), "", s, flags=re.S)
    if block and anchor in s:
        s = s.replace(anchor, MARK_START + block + MARK_END + anchor, 1)
    path.write_text(s, encoding="utf-8")


def load():
    items = (g.load_json(g.DATA_DIR / "pharmacies.json") or {}).get("items", [])
    hours = g.load_json(g.DATA_DIR / "pharmacy_hours.json") or {}
    regions = defaultdict(lambda: defaultdict(list))
    for p in items:
        if not p.get("sido_nm") or not p.get("sggu_nm"):
            continue
        p = dict(p, hours=hours.get(p.get("ykiho")))
        regions[p["sido_nm"]][p["sggu_nm"]].append(p)
    return regions


def run():
    regions = load()
    if OUT.is_dir():
        shutil.rmtree(OUT)
    paths = []

    def add(rel, *args, **kw):
        page(rel, *args, **kw)
        paths.append(rel)

    sido_filter = defaultdict(list)  # (sido, filter) -> [(시군구 표시, n, 링크)]
    for sido, sggus in sorted(regions.items()):
        for sggu, items in sorted(sggus.items()):
            name = label(sido, sggu)
            base = f"약국/{sido}/{sggu}"
            dongs = defaultdict(list)
            for p in items:
                d = (p.get("emd_nm") or "").strip()
                if d and "/" not in d:
                    dongs[d].append(p)
            dongs = {k: v for k, v in dongs.items() if len(v) >= MIN_ITEMS}
            ranked = sorted(dongs, key=lambda k: (-len(dongs[k]), k))
            lists = {f: [p for p in items if test(p.get("hours"))] for f, (_, test, _) in FILTERS.items()}
            lists = {f: v for f, v in lists.items() if len(v) >= MIN_ITEMS}
            dong_links = [(k, len(dongs[k]), f"{quote(k)}.html") for k in ranked]
            filter_links = [(FILTERS[f][0], len(v), f"{quote(f)}.html") for f, v in lists.items()]
            crumbs = [("약국", "../../index.html"), (sido, "../index.html")]

            for d in ranked:
                lst = dongs[d]
                add(f"{base}/{d}.html", crumbs + [(name, "index.html"), (d, None)], f"{name} {d} 약국",
                    f"{sido} {name} {d} 약국 {len(lst)}곳 - 영업시간·전화번호 | hosppass",
                    f"{sido} {name} {d} 약국 {len(lst)}곳의 요일별 영업시간과 전화번호. {names(lst, 3)} 등.",
                    f"{sido} {name} {d}에 있는 약국은 {len(lst)}곳입니다. {names(lst)} 등의 요일별 영업시간과 연락처를 확인하세요.",
                    lst, section(f"{name} 조건별 약국", filter_links)
                    + section(f"{name} 다른 동네 약국", [x for x in dong_links if x[0] != d][:40]))

            for f, lst in lists.items():
                title, _, what = FILTERS[f]
                sido_filter[(sido, f)].append((name, len(lst), f"{quote(sggu)}/{quote(f)}.html"))
                add(f"{base}/{f}.html", crumbs + [(name, "index.html"), (title, None)], f"{name} {title}",
                    f"{sido} {name} {title} {len(lst)}곳 - 영업시간·전화번호 | hosppass",
                    f"{sido} {name} {title} {len(lst)}곳. {names(lst, 3)} 등의 영업시간과 전화번호.",
                    f"{sido} {name}에서 {what} 약국은 {len(lst)}곳입니다. {names(lst)} 등이 있습니다. 문 닫았을 수 있으니 전화로 확인한 뒤 방문하세요.",
                    lst, section(f"{name} 다른 조건", [x for x in filter_links if x[0] != title])
                    + section(f"{name} 동네별 약국", dong_links[:60]), stats=False)

            add(f"{base}/index.html", crumbs + [(name, None)], f"{sido} {name} 약국",
                f"{sido} {name} 약국 {len(items)}곳 - 일요일·심야 영업시간 | hosppass",
                f"{sido} {name} 약국 {len(items)}곳의 요일별 영업시간. 일요일·심야·공휴일 영업 약국과 동네별 목록.",
                f"{sido} {name}의 약국은 {len(items)}곳입니다. 동네나 영업 조건을 고르면 해당하는 약국만 볼 수 있습니다.",
                items, section(f"{name} 조건별 약국", filter_links) + section(f"{name} 동네별 약국", dong_links))

            hub = g.DOCS_DIR / "지역" / sido / f"{sggu}.html"
            if hub.exists():
                links = [(f"{name} 전체 약국", len(items), f"../../약국/{quote(sido)}/{quote(sggu)}/index.html")]
                links += [(FILTERS[f][0], len(v), f"../../약국/{quote(sido)}/{quote(sggu)}/{quote(f)}.html") for f, v in lists.items()]
                patch(hub, section(f"{name} 약국 바로가기", links), '<div class="facility-list" id="facilityList">')

    sido_links = []
    for sido, sggus in sorted(regions.items()):
        all_items = [p for v in sggus.values() for p in v]
        sggu_links = [(label(sido, s), len(v), f"{quote(s)}/index.html") for s, v in sorted(sggus.items(), key=lambda x: -len(x[1]))]
        filters = []
        for f, (title, test, what) in FILTERS.items():
            regions_f = sorted(sido_filter[(sido, f)], key=lambda x: -x[1])
            if not regions_f:
                continue
            total = sum(test(p.get("hours")) for p in all_items)
            filters.append((title, total, f"{quote(f)}.html"))
            add(f"약국/{sido}/{f}.html", [("약국", "../index.html"), (sido, "index.html"), (title, None)], f"{sido} {title}",
                f"{sido} {title} {total:,}곳 - 시군구별 목록 | hosppass",
                f"{sido} {title} {total:,}곳을 시군구별로 확인하세요.",
                f"{sido}에서 {what} 약국은 {total:,}곳입니다. 시군구를 고르면 약국 이름과 영업시간을 볼 수 있습니다.",
                [], section(f"시군구별 {title}", regions_f), stats=False)
        add(f"약국/{sido}/index.html", [("약국", "../index.html"), (sido, None)], f"{sido} 약국",
            f"{sido} 약국 {len(all_items):,}곳 - 시군구별 영업시간 | hosppass",
            f"{sido} 약국 {len(all_items):,}곳. 시군구별 목록과 일요일·심야·공휴일 영업 약국.",
            f"{sido}의 약국은 {len(all_items):,}곳입니다. 시군구를 고르거나 영업 조건으로 찾아보세요.",
            [], section(f"{sido} 조건별 약국", filters) + section("시군구별 약국", sggu_links), stats=False)
        sido_links.append((sido, len(all_items), f"{quote(sido)}/index.html"))
    total = sum(n for _, n, _ in sido_links)
    add("약국/index.html", [("약국", None)], "전국 약국 영업시간",
        f"전국 약국 {total:,}곳 - 일요일·심야·공휴일 영업 | hosppass",
        f"전국 약국 {total:,}곳의 요일별 영업시간을 시도·시군구·동네별로 확인하세요.",
        f"전국 약국 {total:,}곳을 시도와 동네별로 정리했습니다.", [], section("시도별 약국", sido_links), stats=False)

    patch(g.DOCS_DIR / "pharmacy.html",
          '<div class="container" style="padding:24px 16px 0;">' + section("지역·동네별 약국 목록", [(s, n, f"약국/{u}") for s, n, u in sido_links])
          + "</div>", '<footer class="site-footer">')

    for p in g.DOCS_DIR.rglob("*.html"):
        s = p.read_text(encoding="utf-8")
        if "<!-- crosslinks-2026-11 -->" not in s and '<footer class="site-footer">' in s:
            p.write_text(s.replace("<footer", RELATED + "\n<footer", 1), encoding="utf-8")

    sm_path = g.DOCS_DIR / "sitemap.xml"
    sm = sm_path.read_text(encoding="utf-8")
    prefix = f"{g.SITE_URL}/{quote('약국')}/"
    sm = re.sub(r"\n  <url><loc>" + re.escape(prefix) + r"[^\n]*</url>", "", sm)
    lines = [f"  <url><loc>{g.SITE_URL}/{g._encode_url(p)}</loc><changefreq>weekly</changefreq><priority>0.7</priority></url>" for p in paths]
    sm_path.write_text(sm.replace("\n</urlset>", "\n" + "\n".join(lines) + "\n</urlset>"), encoding="utf-8")
    print(f"  약국 페이지 {len(paths):,}개")


if __name__ == "__main__":
    run()
