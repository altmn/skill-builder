"""Read-only source locators for review paths that may limit audit evidence."""
import re


SOURCE_SUFFIXES = frozenset({
    ".bash", ".c", ".cs", ".go", ".java", ".js", ".json", ".jsx", ".mjs", ".md", ".mdx",
    ".pl", ".ps1", ".py", ".rb", ".rs", ".sh", ".swift", ".toml", ".ts", ".tsx", ".txt",
    ".yaml", ".yml", ".zsh",
})
NUMBER = r"\d[\d_,]*"
IDENTIFIER = re.compile(r"\b[a-z_][\w-]*\b", re.IGNORECASE)
CUTOFF = re.compile(r"max|limit|budget|cap|cutoff|truncat", re.IGNORECASE)
DIMENSION = re.compile(r"bytes?|chars?|characters?|length|size", re.IGNORECASE)
READ_ARGUMENT = re.compile(r"\.read\(\s*([\w.]+)(?:\s*\+\s*1)?\s*\)")
PREFIX = re.compile(rf"\[\s*0?\s*:\s*{NUMBER}\s*\]|\.(?:slice|substring|substr)\(\s*0\s*,\s*{NUMBER}\s*\)")
LENGTH_CHECK = re.compile(rf"(?:\blen\(\s*[\w.]+\s*\)|\.(?:length|size)(?:\(\))?)\s*[<>]=?\s*{NUMBER}\b")
HEAD = re.compile(r"\bhead\s+(?:-[cn](?:\s|\d)|--(?:bytes|lines)(?:=|\s))")
UNIT = re.compile(rf"\b{NUMBER}\s*(?:[kmgt]i?b|bytes?|chars?|characters?)\b", re.IGNORECASE)
RESTRICTS = re.compile(r"\b(?:skip\w*|truncat\w*|omit\w*|reject\w*|limit\w*|cap\w*|first|stop\w*)\b", re.IGNORECASE)


def candidate_kind(line):
    if HEAD.search(line) or any(match[1][0].isdigit() or CUTOFF.search(match[1])
                               for match in READ_ARGUMENT.finditer(line)):
        return "bounded_read"
    if PREFIX.search(line):
        return "prefix_slice"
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
        if not row.get("text_candidate") or (file.suffix and file.suffix.lower() not in SOURCE_SUFFIXES):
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
