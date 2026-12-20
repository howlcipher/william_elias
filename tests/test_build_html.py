import html
from html.parser import HTMLParser
import json
import re

import pytest
from scripts.build_html import (
    PROJECT_BADGES,
    SITE_DIR,
    education_meta,
    esc,
    get_valid_url,
    inject,
    render_education,
    render_evidence_index,
    render_hero,
    render_projects_supplement,
)
from scripts.generate_linkedin_banner import banner_markup
from scripts.generate_resume_pdf import load_config

def test_esc():
    assert esc("hello") == "hello"
    assert esc("<script>") == "&lt;script&gt;"
    assert esc('"quotes"') == "&quot;quotes&quot;"
    assert esc(None) == ""

def test_get_valid_url():
    assert get_valid_url("https://example.com") == "https://example.com"
    assert get_valid_url("http://test.org") == "http://test.org"
    assert get_valid_url("ftp://bad.com") is None
    assert get_valid_url("javascript:alert(1)") is None
    assert get_valid_url("/assets/resume.pdf", allow_relative=True) == "/assets/resume.pdf"

def test_inject_success():
    html = "<div><!-- BUILD:TEST:START -->old<!-- BUILD:TEST:END --></div>"
    res = inject(html, "TEST", "new")
    assert res == "<div><!-- BUILD:TEST:START -->new<!-- BUILD:TEST:END --></div>"

def test_inject_missing_marker():
    html = "<div>No marker here</div>"
    with pytest.raises(ValueError, match="Marker pair for TEST not found in HTML content"):
        inject(html, "TEST", "new")

def test_render_hero_uses_theme_aware_portrait_with_intrinsic_dimensions():
    personal = {
        "name": "William Elias",
        "photo": "assets/images/william-elias-profile-hoodie-dark.webp",
        "photoDark": "assets/images/william-elias-profile-hoodie-dark.webp",
        "photoLight": "assets/images/william-elias-profile-hoodie-light.webp",
    }

    hero = render_hero(personal)

    assert 'class="profile-module"><div class="profile-frame">' in hero
    assert 'class="profile-photo"' in hero
    assert 'src="assets/images/william-elias-profile-hoodie-dark.webp"' in hero
    assert 'data-photo-dark="assets/images/william-elias-profile-hoodie-dark.webp"' in hero
    assert 'data-photo-light="assets/images/william-elias-profile-hoodie-light.webp"' in hero
    assert 'width="512" height="512"' in hero
    assert 'alt="Portrait of William Elias"' in hero


def test_in_progress_is_shown_once_and_blank_years_stay_blank():
    masters = {
        "icon": "fa-user-graduate",
        "degree": "M.S. Cyber Defense (In Progress)",
        "school": "Dakota State University",
        "year": "",
    }
    bachelor = {
        "icon": "fa-university",
        "degree": "B.S. Information Technology",
        "school": "Colorado State University Global Campus",
        "year": "",
    }
    business = {
        "icon": "fa-graduation-cap",
        "degree": "B.B.A. Business Administration",
        "school": "Rochester College",
        "year": "",
    }
    ccna = {
        "icon": "fa-certificate",
        "degree": "CCNA (Previously Held)",
        "school": "Cisco Networking Academy",
        "year": "2014 - 2017",
    }

    assert education_meta(masters) == "Dakota State University"
    assert education_meta(bachelor) == "Colorado State University Global Campus"
    assert education_meta(business) == "Rochester College"
    assert education_meta(ccna) == "Cisco Networking Academy (2014 - 2017)"

    card = render_education([masters, bachelor, business])
    assert card.count("In Progress") == 1
    assert "<h3>M.S. Cyber Defense (In Progress)</h3>" in card
    assert "<p>Dakota State University</p>" in card
    assert "<p>Colorado State University Global Campus</p>" in card
    assert "<p>Rochester College</p>" in card


def test_linkedin_banner_uses_the_current_title():
    personal = load_config()["personal"]
    markup = banner_markup(personal)
    assert html.escape(personal["title"]) in markup
    assert html.escape(personal["tagline"]) in markup
    assert html.escape(personal["supporting"]) in markup
    assert "SOFTWARE // AUTOMATION" in markup
    assert "Software, DevOps" not in markup
    assert "DevOps &amp;" not in markup


def test_project_cards_render_canonical_ids():
    projects = [
        {"id": "project-howlplane", "name": "HowlPlane", "subtitle": "AI Control Plane"},
        {"id": "project-howlproof", "name": "HowlProof", "subtitle": "Software Verification"},
    ]
    from scripts.build_html import render_projects
    html_out = render_projects(projects)
    assert 'id="project-howlplane"' in html_out
    assert 'id="project-howlproof"' in html_out


def test_all_internal_anchors_in_index_html_resolve():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    index_html = (root / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'id=["\']([^"\']+)["\']', index_html))
    hrefs = re.findall(r'href=["\']#([^"\']+)["\']', index_html)
    assert len(hrefs) > 0
    missing = [target for target in set(hrefs) if target not in ids]
    assert not missing, f"Missing target element IDs in index.html for hrefs: {missing}"


class _EvidenceTableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headers = []
        self.rows = []
        self._in_thead = False
        self._in_tbody = False
        self._in_th = False
        self._in_td = False
        self._in_code = False
        self._current_row = None
        self._current_cell = []
        self._current_code = []
        self._current_th = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == "thead":
            self._in_thead = True
        elif tag == "tbody":
            self._in_tbody = True
        elif tag == "th" and self._in_thead:
            self._in_th = True
            self._current_th = []
        elif tag == "tr" and self._in_tbody:
            self._current_row = {"cells": [], "href": None, "code": None}
        elif tag == "td" and self._current_row is not None:
            self._in_td = True
            self._current_cell = []
        elif tag == "a" and self._in_td and self._current_row["href"] is None:
            self._current_row["href"] = attr_map.get("href")
        elif tag == "code" and self._in_td:
            self._in_code = True
            self._current_code = []

    def handle_endtag(self, tag):
        if tag == "thead":
            self._in_thead = False
        elif tag == "tbody":
            self._in_tbody = False
        elif tag == "th" and self._in_th:
            self._in_th = False
            self.headers.append("".join(self._current_th))
        elif tag == "code" and self._in_code:
            self._in_code = False
            self._current_row["code"] = "".join(self._current_code)
        elif tag == "td" and self._in_td:
            self._in_td = False
            self._current_row["cells"].append("".join(self._current_cell))
        elif tag == "tr" and self._current_row is not None:
            self.rows.append(self._current_row)
            self._current_row = None

    def handle_data(self, data):
        if self._in_th:
            self._current_th.append(data)
        if self._in_td:
            self._current_cell.append(data)
        if self._in_code:
            self._current_code.append(data)


def _load_resume_projects():
    resume = json.loads((SITE_DIR / "resume.json").read_text(encoding="utf-8"))
    return resume["projects"]


def _parse_evidence_table(table_html):
    parser = _EvidenceTableParser()
    parser.feed(table_html)
    parser.close()
    return parser


def test_evidence_index_repositories_match_project_links():
    projects = _load_resume_projects()
    linked_projects = [p for p in projects if get_valid_url(p.get("link"))]
    parsed = _parse_evidence_table(render_evidence_index(projects))

    assert parsed.headers == ["Repository", "Ecosystem Role", "Tech Stack"]
    assert len(parsed.rows) == len(linked_projects)

    for row, proj in zip(parsed.rows, linked_projects):
        expected_repo = proj["link"].rstrip("/").rsplit("/", 1)[-1]
        expected_role = PROJECT_BADGES.get(proj["id"], (None, ""))[1]
        assert len(row["cells"]) == 3
        assert row["code"] == expected_repo
        assert row["href"] == f"#{proj['id']}"
        assert row["cells"][1] == expected_role


def test_evidence_index_skips_projects_without_valid_link():
    projects = [
        {"id": "project-no-link", "tags": ["Python"]},
        {"id": "project-bad-link", "link": "javascript:alert(1)", "tags": ["Go"]},
        {
            "id": "project-howlframe",
            "link": "https://github.com/howlcipher/howlframe/",
            "tags": ["Go", "Compilers"],
        },
    ]
    parsed = _parse_evidence_table(render_evidence_index(projects))

    assert len(parsed.rows) == 1
    assert parsed.rows[0]["code"] == "howlframe"
    assert parsed.rows[0]["href"] == "#project-howlframe"
    assert parsed.rows[0]["cells"][1] == "Language & Runtime"
    assert parsed.rows[0]["cells"][2] == "Go, Compilers"


def test_evidence_index_stacks_match_project_tags():
    projects = _load_resume_projects()
    linked_projects = [p for p in projects if get_valid_url(p.get("link"))]
    parsed = _parse_evidence_table(render_evidence_index(projects))

    assert len(parsed.rows) == len(linked_projects)
    for row, proj in zip(parsed.rows, linked_projects):
        assert row["cells"][2] == ", ".join(proj.get("tags") or [])


def test_evidence_index_has_no_double_escaping():
    projects = _load_resume_projects()
    rendered_table = render_evidence_index(projects)
    rendered_supplement = render_projects_supplement(projects)
    index_html = (SITE_DIR / "index.html").read_text(encoding="utf-8")

    cells = re.findall(r"<td\b[^>]*>.*?</td>", rendered_table, re.DOTALL)
    assert cells
    for cell in cells:
        assert "&amp;amp;" not in cell

    assert "&amp;amp;" not in rendered_table
    assert "Language &amp; Runtime" in rendered_table
    assert "&amp;amp;" not in index_html

    assert "<summary>Independent Project Repository Index</summary>" in rendered_supplement
    assert "<summary>Independent Project Repository Index</summary>" in index_html
    assert "Test &amp; Verification Evidence" not in index_html
    assert "Test & Verification Evidence" not in index_html
    assert "Test Suite Index" not in index_html


def test_index_page_text_has_no_literal_amp_entity():
    index_html = (SITE_DIR / "index.html").read_text(encoding="utf-8")

    class _TextCollector(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.chunks = []

        def handle_data(self, data):
            self.chunks.append(data)

    parser = _TextCollector()
    parser.feed(index_html)
    parser.close()

    for chunk in parser.chunks:
        assert "&amp;" not in chunk, f"Found literal '&amp;' in rendered page text: {chunk!r}"
