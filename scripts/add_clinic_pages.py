# -*- coding: utf-8 -*-
"""hosppass: 진료과 × 시도·시군구·읍면동 병의원 페이지.
generate_pages.py 마지막에 실행된다. 단독 실행도 가능(기존 페이지에는 링크 블록만, 여러 번 돌려도 같음).
의원·병원은 '그 과 전문의가 있거나 이름에 과목을 내건 곳'만 센다(진료과목을 여러 개 신고한 곳이 많아서)."""
import re
import shutil
from collections import defaultdict
from urllib.parse import quote

import generate_pages as g
from add_pharmacy_pages import label, section

MIN_SGGU, MIN_DONG = 3, 4
MAX_CARDS = 40
MARK_START, MARK_END = "<!-- clinic-links -->", "<!-- /clinic-links -->"
OUT = g.DOCS_DIR / "병원"
RELATED = (g.ROOT / "scripts" / "related.html").read_text(encoding="utf-8").strip()

DEPTS = ["내과", "소아청소년과", "정형외과", "이비인후과", "안과", "피부과", "산부인과", "비뇨의학과",
         "정신건강의학과", "신경외과", "가정의학과", "마취통증의학과", "재활의학과", "외과", "신경과", "성형외과"]
CATS = DEPTS + ["치과", "한의원"]
SHOW = {"소아청소년과": "소아과(소아청소년과)", "비뇨의학과": "비뇨기과(비뇨의학과)"}
NAME_HINT = {"소아청소년과": ("소아",), "비뇨의학과": ("비뇨",), "정신건강의학과": ("정신건강", "정신과"),
             "마취통증의학과": ("마취통증", "통증의학"), "재활의학과": ("재활의학",), "가정의학과": ("가정의학",), "외과": ()}
SKIP_TYPES = {"보건소", "보건지소", "보건진료소", "보건의료원", "조산원", "요양병원", "정신병원"}
NATIONAL = {"소아청소년과": "소아과", "비뇨의학과": "비뇨기과"}  # 진료과목/*.html 파일명


def specialists(h, cat):
    return next((d.get("specialist_cnt") or 0 for d in h.get("departments") or [] if d.get("name") == cat), 0)


def categories(h):
    cl = h.get("cl_nm") or ""
    if cl.startswith("치과"):
        return ["치과"]
    if cl.startswith("한"):
        return ["한의원"]
    if cl in SKIP_TYPES:
        return []
    listed = {d.get("name") for d in h.get("departments") or []}
    name = h.get("name") or ""
    return [c for c in DEPTS if c in listed and (specialists(h, c) or any(k in name for k in NAME_HINT.get(c, (c,))))]


def opened(h, day):
    v = (h.get("hours") or {}).get(day)
    return bool(v) and bool(v.get("start")) and v.get("start") != v.get("end")


def evening(h):
    return any(opened(h, d) and (h["hours"][d].get("end") or "") >= "20:00" for d in "월화수목금")


def facts(items, cat):
    out = []
    if cat in DEPTS:
        total = sum(specialists(h, cat) for h in items)
        if total:
            out.append(f"{cat} 전문의 수 합계: {total:,}명")
    for text, test in (("토요일 진료시간 등록", lambda h: opened(h, "토")), ("일요일 진료시간 등록", lambda h: opened(h, "일")),
                       ("평일 밤 8시 이후 진료", evening), ("주차 가능", lambda h: h.get("parking_available"))):
        n = sum(bool(test(h)) for h in items)
        if n:
            out.append(f"{text}: {n:,}곳")
    types = defaultdict(int)
    for h in items:
        types[h.get("cl_nm") or "기타"] += 1
    out.append("종별: " + ", ".join(f"{k} {v:,}곳" for k, v in sorted(types.items(), key=lambda x: -x[1])))
    none = sum(not h.get("hours") for h in items)
    if none:
        out.append(f"진료시간 미등록: {none:,}곳")
    return "".join(f"<li>{g.esc(x)}</li>" for x in out)


def order(items, cat):
    return sorted(items, key=lambda h: (-specialists(h, cat), not h.get("hours"), h.get("name") or ""))


def card(h, cat, root):
    # 해당 진료과 태그가 카드에 먼저 보이도록 순서를 바꾼다
    depts = sorted(h.get("departments") or [], key=lambda d: d.get("name") != cat)
    return g._facility_card_html(dict(h, departments=depts, transit=(h.get("transit") or [])[:1]), False, root)


def names(items, cat, n=4):
    return ", ".join(h["name"] for h in order(items, cat)[:n])


def page(rel, crumbs, h1, title, desc, intro, items, cat, links, source):
    depth = rel.count("/")
    root = "../" * depth
    nav = f'<a href="{root}index.html" style="color:rgba(255,255,255,.8)">홈</a>'
    for text, url in crumbs:
        nav += '<span class="sep">›</span>' + (f'<a href="{url}" style="color:rgba(255,255,255,.8)">{g.esc(text)}</a>' if url
                                              else f'<span style="color:#fff">{g.esc(text)}</span>')
    listing = stats = ""
    if items:
        shown = order(items, cat)[:MAX_CARDS]
        cards = [card(h, cat, root) for h in shown]
        if len(cards) > 20:
            cards.insert(20, g.ad_banner("ad-mid"))
        listing = f'<div class="facility-list">{"".join(cards)}</div>'
        if len(items) > len(shown):
            listing += f'<p style="color:var(--text-secondary);font-size:.85rem;">전체 {len(items):,}곳 중 {len(shown)}곳을 표시합니다(전문의 수·진료시간 등록 순).</p>'
        stats = f'<ul style="line-height:1.8;font-size:.92rem;padding-left:20px;">{facts(items, cat)}</ul>'
    faq = [("진료시간이 실제와 같나요?", f"건강보험심사평가원 자료({source})에 등록된 내용입니다. 휴진·점심시간·접수 마감은 달라질 수 있으니 방문 전에 전화로 확인하세요."),
           ("어떤 기준으로 모았나요?", "치과·한의원은 기관 종류로, 그 밖의 진료과는 해당 과 전문의가 있거나 병원 이름에 과목을 내건 의원·병원으로 모았습니다. 진료 실력이나 순위를 뜻하지 않습니다.")]
    faq_html = "".join(f'<details style="margin-bottom:8px;"><summary style="font-weight:700;cursor:pointer;">{g.esc(q)}</summary><p>{g.esc(a)}</p></details>' for q, a in faq)
    html = f"""{g.header_html(title, desc[:155], rel, depth)}
<script src="{root}js/facility-render.js?v={g.JS_VERSION}"></script>
<section style="background:linear-gradient(135deg,var(--primary) 0%,#0891B2 100%);color:#fff;padding:32px 16px;">
  <div class="container">
    <nav class="breadcrumb" style="color:rgba(255,255,255,.7);margin-bottom:12px;">{nav}</nav>
    <h1 style="font-size:1.6rem;font-weight:800;">🏥 {g.esc(h1)}</h1>
  </div>
</section>
<div class="container" style="padding-top:20px">{g.ad_banner('ad-top')}</div>
<div class="container section">
  <div class="layout-with-sidebar">
    <div class="layout-main">
      <p style="line-height:1.8;">{g.esc(intro)}</p>
      {stats}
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


def patch(path, block, anchor):
    if not path.exists():
        return
    s = path.read_text(encoding="utf-8")
    s = re.sub(re.escape(MARK_START) + ".*?" + re.escape(MARK_END), "", s, flags=re.S)
    if block and anchor in s:
        s = s.replace(anchor, MARK_START + block + MARK_END + anchor, 1)
    path.write_text(s, encoding="utf-8")


def run():
    data = g.load_json(g.DATA_DIR / "hospitals.json") or {}
    source = data.get("source") or "HIRA 전국 병의원 현황"
    regions = defaultdict(lambda: defaultdict(list))
    for h in data.get("items", []):
        if h.get("sido_nm") and h.get("sggu_nm"):
            regions[h["sido_nm"]][h["sggu_nm"]].append(h)
    if not regions:
        print("  병원 데이터 없음 - 진료과 페이지 건너뜀")
        return
    if OUT.is_dir():
        shutil.rmtree(OUT)
    paths = []

    def add(rel, *args):
        page(rel, *args, source)
        paths.append(rel)

    disp = lambda c: SHOW.get(c, c)
    by_cat_sido = defaultdict(list)  # cat -> [(시도, n, 링크)]

    for sido, sggus in sorted(regions.items()):
        sido_cat = defaultdict(list)      # cat -> [(시군구 표시, n, 링크)]
        sido_items = defaultdict(list)
        for sggu, items in sorted(sggus.items()):
            name = label(sido, sggu)
            base = f"병원/{sido}/{sggu}"
            by_cat = defaultdict(list)
            by_dong = defaultdict(lambda: defaultdict(list))
            for h in items:
                d = (h.get("emd_nm") or "").strip()
                for c in categories(h):
                    by_cat[c].append(h)
                    sido_items[c].append(h)
                    if d and not re.search(r"[/\\?#%]", d):
                        by_dong[d][c].append(h)
            cats = [c for c in CATS if len(by_cat[c]) >= MIN_SGGU]
            # 시군구 전체가 한 동에 몰려 있으면 시군구 페이지와 같으므로 동 페이지를 만들지 않는다
            dongs = {(d, c): lst for d, m in by_dong.items() for c, lst in m.items()
                     if len(lst) >= MIN_DONG and len(lst) < len(by_cat[c])}
            crumbs = [("병원", "../../index.html"), (sido, "../index.html"), (name, None)]
            cat_links = [(disp(c), len(by_cat[c]), f"{quote(c)}.html") for c in cats]

            for c in cats:
                lst = by_cat[c]
                sido_cat[c].append((name, len(lst), f"{quote(sggu)}/{quote(c)}.html"))
                dong_links = [(d, len(v), f"{quote(d)}-{quote(c)}.html")
                              for (d, cc), v in sorted(dongs.items(), key=lambda x: -len(x[1])) if cc == c]
                add(f"{base}/{c}.html", crumbs[:2] + [(name, None), (disp(c), None)], f"{name} {disp(c)}",
                    f"{sido} {name} {disp(c)} {len(lst):,}곳 - 진료시간·전화번호 | hosppass",
                    f"{sido} {name} {disp(c)} {len(lst):,}곳. {names(lst, c, 3)} 등의 진료시간과 전화번호.",
                    f"{sido} {name}의 {disp(c)}는 {len(lst):,}곳입니다. {names(lst, c)} 등의 진료시간·전화번호·위치를 확인하세요.",
                    lst, c, section(f"동네별 {c}", dong_links) + section(f"{name} 다른 진료과", [x for x in cat_links if x[0] != disp(c)]))

            for (d, c), lst in dongs.items():
                same_dong = [(disp(cc), len(v), f"{quote(d)}-{quote(cc)}.html") for (dd, cc), v in dongs.items() if dd == d and cc != c]
                near = [(dd, len(v), f"{quote(dd)}-{quote(c)}.html") for (dd, cc), v in sorted(dongs.items(), key=lambda x: -len(x[1]))
                        if cc == c and dd != d][:30]
                up = [(f"{name} 전체 {c}", len(by_cat[c]), f"{quote(c)}.html")] if c in cats else []
                add(f"{base}/{d}-{c}.html", crumbs[:2] + [(name, f"{quote(c)}.html"), (f"{d} {c}", None)], f"{name} {d} {disp(c)}",
                    f"{sido} {name} {d} {disp(c)} {len(lst)}곳 - 진료시간·전화번호 | hosppass",
                    f"{sido} {name} {d} {disp(c)} {len(lst)}곳. {names(lst, c, 3)} 등의 진료시간과 전화번호.",
                    f"{sido} {name} {d}에 있는 {disp(c)}는 {len(lst)}곳입니다. {names(lst, c)} 등의 진료시간·전화번호·위치를 확인하세요.",
                    lst, c, section(f"{d} 다른 진료과", same_dong) + section(f"{name} 다른 동네 {c}", near) + section(f"{name} 전체 보기", up))

            if cats:
                links = [(disp(c), len(by_cat[c]), f"../../병원/{quote(sido)}/{quote(sggu)}/{quote(c)}.html") for c in cats]
                patch(g.DOCS_DIR / "지역" / sido / f"{sggu}.html", section(f"{name} 진료과별 병원 목록", links),
                      '<div class="facility-list" id="facilityList">')

        for c in CATS:
            regions_c = sorted(sido_cat[c], key=lambda x: -x[1])
            if not regions_c:
                continue
            total = len(sido_items[c])
            by_cat_sido[c].append((sido, total, f"{quote(sido)}/{quote(c)}.html"))
            add(f"병원/{sido}/{c}.html", [("병원", "../index.html"), (sido, None), (disp(c), None)], f"{sido} {disp(c)}",
                f"{sido} {disp(c)} {total:,}곳 - 시군구별 목록 | hosppass",
                f"{sido} {disp(c)} {total:,}곳을 시군구별로 확인하세요.",
                f"{sido}의 {disp(c)}는 {total:,}곳입니다. 시군구를 고르면 병원 이름과 진료시간을 볼 수 있습니다.",
                [], c, section(f"시군구별 {c}", regions_c))
        cats_here = [(disp(c), len(sido_items[c]), f"{quote(c)}.html") for c in CATS if sido_cat[c]]
        add(f"병원/{sido}/index.html", [("병원", "../index.html"), (sido, None)], f"{sido} 진료과별 병원",
            f"{sido} 진료과별 병원 찾기 - 시군구·동네별 | hosppass", f"{sido}의 병원을 진료과와 지역별로 확인하세요.",
            f"{sido}의 병원을 진료과별로 정리했습니다. 진료과를 고른 뒤 시군구를 선택하세요.", [], "", section(f"{sido} 진료과", cats_here))

    all_sido = [(s, "", f"{quote(s)}/index.html") for s in sorted(regions)]
    blocks = "".join(section(f"지역별 {disp(c)}", by_cat_sido[c]) for c in CATS)
    add("병원/index.html", [("병원", None)], "진료과별 동네 병원 찾기", "진료과별 동네 병원 찾기 - 전국 시군구 | hosppass",
        "전국 병원을 진료과와 시도·시군구·동네별로 확인하세요.", "전국 병원을 진료과와 지역별로 정리했습니다.", [], "", blocks)

    for c in CATS:
        links = [(s, n, f"../병원/{u}") for s, n, u in by_cat_sido[c]]
        patch(g.DOCS_DIR / "진료과목" / f"{NATIONAL.get(c, c)}.html",
              '<div class="container" style="padding:24px 16px 0;">' + section(f"지역·동네별 {disp(c)} 목록", links) + "</div>",
              '<footer class="site-footer">')
    patch(g.DOCS_DIR / "hospital.html",
          '<div class="container" style="padding:24px 16px 0;">' + section("진료과·지역별 병원 목록", [(s, "", f"병원/{u}") for s, _, u in all_sido])
          + "</div>", '<footer class="site-footer">')

    sm_path = g.DOCS_DIR / "sitemap.xml"
    sm = sm_path.read_text(encoding="utf-8")
    prefix = f"{g.SITE_URL}/{quote('병원')}/"
    sm = re.sub(r"\n  <url><loc>" + re.escape(prefix) + r"[^\n]*</url>", "", sm)
    lines = [f"  <url><loc>{g.SITE_URL}/{g._encode_url(p)}</loc><changefreq>monthly</changefreq><priority>0.7</priority></url>" for p in paths]
    sm_path.write_text(sm.replace("\n</urlset>", "\n" + "\n".join(lines) + "\n</urlset>"), encoding="utf-8")
    print(f"  진료과 병원 페이지 {len(paths):,}개")


if __name__ == "__main__":
    run()
