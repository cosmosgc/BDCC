#!/usr/bin/env python3
"""Translate extracted source strings into the bundled offline Argos cache.

The game translates assembled text at runtime, so this tool deliberately keeps
the original source strings as cache keys. BBCode and interpolation tokens are
protected while Argos runs and are checked again before a result is accepted.
"""

import argparse
import json
import os
import re
from pathlib import Path


TOKEN_RE = re.compile(
    r"\[(?:/?[A-Za-z][^\]\r\n]*)\]|\{[^{}\r\n]*\}|<[^>\r\n]+>"
)
MARKER_RE = re.compile(r"BDCCSTART([A-Z]{6})")
# Argos occasionally drops one repeated C in an unknown marker.
END_RE = re.compile(r"BD[A-Z]*END[A-Z]{6}")
_ARGOS_UNDERLYING = None


def cache_source(key: str) -> str:
    prefix = "pt-BR\n"
    return key[len(prefix) :] if key.startswith(prefix) else ""


def token_counts(value: str):
    return sorted(TOKEN_RE.findall(value))


def quality_ok(source: str, translated: str) -> bool:
    if not translated or token_counts(source) != token_counts(translated):
        return False
    source_text = TOKEN_RE.sub("", source)
    translated_text = TOKEN_RE.sub("", translated)
    source_letters = len(re.findall(r"[A-Za-zÀ-ÿ]", source_text))
    translated_letters = len(re.findall(r"[A-Za-zÀ-ÿ]", translated_text))
    if source_letters >= 4 and translated_letters < max(2, source_letters // 4):
        return False
    return True


def marker_id(index: int) -> str:
    digits = []
    for _ in range(6):
        digits.append(index % 26)
        index //= 26
    digits.reverse()
    # Avoid repeated-letter IDs: Argos' tokenizer sometimes normalizes runs
    # such as "AAAAAA" when they are embedded in a placeholder.
    return "".join(
        chr(ord("A") + (digit + position * 5) % 26)
        for position, digit in enumerate(digits)
    )


def protect(value: str):
    replacements = []

    def replace(match):
        # The extra Q keeps Argos' tokenizer from expanding an all-A marker.
        token = f"BDCCTOKENQ{marker_id(len(replacements))}"
        left_space = match.start() > 0 and not value[match.start() - 1].isspace()
        right_space = match.end() < len(value) and not value[match.end()].isspace()
        replacements.append((token, match.group(0), left_space, right_space))
        return (" " if left_space else "") + token + (" " if right_space else "")

    return TOKEN_RE.sub(replace, value), replacements


def restore(value: str, replacements):
    for token, original, left_space, right_space in replacements:
        if left_space:
            value = value.replace(" " + token, token, 1)
        if right_space:
            value = value.replace(token + " ", token, 1)
        value = value.replace(token, original)
    return value


def translate_batch(text: str):
    global _ARGOS_UNDERLYING
    import ctranslate2
    from argostranslate import settings, translate
    from argostranslate.translate import apply_packaged_translation

    # Greedy decoding is sufficient for this cache and is substantially faster
    # for the large offline import than the interactive default beam size.
    settings.beam_size = 1
    settings.batch_size = 256
    requested_device = os.environ.get("BDCC_ARGOS_DEVICE", "cpu").lower()
    cuda_types = ctranslate2.get_supported_compute_types("cuda")
    if requested_device == "cuda" and "float16" in cuda_types:
        settings.device = "cuda"
        settings.compute_type = "float16"
    else:
        settings.device = "cpu"
        settings.compute_type = "int8"
    if _ARGOS_UNDERLYING is None:
        translator = translate.get_translation_from_codes("en", "pb")
        _ARGOS_UNDERLYING = translator.underlying
        try:
            _ARGOS_UNDERLYING.translate("initialize")
        except RuntimeError:
            # Some CTranslate2 installations expose CUDA support but do not
            # ship the matching cuBLAS DLLs. Fall back without losing work.
            if settings.device != "cuda":
                raise
            settings.device = "cpu"
            settings.compute_type = "int8"
            _ARGOS_UNDERLYING = translate.get_translation_from_codes(
                "en", "pb"
            ).underlying
            _ARGOS_UNDERLYING.translate("initialize")
    underlying = _ARGOS_UNDERLYING
    return apply_packaged_translation(
        underlying.pkg,
        text,
        underlying.translator,
        underlying.sentencizer,
        1,
    )[0].value


def parse_translations(value: str, count: int):
    starts = list(MARKER_RE.finditer(value))
    results = {}
    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(value)
        translated = value[start.end() : end]
        translated = END_RE.sub("", translated).strip()
        results[start.group(1)] = translated
    return results


def translate_one(source: str, index: int):
    leading = source[: len(source) - len(source.lstrip())]
    trailing = source[len(source.rstrip()) :]
    core = source[len(leading) : len(source) - len(trailing) if trailing else None]
    protected, replacements = protect(core)
    marker = marker_id(index)
    marked = f"BDCCSTART{marker}\n{protected}\nBDCCEND{marker}"
    translated = parse_translations(translate_batch(marked), 1).get(marker, "")
    translated = restore(translated, replacements)
    if not quality_ok(source, translated):
        return source
    return leading + translated + trailing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(__file__).parents[1] / "Argos" / "code_strings.json",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=Path(__file__).parents[1] / "Argos" / "autotranslation.json",
    )
    parser.add_argument("--target-language", default="pt-BR")
    parser.add_argument("--batch-size", type=int, default=300)
    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    data = json.loads(args.cache.read_text(encoding="utf-8"))
    cache = data.setdefault("translationCache", {})
    pending = data.setdefault("pendingTranslations", {})
    known = {cache_source(key) for key in cache}
    missing = [
        source
        for source in report.get("strings", [])
        if source and source not in known and source not in pending.values()
    ]

    print(f"New strings to translate: {len(missing)}", flush=True)
    for offset in range(0, len(missing), args.batch_size):
        group = missing[offset : offset + args.batch_size]
        protected_values = []
        metadata = []
        for index, source in enumerate(group, offset):
            leading = source[: len(source) - len(source.lstrip())]
            trailing = source[len(source.rstrip()) :]
            core = source[
                len(leading) : len(source) - len(trailing) if trailing else None
            ]
            protected, replacements = protect(core)
            marker = marker_id(index)
            protected_values.append(
                f"BDCCSTART{marker}\n{protected}\nBDCCEND{marker}"
            )
            metadata.append((source, leading, trailing, replacements))

        translated = parse_translations(
            translate_batch("\n\n".join(protected_values)), len(group)
        )
        for index, (source, leading, trailing, replacements) in zip(
            range(offset, offset + len(group)), metadata
        ):
            result = restore(translated.get(marker_id(index), ""), replacements)
            if not quality_ok(source, result):
                result = source
            cache[args.target_language + "\n" + source] = leading + result + trailing
            pending.pop(args.target_language + "\n" + source, None)

        data["pendingTranslations"] = pending
        args.cache.write_text(
            json.dumps(data, ensure_ascii=False, indent="\t") + "\n",
            encoding="utf-8",
        )
        print(
            f"Translated {min(offset + len(group), len(missing))}/{len(missing)}",
            flush=True,
        )


if __name__ == "__main__":
    main()
