# Broken Dreams Correctional Center
Text based game about being a prisoner in a space prison with a lot of adult themes. Working title is Broken Dreams Correctional Center or BDCC for short

### Tradução pt-BR

O projeto inclui tradução para português brasileiro. A interface fixa principal já está traduzida, e o conteúdo dinâmico usa o tradutor automático integrado. Os textos fixos das cenas e os textos dinâmicos vistos são indexados no arquivo `user://autotranslation.json` mesmo sem internet, para tradução manual ou automática posterior. Para traduzir manualmente, substitua o valor de uma entrada em `pendingTranslations`; a chave contém o texto original e o valor passa a ser usado como tradução.

O tradutor offline Argos Translate (modelo English → Portuguese Brasil) é usado primeiro quando o Python com `argostranslate` está instalado no sistema. No Windows, o Python pode ser configurado pela variável de ambiente `BDCC_ARGOS_PYTHON`; o modelo incluído em `Argos/` é instalado automaticamente no primeiro uso.

Para extrair novos textos diretamente do código, sem jogar, execute `python Tools/extract_translation_strings.py`. O script analisa falas (`say()`/`sayn()`/`saynn()`), botões, ações, mensagens, descrições retornadas por itens/perks e propriedades visíveis das cenas, gerando o relatório `Argos/code_strings.json`. Para traduzir e retomar o cache offline, use `python Tools/translate_argos_offline.py`.

### [More info about the game here](https://rahimew.itch.io/bdcc)

#### Processamento offline retomável

Use `python Tools/extract_translation_strings.py --output Argos/code_strings_with_returns.json`
e depois `python Tools/translate_argos_offline.py`. O segundo comando usa o modelo
Argos em lotes nativos, sem multiprocessing ou marcadores gerados pela tradução.
BBCode, variáveis e quebras de linha são mantidos fora do modelo.

O processo possui trava de execução única, backup inicial, gravação atômica por
lote e progresso em `Argos/autotranslation.progress.json`. Para retomar após uma
interrupção, execute o mesmo comando. `--limit 64` permite uma execução curta.
Em Windows com NVIDIA, instale `nvidia-cublas-cu12` e
`nvidia-cuda-runtime-cu12` no mesmo Python usado pelo script e execute
`python Tools/translate_argos_offline.py --device cuda` para usar GPU (float16).
`--device auto` tenta CUDA e volta para CPU se faltar suporte; o padrão continua
CPU para não alterar processos já em andamento. A GPU acelera somente a
pré-tradução no computador, não o jogo exportado para Android.
Entradas rejeitadas ou inalteradas ficam pendentes para revisão; as verificações
automáticas de estrutura não substituem a revisão linguística. A tradução de
fragmentos separados por tags pode perder contexto gramatical. Não execute os
dois scripts de tradução simultaneamente: o script antigo não usa a trava nova.

Depois de um lote, execute `python Tools/review_argos_cache.py --device cuda`.
O revisor salva um backup em `Argos/autotranslation.before-review.bak`, restaura
identificadores/caminhos, corrige notas entre parênteses omitidas quando possível
e gera `Tools/translation_review_report.json`. O relatório lista também casos
curtos ou ambíguos para revisão manual; não é uma certificação de cobertura.

This game is influenced a lot by other erotic text rpg games like Trials in the Tainted Space and Lilith's Throne. The idea of a scifi space prison setting came from a place inside second life called RRDC

<img src="https://user-images.githubusercontent.com/14040378/163157468-96aeb9dc-6605-4abe-863f-524510b9f940.png" width="48%"> <img src="https://user-images.githubusercontent.com/14040378/163156752-7863a466-c790-48b8-a04c-c7f470db0373.png" width="48%"> <img src="https://user-images.githubusercontent.com/14040378/163156860-c7da2265-c971-42d6-8e07-c96084a2c902.png" width="48%"> <img src="https://user-images.githubusercontent.com/14040378/163156669-1bb5ed09-90da-4c38-b2aa-c2d82346eb8d.png" width="48%">

### [Changelog](/CHANGELOG.md)

### [Support me on Subscribestar.adult](https://subscribestar.adult/rahi)

Uses the latest version of Godot 3.X engine

# How to start contributing
- Clone this repo using git or by downloading the [source code](https://github.com/Alexofp/BDCC/archive/refs/heads/main.zip)
- Download the latest version of [Godot engine 3.X](https://godotengine.org/). Godot 4.0 is not supported
- Open the godot engine and click Import Project. Point to the project.godot file.
- The editor will open up. You can start tinkering.
- To run the game press F5 or the play icon in the corner

### [Modding wiki](../../wiki)

This game will stay open source. You can use this as a learning resource, help me expand it or use as a base for your own game.
