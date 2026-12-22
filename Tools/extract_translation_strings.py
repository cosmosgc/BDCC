#!/usr/bin/env python3
"""
Extract user-facing strings from the BDCC source without running the game.

The extractor focuses on:
  - say(), addButton(), addOption() and addMessage() calls in GDScript;
  - text/tooltip/description assignments in GDScript;
  - visible text properties in .tscn files.

It merges the results into the existing AutoTranslation JSON, preserving any
translations already present in translationCache.
"""

import argparse
import ast
import json
import re
from pathlib import Path


VISIBLE_SCENE_PROPERTIES = {
    "roomName",
    "roomDescription",
    "blindRoomDescription",
    "ActionName",
    "ActionTooltip",
    "text",
    "bbcode_text",
    "hint_tooltip",
    "myTooltipDesc",
    "dialog_text",
    "window_title",
    "placeholder_text",
}

CALL_ARGUMENTS = {
    "say": 1,
    "sayn": 1,
    "saynn": 1,
    "sayMale": 1,
    "sayFemale": 1,
    "sayAndro": 1,
    "sayOther": 1,
    "sayPlayer": 1,
    "sayAppend": 1,
    "sayPresenter": 1,
    "saySlave": 1,
    "addButton": 2,
    "addButtonAt": 2,
    "addButtonUnlessLate": 2,
    "addButtonWithChecks": 2,
    "addDisabledButton": 2,
    "addDisabledButtonAt": 2,
    "addExtraButton": 2,
    "addExtraButtonAt": 2,
    "addOption": 2,
    "addAction": 4,
    "addMessage": 1,
    "addLog": 2,
    "setLocName": 1,
    "setLocationName": 1,
    "showAlert": 1,
    "showMessage": 1,
    "showDevCommentary": 1,
    "doPrint": 1,
    "addText": 1,
    "addTextRaw": 1,
    "addTextPick": 1,
    "addTextRawPick": 1,
}

# Explicit indices prevent internal action/state IDs from becoming translations.
CALL_INDICES = {
    "addButtonAt": (1, 2),
    "addDisabledButtonAt": (1, 2),
    "addExtraButtonAt": (1, 2),
    "addButtonWithChecksAt": (1, 2),
    "addAction": (2, 3),
    "sayChar": (1,),
    "sayAsCharacter": (1,),
    "showTooltip": (1, 2),
    "setTooltipText": (1, 2),
}
for name, indices in CALL_INDICES.items():
    CALL_ARGUMENTS.setdefault(name, max(indices) + 1)

ASSIGNMENT_NAMES = {
    "text",
    "tooltip",
    "description",
    "dialog_text",
    "bbcode_text",
    "placeholder_text",
    "window_title",
}
VISIBLE_GETTERS = {
    "getVisibleName", "getVisibleDescription", "getDescription",
    "getEffectName", "getEffectDesc", "getTooltip", "getDevCommentary",
}
VISIBLE_FIELDS = {"name", "text", "desc", "description", "tooltip", "label", "title"}

STRING_RE = re.compile(r"""(["'])(?:\\.|(?!\1).)*\1""", re.DOTALL)
CALL_RE = re.compile(
    r"(?<![A-Za-z0-9_])(" + "|".join(CALL_ARGUMENTS) + r")\s*\("
)


def decode_literal(value: str):
    try:
        decoded = ast.literal_eval(value)
    except (SyntaxError, ValueError):
        return None
    return decoded if isinstance(decoded, str) else None


def string_literals(value: str):
    for match in STRING_RE.finditer(value):
        decoded = decode_literal(match.group(0))
        if decoded is not None:
            yield decoded


def split_arguments(value: str):
    result = []
    start = 0
    level = 0
    quote = None
    escaped = False
    for index, char in enumerate(value):
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
        elif char in "([{":
            level += 1
        elif char in ")]}":
            level -= 1
        elif char == "," and level == 0:
            result.append(value[start:index])
            start = index + 1
    result.append(value[start:])
    return result


def call_body(text: str, open_position: int):
    level = 1
    quote = None
    escaped = False
    for index in range(open_position + 1, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
        elif char == "(":
            level += 1
        elif char == ")":
            level -= 1
            if level == 0:
                return text[open_position + 1:index]
    return None


def bracket_body(text: str, open_position: int):
    level = 0
    quote = None
    escaped = False
    for index in range(open_position, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
        elif char == "[":
            level += 1
        elif char == "]":
            level -= 1
            if level == 0:
                return text[open_position + 1:index]
    return None


def looks_like_text(value: str, forced=False):
    value = value.strip()
    if not value or not re.search(r"[A-Za-zÀ-ÿ]", value):
        return False
    if re.match(
        r"(?:func\s+|var\s+|return\s+|if\s*\(|"
        r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?\s*\([^)\n]*\)\s*;?$)",
        value,
    ):
        return False
    if value.startswith(("res://", "user://", "http://", "https://")):
        return False
    if value.endswith((".gd", ".tscn", ".png", ".json", ".txt", ".pck")):
        return False
    if forced:
        return True
    if " " in value or "\n" in value or re.search(r"[.!?,:;()[\]]", value):
        return True
    # Keep simple visible labels, but discard code identifiers and resource IDs.
    return value in {
        "Back",
        "Cancel",
        "Continue",
        "Leave",
        "Save",
        "Load",
        "Attack",
        "Fight",
        "Inventory",
        "Submit",
        "Use",
        "Yes",
        "No",
    }


def collect_scene_strings(path: Path):
    found = set()
    text = path.read_text(encoding="utf-8")
    properties = "|".join(map(re.escape, VISIBLE_SCENE_PROPERTIES))
    for match in re.finditer(r"(?m)^[ \t]*(?:" + properties + r")[ \t]*=[ \t]*", text):
        literal = STRING_RE.match(text, match.end())
        if literal:
            value = decode_literal(literal.group())
            if value is None:
                # Godot scene strings may contain literal newlines.
                value = decode_literal(literal.group().replace("\n", r"\n"))
            if value is not None and looks_like_text(value, forced=True):
                found.add(value)
    return found


def collect_gd_strings(path: Path):
    text = path.read_text(encoding="utf-8")
    found = set()
    # Keep offsets while hiding comments and literal contents from call matching.
    lexical = re.compile(STRING_RE.pattern + r"|#[^\n]*", re.DOTALL)
    code = lexical.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)
    text = lexical.sub(lambda m: " " * len(m.group()) if m.group().startswith("#") else m.group(), text)

    for match in CALL_RE.finditer(code):
        body = call_body(text, match.end() - 1)
        if body is None:
            continue
        arguments = split_arguments(body)
        name = match.group(1)
        indices = CALL_INDICES.get(name, range(CALL_ARGUMENTS[name]))
        for index in indices:
            if index >= len(arguments):
                continue
            argument = arguments[index]
            for value in string_literals(argument):
                if looks_like_text(value, forced=True):
                    found.add(value)

    assignment_re = re.compile(
        r'(?<!\w)(?:' + "|".join(ASSIGNMENT_NAMES | VISIBLE_SCENE_PROPERTIES)
        + r')\b\s*(?::\s*\w+\s*)?(?:\+?=)(?!=)\s*(.+)$'
    )
    for line, masked in zip(text.splitlines(), code.splitlines()):
        match = assignment_re.search(line)
        if not match or not masked[match.start():match.start(1)].strip():
            continue
        for value in string_literals(match.group(1)):
            if looks_like_text(value, forced=True):
                found.add(value)

    # Item/skill/perk descriptions and visible names are commonly returned
    # directly instead of being assigned to a text property.  These values are
    # user-facing too, but were previously absent from the static report.
    function_name = ""
    for line, masked in zip(text.splitlines(), code.splitlines()):
        declaration = re.match(r"^\s*(?:static\s+)?func\s+(\w+)\s*\(", masked)
        if declaration:
            function_name = declaration.group(1)
        if not re.match(r"^\s*return\s+", line):
            continue
        for value in string_literals(line):
            if looks_like_text(value, forced=function_name in VISIBLE_GETTERS):
                found.add(value)
    # Literal dictionary labels, including multiline values. Require a direct
    # string value, so dictionary lookups and internal IDs are not traversed.
    field_pattern = re.compile(
        r"""(?m)^[ \t]*["']?(""" + "|".join(sorted(VISIBLE_FIELDS))
        + r""")["']?\s*[:=]\s*"""
    )
    for match in field_pattern.finditer(text):
        literal = STRING_RE.match(text, match.end())
        if literal:
            value = decode_literal(literal.group())
            if value is not None and looks_like_text(value, forced=True):
                found.add(value)

    # User-facing alternatives are often stored in multiline arrays and selected
    # later by RNG.pick. Collect direct choice arrays and arrays assigned to a
    # local variable that is subsequently picked. Restricting this to choice
    # arrays avoids translating arbitrary strings embedded in source examples.
    for match in re.finditer(r"\bRNG\.(?:pick|grab)\s*\(", code):
        body = call_body(text, match.end() - 1)
        if body is None:
            continue
        for value in string_literals(body):
            if looks_like_text(value):
                found.add(value)

    picked_variables = {
        match.group(1)
        for match in re.finditer(
            r"\bRNG\.(?:pick|grab)\s*\(\s*([A-Za-z_]\w*)\s*\)", code
        )
    }
    for name in picked_variables:
        assignment = re.compile(
            r"\bvar\s+" + re.escape(name)
            + r"(?:\s*:\s*[^=\n]+)?\s*=\s*\["
        )
        for match in assignment.finditer(code):
            body = bracket_body(text, match.end() - 1)
            if body is None:
                continue
            for value in string_literals(body):
                if looks_like_text(value):
                    found.add(value)

    return found


def extract(root: Path):
    found = set()
    for pattern in ("*.tscn", "*.tres", "*.gd"):
        for path in root.rglob(pattern):
            if any(part.startswith(".") or part in {"AssetsSource", "addons", "Tools"}
                   for part in path.relative_to(root).parts[:-1]):
                continue
            collector = collect_gd_strings if path.suffix == ".gd" else collect_scene_strings
            found.update(collector(path))
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path(__file__).parents[1])
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).parents[1] / "Argos" / "code_strings.json",
    )
    parser.add_argument(
        "--merge-cache",
        action="store_true",
        help="Merge extracted strings into an AutoTranslation JSON instead of writing a report.",
    )
    parser.add_argument("--target-language", default="pt-BR")
    args = parser.parse_args()

    extracted = extract(args.project_root)
    if args.merge_cache:
        if args.output.exists():
            data = json.loads(args.output.read_text(encoding="utf-8"))
        else:
            data = {
                "configVersion": 3,
                "targetLanguage": args.target_language,
                "shouldBeTranslating": True,
                "translationCache": {},
                "pendingTranslations": {},
            }

        cache = data.setdefault("translationCache", {})
        pending = data.setdefault("pendingTranslations", {})
        for value in sorted(extracted):
            key = args.target_language + "\n" + value
            if key not in cache:
                pending.setdefault(key, value)
        data["targetLanguage"] = args.target_language
    else:
        data = {
            "format": "BDCC-code-string-extract-v1",
            "targetLanguage": args.target_language,
            "count": len(extracted),
            "strings": sorted(extracted),
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(data, ensure_ascii=False, indent="\t") + "\n",
        encoding="utf-8",
    )
    print(
        "Extracted {} unique source strings into {}".format(len(extracted), args.output)
    )


if __name__ == "__main__":
    main()
