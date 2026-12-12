"""Read-only source locators for review paths that may limit audit evidence."""
import re


NUMBER = r"\d[\d_,]*"
IDENTIFIER = re.compile(r"\b[a-z_][\w-]*\b", re.IGNORECASE)
CUTOFF = re.compile(r"max|limit|budget|cap|cutoff|truncat", re.IGNORECASE)
DIMENSION = re.compile(r"bytes?|chars?|characters?|length|size|files?|documents?|forms?|pages?|lines?|entries|results?|findings?|count",
                       re.IGNORECASE)
READ_ARGUMENT = re.compile(r"\.read\(\s*([\w.]+)(?:\s*\+\s*1)?\s*\)")
BOUND = rf"(?:{NUMBER}|[\w.]*?(?:limit|cap|budget|max|count)[\w.]*)"
PREFIX = re.compile(rf"\[\s*0?\s*:\s*{BOUND}\s*\]|\.(?:slice|substring|substr)\(\s*0\s*,\s*{BOUND}\s*\)",
                    re.IGNORECASE)
LENGTH_CHECK = re.compile(rf"(?:\blen\(\s*[\w.]+\s*\)|\.(?:length|size)(?:\(\))?)\s*[<>]=?\s*{NUMBER}\b")
HEAD = re.compile(r"\bhead\s+(?:-[cn](?:\s|\d)|--(?:bytes|lines)(?:=|\s))")
TAKE = re.compile(rf"\b(?:islice\s*\(|(?:rg|grep)\s+[^\n]*?(?:-m\s*\d|--max-count\b)|LIMIT\s+{NUMBER}\b)")
UNIT = re.compile(rf"\b(?:{NUMBER}|one|two|three|four|five|ten)\s*(?:[kmgt]i?b|bytes?|chars?|characters?|"
                  r"files?|documents?|forms?|pages?|lines?|entries|results?|findings?)\b", re.IGNORECASE)
RESTRICTS = re.compile(r"\b(?:skip\w*|truncat\w*|omit\w*|reject\w*|limit\w*|cap\w*|first|only|stop\w*)\b", re.IGNORECASE)


def candidate_kind(line):
    if HEAD.search(line) or any(match[1][0].isdigit() or CUTOFF.search(match[1])
                               for match in READ_ARGUMENT.finditer(line)):
        return "bounded_read"
    if PREFIX.search(line):
        return "prefix_slice"
    if TAKE.search(line):
        return "bounded_selection"
    if LENGTH_CHECK.search(line) or (DIMENSION.search(line) and CUTOFF.search(line) and any(
        DIMENSION.search(token) and CUTOFF.search(token) for token in IDENTIFIER.findall(line)
    )):
        return "size_or_character_setting"
    if UNIT.search(line) and RESTRICTS.search(line):
        return "stated_limit"
    return None


class CoverageReview:
    def __init__(self, builder):
        self.builder = builder
        self.screened = []
        self.candidates = []

    def observe(self, row, file, path):
        if not row.get("text_candidate"):
            return
        data = self.builder.read_inventory_file(file, row)
        lines = self.builder.decoded_text(data).splitlines()
        self.screened.append({"path": path, "sha256": row["sha256"]})
        for number, line in enumerate(lines, 1):
            if kind := candidate_kind(line):
                self.candidates.append({"path": path, "line": number, "kind": kind})

    def result(self):
        return {"status": "advisory", "screened": sorted(self.screened, key=lambda row: row["path"]),
                "candidates": sorted(self.candidates, key=lambda row: (row["path"], row["line"]))}
