"""Audit and repair clear structural/heuristic errors in the Argos cache.

The pass preserves code-like identifiers, restores omitted single parenthetical
notes by translating each segment separately, applies a small set of reviewed
corrections, and writes a JSON report. It does not replace human proofreading.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

import msvcrt

from translate_argos_offline import (
    ARTIFACT,
    CODE_SOURCE,
    Engine,
    PROTECTED,
    atomic_json,
    valid,
)

ROOT = Path(__file__).resolve().parents[1]
PAREN = re.compile(r"\(([^()]*)\)")
WORD = re.compile(r"[A-Za-zÀ-ÿ]+(?:['’-][A-Za-zÀ-ÿ]+)*")
RESOURCE = re.compile(r"(?:res|user)://[^\s\[\]]+")

# Deliberate edits: obvious mistranslations, severe omissions and broken
# Portuguese-source strings found during review. Keys are exact source strings.
REVIEWED = {
    "Alex hums.": "Alex cantarola.",
    "Alex squints.": "Alex aperta os olhos.",
    "Avy smirks.": "Avy dá um sorriso de canto.",
    "Ans pauses mid-step.. then returns back.": "Ans pausa no meio do passo... e depois retorna.",
    "How are you even gonna explain it..": "Como é que você vai explicar isso...?",
    "Do you wanna use a condom though?..": "Mas você quer usar camisinha?",
    "Eliza turns around again and smiles.": "Eliza se vira novamente e sorri.",
    "A mocking giggling escapes from her.": "Uma risadinha debochada escapa dela.",
    "Hump the living hell out of that sybian": "Cavalga o Sybian com vontade.",
    "You offer her a hand. She takes it and gets pulled to her feet.":
        "Você oferece a mão a ela. Ela a aceita, e você a ajuda a se levantar.",
    "You helplessly stare ahead, shivering as Vion circles behind you.":
        "Você encara o vazio, tremendo enquanto Vion circula atrás de você.",
    "After you get your cock rubbered up, you give Eliza an awaiting look..":
        "Depois de colocar a camisinha no seu pau, você lança um olhar expectante para Eliza...",
    "[say=mirri]You.. F-fuck!.. I love your.. ah.. no..! S-shit!.. I'm f-fucking c-cumming!..[/say]":
        "[say=mirri]Você... p-porra!.. Eu amo seu... ah... não! M-merda!.. Estou g-gozando!..[/say]",
    "Eliza walks you through some corridors and brings you to the exit. She then unlocks your straitjacket and takes it off.":
        "Eliza conduz você por alguns corredores até a saída. Depois, destranca sua camisa de força e a remove.",
    "After giving Artica a proper wash, it was time to wrap it up. You give her fluffy tail some gentle strokes and then turn off the water.":
        "Depois de dar um bom banho em Artica, era hora de encerrar. Você acaricia suavemente sua cauda fofa e então desliga a água.",
    "Holding back is not required anymore.. and it's too late for pulling out.. you ram your cock deep inside.. forcing the fat knot to stretch her entrance wide!":
        "Você não precisa mais se conter... e já é tarde demais para tirar... Você enfia o pau bem fundo, forçando o nó grosso a alargar a entrada dela!",
    "Claim my cock, please. Ride me with your tailhole and make me yours completely.":
        "Por favor, tome meu pau. Cavalgue nele com seu cu e me faça completamente seu.",
    "Don't make me wait, just slide your tailhole down onto my cock and ride me.":
        "Não me faça esperar. Desça com seu cu sobre meu pau e cavalgue.",
    "Loose tailhole, huh? That’s perfect for my plans.":
        "Um cu frouxo, hein? Perfeito para os meus planos.",
    "Please, I need you to fuck your tailhole on my cock. I need it so bad.":
        "Por favor, monte no meu pau com seu cu. Quero muito isso.",
    "Please, let me feel your tailhole clenching around me as your hand tightens on my throat.":
        "Por favor, deixe-me sentir seu cu se contraindo ao meu redor enquanto sua mão aperta minha garganta.",
    "The things I can do to such a tailhole..":
        "O que eu poderia fazer com um cu desses...",
    " clenches and twitches!": " se contrai e treme!",
    " {npc.YourHis} butt gets more jiggly with each pound.":
        " {npc.YourHis} bunda balança mais a cada estocada.",
    "Enough bidders have arrived on the recording.. that they began quietly chatting with each other.":
        "Já havia licitantes suficientes no local; eles começaram a conversar baixinho entre si.",
    "You wrap your hands around her and embrace her.":
        "Você a envolve com os braços e a abraça.",
    "You wrap your arms around her and hold her close.":
        "Você passa os braços ao redor dela e a mantém junto de si.",
    " Your {pc.penis} is rock hard, dripping precum non-stop..":
        " Seu {pc.penis} está duríssimo e pingando pré-gozo sem parar...",
    " canine member getting squeezed tightly by Rahi's pussy..":
        " membro canino sendo apertado com força pela boceta da Rahi...",
    "(Watersports content is disabled) Humiliate that bitch":
        "(Conteúdo de watersports desativado) Humilhe aquela vadia.",
    "Abrir o menu de integração com brinquedos sexuais":
        "Abrir o menu de integração com brinquedos sexuais",
    "Abrir o painel com ferramentas úteis para desenvolvedores de conteúdo":
        "Abrir o painel com ferramentas úteis para desenvolvedores de conteúdo",
    "Entrar no servidor do Discord do jogo (somente 18+)":
        "Entre no servidor do Discord do jogo (somente para maiores de 18 anos).",
    "Este jogo contém muitos temas adultos, incluindo conteúdo sexual e fetichista, e é destinado somente a adultos.":
        "Este jogo contém muitos temas adultos, incluindo conteúdo sexual e fetichista, e é destinado somente a adultos.",
    "Idioma (as fontes não oferecem suporte a todos os idiomas)":
        "Idioma (as fontes não são compatíveis com todos os idiomas)",
    "Ir para a próxima página de opções": "Ir para a próxima página de opções",
    "Ir para a página anterior de opções": "Ir para a página anterior de opções",
    "Ser vendido em um leilão de escravos!": "Ser vendido em um leilão de escravos!",
    "Suas habilidades aprendidas são exibidas aqui":
        "Suas habilidades aprendidas são exibidas aqui",
    "Um RPG erótico baseado em texto sobre ser prisioneiro em uma prisão espacial.":
        "Um RPG erótico baseado em texto sobre ser prisioneiro em uma prisão espacial.",
    "[center]Um RPG erótico baseado em texto sobre ser prisioneiro em uma prisão espacial.[/center]":
        "[center]Um RPG erótico baseado em texto sobre ser prisioneiro em uma prisão espacial.[/center]",
    "\n[b]{attacker.name} is revitalised! (+": "\n[b]{attacker.name} foi revitalizado! (+",
    "' datapack? (id=": "' pacote de dados? (id=",
    "E.L.E.N.A.": "E.L.E.N.A.",
    "Aqui você pode carregar seu jogo anterior\nTenha em mente que, durante o desenvolvimento inicial, a estrutura dos salvamentos pode mudar bastante e seus salvamentos antigos talvez não funcionem mais. O melhor é salvar dentro da sua cela quando quiser trocar de versão.":
        "Você pode carregar seu jogo anterior.\nTenha em mente que, durante o desenvolvimento inicial, a estrutura dos arquivos de salvamento pode mudar bastante, e talvez seus salvamentos antigos deixem de funcionar. Ao trocar de versão, o ideal é salvar dentro da sua cela.",
    "Aqui você pode salvar seu jogo\nTenha em mente que, durante o desenvolvimento inicial, a estrutura dos salvamentos pode mudar bastante e seus salvamentos antigos talvez não funcionem mais. O melhor é salvar dentro da sua cela quando quiser trocar de versão.":
        "Você pode salvar seu jogo.\nTenha em mente que, durante o desenvolvimento inicial, a estrutura dos arquivos de salvamento pode mudar bastante, e talvez seus salvamentos antigos deixem de funcionar. Ao trocar de versão, o ideal é salvar dentro da sua cela.",
    "Tradutor automático de texto. Requer acesso à internet.\n\nEste é um recurso muito experimental; espere que algumas coisas não funcionem corretamente.":
        "Tradutor automático de texto. Requer acesso à internet.\n\nEste é um recurso muito experimental; espere que algumas coisas não funcionem corretamente.",
    "No sight. No voice. No movement. Perfect little bitch pup.":
        "Sem visão, sem voz, sem movimento. Um filhotinho perfeito.",
    "Couldn't find a good client :(": "Não encontrei um bom cliente :(",
    "Couldn't find a good npc :(": "Não consegui encontrar um bom NPC :(",
    "You can't do that with chastity on :(":
        "Não dá para fazer isso usando castidade :(",
    "No one left to fight :(": "Não sobrou ninguém para lutar :(",
    "Not done :(": "Ainda não foi concluído :(",
    "Something went wrong :(": "Algo deu errado :(",
    "The account is empty, ask people to donate more often or we will go out of bussiness and be forced to close :(":
        "A conta está vazia. Peça às pessoas que doem com mais frequência, ou fecharemos as portas :(",
    "You can't suck a chastity cage :(":
        "Não dá para chupar uma gaiola de castidade :(",
    "You need private bits to be able to do 69, sorry :(":
        "Você precisa ter genitais para fazer 69. Foi mal :(",
    "(( Approaching him again will trigger an optional hard encounter. ))":
        "((Aproximar-se dele novamente ativará um encontro difícil opcional.))",
    "(( Do you like futas? ))": "((Você gosta de futas?))",
    "(( Good, carry on ))": "((Ótimo, continue.))",
    "(( If you continue, you will trigger a soft bad end ))":
        "((Se continuar, você ativará um final ruim leve.))",
    "(( There is no good inmate route yet so you will be brought back to the choice, sorry ))":
        "((Ainda não há uma boa rota de prisioneiro; você voltará à escolha. Desculpe.))",
    "((This will be your potential cell))": "((Esta poderá ser sua cela.))",
    "Empty it (": "Esvazie-o (",
    "Archived records (": "Registros arquivados (",
    "Unlock all of the pills (": "Destranque todos os comprimidos (",
    " (Raw value is ": " (O valor bruto é ",
    "' (level ": "' (nível ",
    "% chance. Rahi will try to steal something from the medical wing.":
        "% de chance. Rahi tentará roubar algo da ala médica.",
    "/10) in order to finish Eliza's story.":
        "/10) para concluir a história de Eliza.",
    "/10) or not lusty enough (Lust ":
        "/10) ou não sente desejo suficiente (Desejo ",
    "/10) or not smart enough (Mind ":
        "/10) ou não tem inteligência suficiente (Mente ",
    "/10) or not strong enough (Agility ":
        "/10) ou não tem força suficiente (Agilidade ",
    "Your tentacles are either not angry enough (Anger ":
        "Seus tentáculos não estão suficientemente furiosos (Raiva ",
    "Your tentacles are either not smart enough (Mind ":
        "Seus tentáculos não são suficientemente espertos (Mente ",
    "Your tentacles are either not strong enough (Agility ":
        "Seus tentáculos não são suficientemente fortes (Agilidade ",
    "Hard-Redefinir configurações de renderização":
        "Redefinição forçada das configurações de renderização",
    "<casualName>": "<casualName>",
    "%![/sayOther]": "%![/sayOther]",
    "[ Nowhere ]": "[ Em lugar nenhum ]",
}


def source_of(key):
    return key[6:] if key.startswith("pt-BR\n") else ""


def strip_added_terminal_punctuation(source, translated):
    if re.search(r"[.!?…][\"']?\s*$", source.strip()):
        return translated
    trailing = translated[len(translated.rstrip()):]
    body = translated.rstrip()
    if body.endswith((".", "!", "?", "…")):
        body = body[:-1]
    return body + trailing


def restore_token_casing(source, translated):
    source_tokens = PROTECTED.findall(source)
    matches = list(PROTECTED.finditer(translated))
    target_tokens = [match.group() for match in matches]
    if len(source_tokens) != len(target_tokens):
        return translated
    if [token.casefold() for token in source_tokens] != [
        token.casefold() for token in target_tokens
    ]:
        return translated
    pieces, cursor = [], 0
    for match, token in zip(matches, source_tokens):
        pieces.extend((translated[cursor:match.start()], token))
        cursor = match.end()
    pieces.append(translated[cursor:])
    return "".join(pieces)


def short_candidates(cache):
    result = []
    for key, translation in cache.items():
        source = source_of(key)
        target = str(translation)
        if (
            len(source.strip()) >= 35
            and len(target.strip()) / max(1, len(source.strip())) < 0.65
            and not CODE_SOURCE.search(source)
        ):
            result.append({"source": source, "translation": target})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "Argos/autotranslation.json")
    parser.add_argument("--report", type=Path, default=ROOT / "Tools/translation_review_report.json")
    parser.add_argument("--device", choices=("cpu", "auto", "cuda"), default="cuda")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    lock_path = args.cache.with_suffix(".lock")
    with lock_path.open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit("Another translation process currently owns the cache.")

        data = json.loads(args.cache.read_text(encoding="utf-8"))
        cache = data.setdefault("translationCache", {})
        pending = data.setdefault("pendingTranslations", {})
        code_fixed, manual_fixed, paren_candidates, token_fixed = [], [], [], []

        for key, current in list(cache.items()):
            source = source_of(key)
            if not source:
                continue
            cased = restore_token_casing(source, str(current))
            if cased != str(current):
                token_fixed.append({"source": source, "old": current, "new": cased})
                cache[key] = cased
                current = cased
            source_resources = RESOURCE.findall(source)
            if source_resources and any(path not in str(current) for path in source_resources):
                token_fixed.append({"source": source, "old": current, "new": source})
                cache[key] = source
                current = source
            if ARTIFACT.search(str(current)):
                token_fixed.append({"source": source, "old": current, "new": source})
                cache[key] = source
                current = source
            if CODE_SOURCE.search(source) and str(current) != source:
                code_fixed.append({"source": source, "old": current, "new": source})
                cache[key] = source
                pending.pop(key, None)

        for source, translation in REVIEWED.items():
            key = "pt-BR\n" + source
            if key in cache and str(cache[key]) != translation:
                manual_fixed.append(
                    {"source": source, "old": cache[key], "new": translation}
                )
                cache[key] = translation
                pending.pop(key, None)

        for key, current in list(cache.items()):
            source = source_of(key)
            target = str(current)
            matches = list(PAREN.finditer(source))
            if (
                len(matches) == 1
                and not PAREN.search(target)
                and len(source) <= 500
                and not CODE_SOURCE.search(source)
            ):
                match = matches[0]
                paren_candidates.append(
                    (key, source, target, source[:match.start()],
                     match.group(1), source[match.end():])
                )

        paren_fixed = []
        if paren_candidates and not args.dry_run:
            engine = Engine(args.device)
            segments = [
                part
                for _, _, _, before, inside, after in paren_candidates
                for part in (before, inside, after)
            ]
            translated = engine.batch(segments)
            for index, (key, source, old, before, inside, after) in enumerate(paren_candidates):
                new_inside = strip_added_terminal_punctuation(inside, translated[index * 3 + 1])
                new = translated[index * 3] + "(" + new_inside + ")" + translated[index * 3 + 2]
                if (
                    valid(source, new)
                    and new.count("(") == source.count("(")
                    and new.count(")") == source.count(")")
                    and new.strip() != source.strip()
                ):
                    cache[key] = new
                    pending.pop(key, None)
                    paren_fixed.append({"source": source, "old": old, "new": new})

        if not args.dry_run:
            backup = args.cache.with_suffix(".before-review.bak")
            if not backup.exists():
                shutil.copy2(args.cache, backup)
            atomic_json(args.cache, data)

        baseline_path = args.cache.with_suffix(".before-review.bak")
        baseline_cache = (
            json.loads(baseline_path.read_text(encoding="utf-8")).get("translationCache", {})
            if baseline_path.exists()
            else {}
        )
        cumulative_changes = []
        for key, current in cache.items():
            before = baseline_cache.get(key)
            if before == current:
                continue
            source = source_of(key)
            if CODE_SOURCE.search(source) and current == source:
                reason = "code_or_asset_identifier_preserved"
            elif source in REVIEWED:
                reason = "manual_reviewed_correction"
            elif (
                len(PAREN.findall(source)) == 1
                and len(PAREN.findall(str(before or ""))) == 0
                and len(PAREN.findall(str(current))) == 1
            ):
                reason = "omitted_parenthetical_retranslated"
            else:
                reason = "structural_or_markup_repair"
            cumulative_changes.append({"source": source, "reason": reason})

        underlength = short_candidates(cache)
        omitted_parentheticals = []
        structural_failures = []
        identical = []
        for key, value in cache.items():
            source = source_of(key)
            target = str(value)
            source_parens = len(PAREN.findall(source))
            target_parens = len(PAREN.findall(target))
            if source_parens > target_parens:
                omitted_parentheticals.append(
                    {"source": source, "translation": target,
                     "source_pairs": source_parens, "translated_pairs": target_parens}
                )
            if not valid(source, target):
                structural_failures.append({"source": source, "translation": target})
            if source.strip().casefold() == target.strip().casefold():
                identical.append(source)
        report = {
            "cache_entries": len(cache),
            "pending_entries": len(pending),
            "cumulative_review_changes_since_backup": {
                "total": len(cumulative_changes),
                "by_reason": {
                    reason: sum(item["reason"] == reason for item in cumulative_changes)
                    for reason in sorted({item["reason"] for item in cumulative_changes})
                },
                "entries": cumulative_changes,
            },
            "code_identifiers_restored": code_fixed,
            "markup_and_placeholder_tokens_restored": token_fixed,
            "manual_corrections": manual_fixed,
            "single_parenthetical_segments_retranslated": paren_fixed,
            "unresolved_parenthetical_omissions": omitted_parentheticals,
            "structural_validation_failures": structural_failures,
            "untranslated_or_unchanged_entries": identical,
            "short_translation_candidates_for_manual_review": underlength,
            "notes": [
                "Structural checks cannot certify translation quality.",
                "Short voice lines may legitimately omit stutters or filler.",
                "Game names, identifiers, and sound effects can intentionally remain unchanged.",
            ],
        }
        if not args.dry_run:
            atomic_json(args.report, report)
        print(json.dumps({
            "dry_run": args.dry_run,
            "device": args.device,
            "code_restored": len(code_fixed),
            "token_repairs": len(token_fixed),
            "manual_corrections": len(manual_fixed),
            "parenthetical_repairs": len(paren_fixed),
            "parenthetical_omissions_left": len(omitted_parentheticals),
            "multiple_parenthetical_review": sum(
                item["source_pairs"] > 1 for item in omitted_parentheticals
            ),
            "short_translation_review": len(underlength),
            "pending": len(pending),
            "cache": len(cache),
            "report": str(args.report),
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
