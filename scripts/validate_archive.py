# -*- coding: utf-8 -*-
"""업로드 전 점검 — 회의록 파일 이름 규칙과 meta.json의 file 값이 실제 파일과 맞는지 확인한다.

실행 (저장소 루트에서):
    python3 scripts/validate_archive.py 2026-하반기
    python3 scripts/validate_archive.py 2027-상반기 2027-하반기
    python3 scripts/validate_archive.py          # meta.json이 있는 연도/반기 폴더 전부

점검 항목 (README.md "파일 이름 규칙" 참고):
    · 파일 이름 형식: YYYY-MM-DD_제N회_위원회_차수.md (같은 날 같은 위원회·차수가
      둘 이상일 때만 끝에 _2, _3 … 접미사)
    · 날짜 YYYY-MM-DD가 실제 달력에 있는 날인지
    · 파일 이름에 [임시], no, key, 공백이 없는지
    · 위원회가 README.md의 위원회 목록(6개 표기) 중 하나인지
    · 차수가 제1차 형식이거나 개원식·개회식인지
    · meta.json의 file 값과 실제 .md 파일이 1:1인지
      (meta에 있으나 없는 파일, meta에 없는 .md, 중복 file, file 값 누락)
    · meta.json의 date·hoegi·meeting(위원회)이 파일 이름과 맞는지

오류가 없으면 종료 코드 0, 하나라도 있으면 1.
표준 라이브러리만 사용합니다.
"""
import argparse
import datetime
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

FILENAME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}_제\d+회_([^_\s]+)_([^_\s]+?)(?:_([2-9]|\d{2,}))?\.md$"
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HOEGI_RE = re.compile(r"^제\d+회$")
CHASU_RE = re.compile(r"^제[1-9]\d*차$")
SPECIAL_CHASU = {"개원식", "개회식"}
FORBIDDEN_WORD_RE = re.compile(r"(?i)(?:^|[^a-z])(?:no|key)(?:[^a-z]|$)")
NON_MINUTES = {"INDEX.md", "README.md"}

# README.md의 "파일 이름 규칙" 표에서 위원회 목록을 읽는다. README를 못 읽을 때만 쓰는 기본값.
DEFAULT_COMMITTEES = [
    "본회의",
    "운영위원회",
    "행정문화위원회",
    "도시복지위원회",
    "예산결산특별위원회",
    "윤리특별위원회",
]

REPO_ROOT = Path(__file__).resolve().parent.parent

CATEGORIES = [
    ("name", "파일 이름 형식"),
    ("date", "날짜"),
    ("forbidden", "금지 문자열"),
    ("committee", "위원회"),
    ("chasu", "차수"),
    ("suffix", "중복 접미사"),
    ("meta", "meta.json"),
]


def load_committees(readme_path):
    """README.md의 '| 위원회 | ... |' 줄에서 위원회 표기 목록을 읽는다."""
    try:
        text = readme_path.read_text(encoding="utf-8")
    except OSError:
        return list(DEFAULT_COMMITTEES), "기본값(README.md 없음)"
    for line in text.splitlines():
        m = re.match(r"^\|\s*위원회\s*\|\s*(.+?)\s*\|", line)
        if not m:
            continue
        names = []
        for part in m.group(1).split(","):
            name = part.strip().strip("`").strip()
            if name:
                names.append(name)
        if names:
            return names, "README.md"
    return list(DEFAULT_COMMITTEES), "기본값(README.md에 위원회 목록 없음)"


def discover_folders():
    """저장소 안에서 meta.json이 있는 폴더를 찾는다 (연도/반기 아카이브 폴더)."""
    found = []
    for meta in sorted(REPO_ROOT.rglob("meta.json")):
        rel = meta.relative_to(REPO_ROOT)
        if any(part.startswith(".") for part in rel.parts):
            continue
        found.append(str(meta.parent))
    return found


def display_path(path):
    try:
        rel = os.path.relpath(path.resolve(), Path.cwd().resolve())
    except OSError:
        return str(path)
    return rel if not rel.startswith("..") else str(path)


def validate_folder(folder, committees):
    """폴더 하나를 점검해 (오류 목록, 통계)를 돌려준다. 오류는 (분류, 메시지) 튜플."""
    errors = []
    stats = {"md": 0, "meta": 0}

    def add(cat, msg):
        errors.append((cat, msg))

    if not folder.is_dir():
        add("meta", "폴더가 없습니다: %s" % display_path(folder))
        return errors, stats

    # 회의록 .md 파일 목록 (INDEX.md, README.md 제외)
    md_files = sorted(
        p.name
        for p in folder.iterdir()
        if p.is_file() and p.suffix == ".md" and p.name not in NON_MINUTES
    )
    stats["md"] = len(md_files)
    if not md_files:
        add("meta", "회의록 .md 파일이 없습니다")

    parsed = {}  # 파일명 -> (date, hoegi, committee, chasu, suffix)
    groups = defaultdict(list)  # (date, hoegi, committee, chasu) -> [(파일명, suffix)]

    for name in md_files:
        if re.search(r"\s", name):
            add("forbidden", "%s: 파일 이름에 공백이 있습니다" % name)
        if "[임시]" in name:
            add("forbidden", "%s: 파일 이름에 [임시]가 들어 있습니다" % name)
        if FORBIDDEN_WORD_RE.search(name):
            add("forbidden", "%s: 파일 이름에 바뀔 수 있는 값(no/key)이 들어 있습니다" % name)

        m = FILENAME_RE.match(name)
        if not m:
            add(
                "name",
                "%s: 파일 이름이 형식(YYYY-MM-DD_제N회_위원회_차수.md)과 다릅니다" % name,
            )
            continue

        date, hoegi, committee, chasu, suffix = (
            name[:10],
            "제%s회" % re.search(r"제(\d+)회", name).group(1),
            m.group(1),
            m.group(2),
            m.group(3),
        )
        parsed[name] = (date, hoegi, committee, chasu, suffix)

        # a) 날짜가 실제 달력에 있는지
        if not DATE_RE.match(date):
            add("date", "%s: 날짜 형식이 YYYY-MM-DD가 아닙니다" % name)
        else:
            try:
                datetime.date(int(date[:4]), int(date[5:7]), int(date[8:10]))
            except ValueError:
                add("date", "%s: 달력에 없는 날짜입니다" % name)

        # b) 위원회 이름이 정본 목록에 있는지
        if committee not in committees:
            add(
                "committee",
                "%s: 위원회 '%s'가 README 목록(%s)에 없습니다"
                % (name, committee, ", ".join(committees)),
            )

        # c) 차수 형식
        if not (CHASU_RE.match(chasu) or chasu in SPECIAL_CHASU):
            add(
                "chasu",
                "%s: 차수 '%s'가 '제1차' 형식도 개원식·개회식도 아닙니다" % (name, chasu),
            )

        groups[(date, hoegi, committee, chasu)].append((name, suffix))

    # d) _2, _3 … 접미사는 같은 날 같은 회기·위원회·차수 파일이 둘 이상일 때만
    for key, members in sorted(groups.items()):
        date, hoegi, committee, chasu = key
        label = "%s %s %s %s" % (date, hoegi, committee, chasu)
        if len(members) == 1:
            fname, suffix = members[0]
            if suffix is not None:
                add(
                    "suffix",
                    "%s: 같은 날 같은 회기·위원회·차수(%s) 파일이 1개뿐인데 _%s 접미사가 붙었습니다"
                    % (fname, label, suffix),
                )
            continue

        names = ", ".join(n for n, _ in members)
        bases = [n for n, s in members if s is None]
        sufs = sorted(int(s) for _, s in members if s is not None)
        expected = list(range(2, len(members) + 1))
        if len(bases) != 1:
            add(
                "suffix",
                "%s: 같은 날 같은 회기·위원회·차수(%s) 파일이 %d개인데 접미사 없는 기본 파일이 %d개입니다"
                % (names, label, len(members), len(bases)),
            )
        if sufs != expected:
            add(
                "suffix",
                "%s: 중복(%s) 접미사가 %s 여야 하는데 실제로는 %s 입니다"
                % (
                    names,
                    label,
                    ", ".join("_%d" % i for i in expected),
                    ", ".join("_%d" % i for i in sufs) or "없음",
                ),
            )

    # e) meta.json과 실제 파일 1:1 대조
    meta_path = folder / "meta.json"
    if not meta_path.is_file():
        add("meta", "meta.json 파일이 없습니다")
        return errors, stats

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        add("meta", "meta.json을 읽을 수 없습니다: %s" % exc)
        return errors, stats

    if not isinstance(meta, list):
        add("meta", "meta.json 최상위 값이 배열이 아닙니다")
        return errors, stats

    stats["meta"] = len(meta)
    file_values = []
    entry_by_file = {}
    for idx, entry in enumerate(meta):
        if not isinstance(entry, dict):
            add("meta", "meta.json %d번째 항목이 객체가 아닙니다" % (idx + 1))
            continue
        no = entry.get("no", "?")
        fname = entry.get("file")
        if not isinstance(fname, str) or not fname.strip():
            add("meta", "meta.json 항목 no=%s에 file 값이 없습니다" % no)
            continue
        file_values.append(fname)
        entry_by_file.setdefault(fname, []).append(entry)

    # 중복 file 값
    for fname, count in sorted(Counter(file_values).items()):
        if count > 1:
            nos = ", ".join(str(e.get("no", "?")) for e in entry_by_file[fname])
            add("meta", "meta.json에 같은 file 값이 %d번 나옵니다: %s (no: %s)" % (count, fname, nos))

    md_set = set(md_files)
    file_set = set(file_values)

    # meta에 있으나 실제 파일이 없는 경우
    for fname in sorted(file_set):
        if fname not in md_set:
            add("meta", "meta.json에 있으나 실제 파일이 없습니다: %s" % fname)

    # meta에 없는 .md 파일
    for name in md_files:
        if name not in file_set:
            add("meta", "meta.json에 없는 회의록 .md 파일입니다: %s" % name)

    # 파일 이름과 meta 항목의 date·hoegi·meeting(위원회) 대조
    for fname in sorted(file_set & md_set):
        if fname not in parsed:
            continue  # 이름 형식 오류는 위에서 이미 보고
        date, hoegi, committee, chasu, suffix = parsed[fname]
        for entry in entry_by_file[fname]:
            no = entry.get("no", "?")
            mdate = entry.get("date")
            if mdate and mdate != date:
                add(
                    "meta",
                    "%s: 파일 이름의 날짜(%s)와 meta.json date(%s, no=%s)가 다릅니다"
                    % (fname, date, mdate, no),
                )
            mhoegi = entry.get("hoegi")
            if mhoegi and mhoegi != hoegi:
                add(
                    "meta",
                    "%s: 파일 이름의 회기(%s)와 meta.json hoegi(%s, no=%s)가 다릅니다"
                    % (fname, hoegi, mhoegi, no),
                )
            meeting = entry.get("meeting")
            if isinstance(meeting, str) and meeting.strip():
                clean = re.sub(r"^\s*\[임시\]\s*", "", meeting).strip()
                if clean != committee:
                    add(
                        "meta",
                        "%s: 파일 이름의 위원회(%s)와 meta.json meeting(%s, no=%s)이 다릅니다"
                        % (fname, committee, meeting, no),
                    )

    return errors, stats


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="종로구의회 회의록 아카이브 업로드 전 점검 (파일 이름 규칙·meta.json 대조)"
    )
    parser.add_argument(
        "folders",
        nargs="*",
        help="점검할 폴더 (기본: meta.json이 있는 연도/반기 폴더 전부)",
    )
    args = parser.parse_args(argv)

    committees, source = load_committees(REPO_ROOT / "README.md")
    print("위원회 목록(%s): %s" % (source, ", ".join(committees)))

    if args.folders:
        folders = [Path(p) for p in args.folders]
    else:
        folders = [Path(p) for p in discover_folders()]
    if not folders:
        print("점검할 폴더가 없습니다 (meta.json이 있는 폴더를 찾지 못했습니다).", file=sys.stderr)
        return 1

    total_errors = 0
    total_md = 0
    total_meta = 0
    print()

    for folder in folders:
        errors, stats = validate_folder(folder, committees)
        total_errors += len(errors)
        total_md += stats["md"]
        total_meta += stats["meta"]

        cat_counts = Counter(cat for cat, _ in errors)
        print("[%s]" % display_path(folder))
        print("  회의록 .md: %d개, meta.json: %d건" % (stats["md"], stats["meta"]))
        print("  오류: %d건" % len(errors))
        if errors:
            print(
                "  분류별: "
                + " · ".join("%s %d" % (label, cat_counts.get(cat, 0)) for cat, label in CATEGORIES)
            )
            for cat, msg in errors:
                print("  - %s" % msg)
            print("  결과: 실패")
        else:
            print("  결과: 통과")
        print()

    print(
        "전체: 폴더 %d개 · 회의록 %d개 · meta.json %d건 · 오류 %d건 → %s"
        % (len(folders), total_md, total_meta, total_errors, "통과" if total_errors == 0 else "실패")
    )
    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
