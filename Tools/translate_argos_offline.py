"""Resumable offline translation with native batches and immutable markup.

Run again after interruption; rejected entries remain pending. Structural checks
are automatic, but do not constitute a linguistic review.
"""
import argparse
import ctypes
import json
import msvcrt
import os
import re
import shutil
import sysconfig
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTECTED = re.compile(
    r"\{\{.*?\}\}|\{[^{}\r\n]*\}|\[(?:/?[A-Za-z][^\]\r\n]*)\]|<[^>\r\n]+>"
    r"|(?:res|user)://[^\s\[\]]+|%[-+0-9.]*[sdfx]|%%|\r?\n", re.DOTALL
)
ARTIFACT = re.compile(r"BDC+C?(?:START|END|TOKEN)", re.I)
CODE_SOURCE = re.compile(
    r"^\s*(?:func\s+\w+\s*\(|[A-Za-z_]\w*Module\.[A-Za-z_]\w*"
    r"|[A-Za-z_]\w*\([^\n]*\):\s*$|(?:res|user)://"
    r"|[\w./-]+\.(?:pdf|png|tres|tscn|gd|json)|</[A-Za-z_][\w.-]*>"
    r"|(?:if|elif|for|while)\s*\(|[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\s*\("
    r"|[A-Za-z_]\w*\s*\([^)\n]*$|[A-Za-z_]\w*\s*\+=|sceneID\s*=)",
    re.I,
)
CUDA_DLL_HANDLES = []


def cuda_libraries():
    """Expose pip's NVIDIA DLL directories to CTranslate2 on Windows."""
    import ctranslate2

    site = Path(sysconfig.get_paths()["purelib"])
    directories = [
        site / "nvidia" / "cublas" / "bin",
        site / "nvidia" / "cuda_runtime" / "bin",
        Path(ctranslate2.__file__).parent,
    ]
    for directory in directories:
        if directory.is_dir():
            CUDA_DLL_HANDLES.append(os.add_dll_directory(str(directory)))
    cublas = directories[0]
    runtime = directories[1]
    if not (cublas / "cublas64_12.dll").is_file():
        return False
    # CTranslate2 loads cuBLAS by filename with LoadLibrary, which doesn't
    # always honor add_dll_directory. Preload its dependencies by absolute path.
    for library in (
        runtime / "cudart64_12.dll",
        cublas / "cublasLt64_12.dll",
        cublas / "cublas64_12.dll",
    ):
        if library.is_file():
            CUDA_DLL_HANDLES.append(ctypes.WinDLL(str(library)))
    return True


def atomic_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent="\t")
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def valid(source, result):
    if not result.strip() or ARTIFACT.search(result):
        return False
    source_tokens = ["\n" if token in ("\r", "\r\n", "\n") else token
                     for token in PROTECTED.findall(source)]
    result_tokens = ["\n" if token in ("\r", "\r\n", "\n") else token
                     for token in PROTECTED.findall(result)]
    if source_tokens != result_tokens:
        return False
    if source.count("(") != result.count("(") or source.count(")") != result.count(")"):
        return False
    original = PROTECTED.sub("", source).strip()
    translated = PROTECTED.sub("", result).strip()
    if re.search(r"[A-Za-z]", original) and not translated:
        return False
    if len(original) > 20 and len(translated) < len(original) / 4:
        return False
    return True


class Engine:
    def __init__(self, device="cpu"):
        import ctranslate2
        from argostranslate import translate, settings

        if device not in ("cpu", "auto", "cuda"):
            raise ValueError("device must be cpu, auto or cuda")
        use_cuda = False
        if device != "cpu":
            if ctranslate2.get_cuda_device_count() < 1 or not cuda_libraries():
                if device == "cuda":
                    raise RuntimeError(
                        "CUDA needs an NVIDIA GPU and CUDA 12 cuBLAS DLLs. "
                        "Install nvidia-cublas-cu12 and nvidia-cuda-runtime-cu12."
                    )
            else:
                use_cuda = True
        self.device = "cuda" if use_cuda else "cpu"
        settings.device = "cpu"
        package_translation = translate.get_translation_from_codes("en", "pb").underlying
        self.package = package_translation.pkg
        self.sentencizer = package_translation.sentencizer
        model = str(self.package.package_path / "model")
        try:
            self.translator = ctranslate2.Translator(
                model, device=self.device,
                compute_type="float16" if use_cuda else "int8",
                inter_threads=1, intra_threads=4,
            )
            # CUDA DLLs can be missing even when CUDA is enumerated; initialize
            # by translating a token before any cache writes.
            if use_cuda:
                self.translator.translate_batch([self.package.tokenizer.encode("test")])
        except (RuntimeError, OSError):
            if device != "auto" or not use_cuda:
                raise
            print("CUDA initialization failed; using CPU int8.", flush=True)
            self.device = "cpu"
            self.translator = ctranslate2.Translator(
                model, device="cpu", compute_type="int8",
                inter_threads=1, intra_threads=4,
            )

    def batch(self, sources):
        # Each sequence has its own native batch result: no generated delimiters,
        # no possibility of one entry absorbing the next entry's translation.
        layouts, sequences = [], []
        for source in sources:
            parts, cursor = [], 0
            for match in PROTECTED.finditer(source):
                parts.extend(self.prose(source[cursor:match.start()], sequences))
                parts.append(match.group())
                cursor = match.end()
            parts.extend(self.prose(source[cursor:], sequences))
            layouts.append(parts)
        if sequences:
            prefix = self.package.target_prefix
            results = self.translator.translate_batch(
                sequences, target_prefix=[[prefix]] * len(sequences) if prefix else None,
                replace_unknowns=True, beam_size=4, num_hypotheses=1,
                length_penalty=0.2, max_batch_size=256, batch_type="tokens",
            )
            decoded = [self.package.tokenizer.decode(r.hypotheses[0]) for r in results]
            if prefix:
                decoded = [s.removeprefix(prefix) for s in decoded]
            decoded = [s.strip() for s in decoded]
        else:
            decoded = []
        return ["".join(decoded[p] if isinstance(p, int) else p for p in parts)
                for parts in layouts]

    def prose(self, text, sequences):
        if not re.search(r"[A-Za-z]", text):
            return [text]
        leading = text[:len(text) - len(text.lstrip())]
        trailing = text[len(text.rstrip()):]
        sentences = self.sentencizer.split_sentences(text.strip()) or [text.strip()]
        parts = [leading]
        for index, sentence in enumerate(sentences):
            if index:
                parts.append(" ")
            parts.append(len(sequences))
            sequences.append(self.package.tokenizer.encode(sentence))
        parts.append(trailing)
        return parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "Argos/code_strings_with_returns.json")
    parser.add_argument("--cache", type=Path, default=ROOT / "Argos/autotranslation.json")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=("cpu", "auto", "cuda"), default="cpu",
                        help="cpu (default), auto (CUDA with CPU fallback), cuda (fail if unavailable)")
    args = parser.parse_args()
    if args.batch_size < 1 or (args.limit is not None and args.limit < 1):
        parser.error("batch-size and limit must be positive")
    # OS releases the lock even on crashes; a stale file never blocks a restart.
    with args.cache.with_suffix(".lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit("Another offline translation process owns the cache.")
        data = json.loads(args.cache.read_text(encoding="utf-8"))
        backup = args.cache.with_suffix(".before-native-batches.bak")
        if not backup.exists():
            shutil.copy2(args.cache, backup)
        cache = data.setdefault("translationCache", {})
        pending = data.setdefault("pendingTranslations", {})
        report = json.loads(args.report.read_text(encoding="utf-8"))
        sources = list(dict.fromkeys(report["strings"]))
        todo = []
        for source in sources:
            key = "pt-BR\n" + source
            # Respect user-edited pending translations.
            if key in pending and pending[key] != source:
                continue
            result = cache.get(key)
            if result is not None and valid(source, result) and result.strip() != source.strip():
                continue
            # Function signatures, module state keys and asset paths are not
            # prose; keeping them unchanged is safer than translating code.
            if CODE_SOURCE.search(source):
                cache[key] = source
                pending.pop(key, None)
                continue
            if source.strip() and re.search("[A-Za-z]", PROTECTED.sub("", source)):
                todo.append(source)
        if args.limit:
            todo = todo[:args.limit]
        engine = Engine(args.device)
        print(f"Queued {len(todo)} entries; {engine.device}; native batches", flush=True)
        accepted, rejected, start = 0, 0, time.monotonic()
        status_path = args.cache.with_suffix(".progress.json")
        for offset in range(0, len(todo), args.batch_size):
            group = todo[offset:offset + args.batch_size]
            outputs = engine.batch(group)
            for source, result in zip(group, outputs):
                key = "pt-BR\n" + source
                if valid(source, result) and result.strip() != source.strip():
                    cache[key] = result
                    pending.pop(key, None)
                    accepted += 1
                else:
                    # Unchanged names may be correct; leave them for review.
                    pending[key] = source
                    if key in cache and (not valid(source, cache[key]) or cache[key].strip() == source.strip()):
                        del cache[key]
                    rejected += 1
            atomic_json(args.cache, data)
            done = offset + len(group)
            elapsed = time.monotonic() - start
            status = dict(processed=done, queued=len(todo), accepted=accepted,
                          needs_review=rejected, elapsed_seconds=round(elapsed, 1),
                          eta_seconds=round(elapsed / done * (len(todo) - done), 1))
            atomic_json(status_path, status)
            print(json.dumps(status), flush=True)
        print("Pass complete. Pending entries require review; rerun to retry.", flush=True)


if __name__ == "__main__":
    main()
