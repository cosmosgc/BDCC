# Translation coverage findings

## Latest extraction and offline pass

`translation_candidates_v4.json` contains 83,570 unique candidates. It adds
strings from direct `RNG.pick`/`RNG.grab` choices and local arrays selected by
those helpers, including multiline dialogue and sex-engine templates. Regression
tests cover both direct and assigned arrays.

Compared with v3, 3,843 candidates were added:

- 3,692 have a cached pt-BR translation.
- 16 remain pending review (mostly short vocalizations or incomplete fragments).
- 135 contain only protected tokens/markup and no prose for Argos to translate.

The cache currently has 83,205 entries and 994 pending entries overall. All
3,692 newly cached entries pass the structural validator for placeholders,
markup, parentheses, and line breaks. Eight context-sensitive corrections were
added during review, including the sexual sense of “tailhole” and “pound”.
Structural validation and these targeted corrections are not a full linguistic
proofread of every cache entry.

To reproduce the extraction and translation pass:

```powershell
python Tools/extract_translation_strings.py --output Tools/translation_candidates_v4.json
python Tools/translate_argos_offline.py --report Tools/translation_candidates_v4.json --device cuda
python Tools/review_argos_cache.py --device cuda
```

The offline runner uses a single-writer lock and atomic cache updates. Do not
run the legacy `translate_argos_cache.py` concurrently.

## Runtime matching limits

`AutoTranslation.lookupCachedSource()` uses an exact language-plus-source key,
allowing only surrounding whitespace to differ. The `GameUI.say()` path records
source chunks before interpolation, so ordinary direct dialogue can use those
cache entries.

Sex-engine output is different: `SexActivityBase.addText()` and `talkText()`
process parser expressions first, and `SexEngine.getFinalOutput()` combines the
results before `GenericSexScene` sends them to the UI. Concatenated strings,
actor-specific substitutions, and fragments such as orgasm suffixes therefore
usually do not match their extracted source keys. They may still go through the
existing live-translation fallback and be cached after display. Parser macros
such as `{dom.youVerb(...)}` also return English words; preserving those macros
means an offline template translation alone cannot localize their resolved
output. The screenshot text is consequently more likely a dynamic fallback
than evidence that the phrase was omitted for content reasons.

Arbitrary substring replacement is intentionally avoided because it can corrupt
tokens and character names. Runtime gameplay checks are still needed for dynamic
sex-engine text, parser-heavy dialogue, both touch layouts, and the original-text
toggle. Cached translations are rendered through the parsers as well, so
randomized parser expressions deserve particular attention.

`loadBundledCache()` retains existing user cache entries; a bundled correction
will not replace a previously saved bad value. Cache migration should distinguish
machine-generated entries from manual edits.

## Review limits and history

Native batches translate prose segments separately to preserve BBCode and game
tokens structurally. This can split grammatical context, and Argos can still
produce poor phrasing. Unchanged names may legitimately remain pending. Export
success or cache size is not proof of complete translation coverage.

The earlier `translation_candidates_additional.json` pass covered visible
properties, scene resources, dialogue helpers, and tooltip/action arguments.
It contained 1,133 candidates absent from the original `Argos` report; v4 is the
current broader extraction report.
