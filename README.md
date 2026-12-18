<!-- ENZO-PORTFOLIO-BRAND -->
<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:111111,100:7751FF&height=165&section=header&text=Cursor%20Kit&fontSize=42&fontColor=ffffff&animation=fadeIn&fontAlignY=35&desc=Cursor-native%20toolkit%20for%20disciplined%20agent%20development.&descAlignY=57&descSize=14" alt="Cursor Kit" />
</p>

<p align="center"><strong>Python · Cursor · Agents</strong></p>

---

# Cursor Kit

**Repo:** [Bossmann007/estack](https://github.com/Bossmann007/estack) · companion opcional [ai-memory](https://github.com/akitaonrails/ai-memory)

Stack para desenvolvimento com agentes. **Claude Code é o agente principal**; Cursor, Codex e Gemini são suportados via `./scripts/sync-all.sh`. Templates, hooks, memória e o orquestrador `/setup-project`. Memória de longo prazo (wiki/handoff) é companion via `/setup-ai-memory`.

## Comece aqui

1. Leia a [visão geral (pilares)](docs/00-overview.md).
2. Siga a [instalação](docs/01-installation.md) (kit + MCP + hooks).
3. Faça o [playbook de onboarding](docs/02-playbook-onboarding.md) até o smoke A/B/C.

Critério de sucesso. Um estranho clona o repo e, em cerca de 1–2h, tem fluxo disciplinado no Cursor.

## O que este kit é (e não é)

É runtime e embalagem para agentes (Claude Code primário). Hooks globais, `.claude/state`, `AGENTS.md` / `PROJECT.md`, skills `/emode` e `/setup-project`.

Não inclui Obsidian, Graphify visual, agent-browser nem proxy CLI tipo RTK. Limitações honestas estão no [overview](docs/00-overview.md#limites).

## Instalação rápida (Claude Code, Cursor, Codex)

```bash
cd ~/Projects/estack && ./scripts/sync-all.sh   # TOOLS="claude cursor codex gemini" para escolher
```

## Atalhos depois do onboarding

| Precisa | Vá em |
|---------|--------|
| Orquestrar um repo | `/setup-project` (skill neste plugin) |
| Criar um bot do time (`~/OpenBot/Agents/agent-<id>`) | `/new-bot` |
| Companion ai-memory | `/setup-ai-memory` + [docs/tools/10-ai-memory.md](docs/tools/10-ai-memory.md) |
| Evidence path (pré-implement) | `/verification-planning` |
| Fluxo de trabalho padrão | `/emode` |
| Auditoria "estamos fazendo certo?" (processo, versões, docs, leis) | `/senior-check` |
| App mais rápido e leve, com números | `/performance` |
| Review: rodar os checks do repo no SHA exato do head de um PR | `/pr-head-review` |
| Empurrar um prompt ou meta por uma ordem de grandeza (opt-in: só se você pedir ambição ou a meta tiver número) | `/be-delusional` |
| Princípios padrão (engenharia, trabalho e vida), com quando fugir e como checar | `/principles` |
| Visual padrão dos meus apps (rosa, 3 temas, Figtree, contraste checado) | `/estilo-apps` |
| Treino 4D (Delegação, Descrição, Discernimento, Diligência): 8 perguntas guiadas no início de um projeto ou depois de um grilling; não é para toda tarefa | `/4d` |
| O que está provado e o que não | [docs/EVIDENCE.md](docs/EVIDENCE.md) |
| Reutilizar antes de construir | `/prior-art-check` |
| Inventário de plugins/companions | [docs/EXTERNAL-COMPONENTS.md](docs/EXTERNAL-COMPONENTS.md) |
| Prompt colável | [docs/prompts/](docs/prompts/) |
| Quality gates (JS/TS) | [templates/quality-gates/](templates/quality-gates/) + [prompt medir](docs/prompts/05-quality-gates-install.md) |
| Card de ferramenta | [docs/tools/](docs/tools/) |
| Referência profunda | [ARCHITECTURE](docs/ARCHITECTURE.md), [MEMORY](docs/MEMORY.md), [WORKFLOWS](docs/WORKFLOWS.md), [TROUBLESHOOTING](docs/TROUBLESHOOTING.md), [direção de vídeo](docs/video/direcao-animacao.md) |

Nenhuma skill do kit fica em `off` (`claude/skill-overrides.json`, só skills do kit e de usuário; a lista `on` apaga overrides antigos; skills de plugin se gerenciam pelo `/plugin`). `scripts/sync-claude.sh` pula `code-review`, `simplify` e `setup-matt-pocock-skills` porque as built-ins de mesmo nome as sombreiam.

## Plugin local

> O manifest do plugin Cursor (`.cursor-plugin/`) foi removido em 2026-12-03: o rsync abaixo não carrega mais skills, rules nem hooks no Cursor. Use `scripts/sync-hooks.sh` e `scripts/sync-rules.sh` (obrigatório, não mais opcional).

Cursor rejeita symlink cujo target fica fora de `~/.cursor/plugins/local/`. Sync ou clone in-place (detalhes em [docs/01-installation.md](docs/01-installation.md)):

```bash
rsync -a --delete --exclude '.git/' --exclude '__pycache__/' \
  ~/Projects/estack/ ~/.cursor/plugins/local/cursor-kit/
~/Projects/estack/scripts/sync-hooks.sh
~/Projects/estack/scripts/sync-rules.sh   # necessário: o manifest do plugin Cursor foi removido
# depois: Developer → Reload Window
```

Branch de trabalho pessoal (Enzo). `enzo`. Default do repo continua `master` até merge.

## Testes do kit

```bash
python -m unittest discover -s ~/Projects/estack/tests
```

## safe-merge

`scripts/safe-merge` mergeia um PR só no sha que CR e SR aprovaram e que passou no `scripts/verify-at`. Só aceita os repos da allowlist (`estack`, `One`, `bots`), por nome e por id numérico. Rode sem argumentos para ver o uso.

O log do verify-at é um registro, não prova (a record, not proof): até o verify-at rodar como outro usuário do macOS ou numa VM, o código testado pode gravar um log válido para qualquer sha. Decisão em [docs/DECISIONS.md](docs/DECISIONS.md).

## Gates da fábrica: scope-guard, t3-claim, approval-receipt

Três gates determinísticos (sem LLM, sem rede) que rodam antes e em volta do verify-at e do safe-merge. Rode cada um sem argumentos para ver o uso completo.

- `scripts/scope-guard [--allow-gate-edit] <repo> <base-sha40> <head-sha40> <contract-file>`: gate 1, antes de pedir review. `<repo>` é a raiz do checkout; base e head são shas de 40 hex, nunca nomes de ref. Lê `OWNS:` e `MUST NOT TOUCH:` do contrato (globs separados por vírgula ou um por linha; linha em branco não fecha a seção) e recusa, com exit 65 e o nome de cada path, todo path do diff `merge-base(base, head)..head` fora de OWNS ou dentro de MUST NOT TOUCH. Renames contam pelos dois lados, arquivos apagados e ponteiros de submódulo contam; histórico com mais de um merge-base é recusado. Em OWNS, `*` não cruza `/` e `**` só vale como segmento inteiro; em MUST NOT TOUCH todo glob cobre também a subárvore do que casa (`src/*` protege `src/locked/k.py`).
  - Arquivos de gate são recusados mesmo listados em OWNS: os gates (`scripts/verify`, `scope-guard`, `t3-claim`, `approval-receipt`, `safe-merge`, `verify-at`), os checks que o verify e a CI rodam (`scripts/secret-scan.sh`, `skill-lint.py`, `text-lint.py`, `no-new-comments.py`, `validate-docs.py`), `.gitleaks.toml`, `.gitleaksignore`, `.github/` e o próprio contrato quando ele está no repo, que também precisa ser igual à cópia no merge-base. `--allow-gate-edit` libera só isso, para uma tarefa cujo assunto é o gate, e imprime um aviso.
  - O `.git` do repo é gravável pela thread, então o git roda sem config global ou de sistema, sem grafts, replace refs, commit-graph ou lazy fetch de promisor, e um repo com `core.worktree` ou shallow é recusado. Todo objeto que o diff e o merge-base leem é re-hasheado, e um objeto sobrescrito é recusado.
  - Isso estreita, não fecha: uma thread que escreve no object store ainda pode forjar estado. O scope-guard só vale como gate rodando num clone que a thread não escreve, buscado por sha como o verify-at faz; o checkout principal de uma worktree divide o object store com ela e não serve. Contrato symlink é recusado. Guarde o contrato onde a thread testada não escreve e rode o scope-guard de um checkout confiável, não do branch testado.
- `scripts/t3-claim [--queue <file>] claim <id> <repo> <globs...> | release <id> | list`: claims de arquivos para threads paralelas. Recusa (exit 65, nomeia o dono) um glob que pode cair num path de outro claim ativo no mesmo repo; o repo é identificado pelo git common dir, então todas as worktrees de um repo dividem os claims. Fila padrão: `$T3_CLAIM_QUEUE`, senão `${XDG_STATE_HOME:-~/.local/state}/estack/t3-claims.json`. Escrita com flock em `<fila>.lock` e temp + rename; claims não expiram, solte com `release`.
- `scripts/approval-receipt --ledger <f> --reviewer CR|SR --verdict <WORD> --sha <sha40> --message-id <id> --text-file <f|-> [--approval-file <f>]`: grava um recibo JSON por veredito (reviewer, veredito, sha, id da mensagem, sha256 do texto, hora UTC) no ledger e, com `--approval-file`, escreve a linha exata que o safe-merge lê (`CR APPROVE <sha40>`). Recusa sha que não seja 40 hex minúsculos e, para arquivo de aprovação: veredito diferente de APPROVE, texto cuja primeira linha não vazia não seja exatamente `APPROVE <sha40>`, texto que diga CHANGES NEEDED, CHANGES REQUESTED, REQUEST CHANGES (com espaço, `_` ou `-`), REJECT ou `Status: blocked`/`partial`/`inconclusive` (com Markdown em volta), texto que aprove outro id, e arquivo de aprovação existente. O arquivo de aprovação é escrito antes da linha do ledger, sob o mesmo lock; se o ledger falha, o arquivo é removido (um kill entre os dois passos ainda pode deixar o arquivo sem recibo). O recibo também é um registro, não prova: quem roda o script escolhe o texto.

## Licença

MIT. Ver [LICENSE](LICENSE).

## Claude Code plugins

`scripts/install-claude-plugins.sh` (run by `scripts/sync-all.sh`) installs pstack, plus superpowers from the Cursor plugin cache into a local marketplace (`~/.claude/local-marketplace`) only with `WITH_SUPERPOWERS=1`, plus frontend-design. pstack subagents (`poteto-agent`, `Comment Sicko`) are pinned to Sonnet to cut usage; use `/model opus` for hard tasks. Re-run after updating pstack in Cursor.

<!-- ENZO-PORTFOLIO-BRAND-FOOTER -->
<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:111111,100:7751FF&height=85&section=footer" alt="Footer" />
</p>
