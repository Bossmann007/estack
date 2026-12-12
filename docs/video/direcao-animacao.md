# Direção: como o vídeo se move e conta a história

Referência da skill `apresentacao-animada` (`skills/apresentacao-animada/`), fora do kit de skills para não pesar no orçamento de texto. Leia ao dirigir cenas (regras 8 a 10 do `SKILL.md`), ao escrever o prompt de direção ou ao receber uma cena 3D. A lista curta de conferência está na regra 8; aqui ficam o porquê e como fazer em HTML. O que o `STYLE` e a lista "evitar" proíbem (explosão, elástico em tudo, sobra, `câmera: parada`) vale mais que qualquer item daqui. "O guia" é o texto de origem, descrito em Fontes; os números dele são dele, não regras.

## 1. Princípios

Contraste é o que dá efeito: uma pausa antes do impacto, o vazio antes do caos. Se tudo se move ao mesmo tempo, nada chama atenção.

**Atuação: primeiro o pensamento, depois o movimento.**
- Olhar antes do corpo: o foco ou o cursor chega primeiro, o resto vem depois (o guia usa 4 quadros; ponto de partida, ajuste na prévia).
- Preparação: um recuo curto no sentido contrário antes do movimento grande.
- Amassa e estica: `scaleX` e `scaleY` em sentidos opostos, só em coisa com peso (pulo, batida).
- Sobra e acomoda: passa do ponto, volta e para, como mola; só onde o `STYLE` permite, com a curva nomeada nele.
- Velocidade nunca constante: o movimento acelera e freia.
- Pausa: depois da explosão, quase parado; a pausa dá força ao impacto.

**Composição: uma ideia por quadro.**
- Um destaque forte por cena; a cor de destaque em um elemento só.
- Silhueta clara: o elemento principal se reconhece pelo contorno, também na miniatura da folha de contato.
- Espaço vazio no começo faz o acúmulo parecer grande.
- Três camadas (frente, meio, fundo), movidas em velocidades diferentes, dão profundidade.
- Luz principal grande e macia de um lado, preenchimento fraco do outro (a sombra não fica preta), contorno por trás (separa do fundo).

**Câmera: cada movimento tem um motivo.** Em HTML a câmera é uma transformação (`translate`, `scale`) no contêiner da cena, e ela nunca fica totalmente parada (salvo `câmera: parada` do `STYLE` e a parada final).

| Movimento | Motivo |
|---|---|
| Começar colado e recuar | curiosidade |
| Girar devagar em volta (só 3D; em HTML, camadas em velocidades diferentes) | profundidade |
| Aproximar aos poucos | pressão |
| Avançar rápido | impacto |
| Chicote na troca de cena | energia |
| Abrir o quadro | revelação |

O render grava quadros nítidos, sem borrão de movimento: no chicote, um `filter: blur` curto proporcional à velocidade imita o borrão; confira o quadro.

**Foco guia o olho.** O que está longe do ponto de interesse desfoca de leve; texto para ler fica sempre nítido.

**Ritmo e cor.** Calma, acúmulo, caos, silêncio, impacto, respiro. A cor acompanha (exemplo do guia: fundo claro, branco na virada, quase preto no fim).

**Som.**
- O pico da música cai no impacto da tela e a trilha termina numa batida junto do último elemento (conta e `ffmpeg` na regra 10). Um som curto por ação; volume final -14 LUFS.
- A IA não ouve: confira com medidor (`-af ebur128`) e espectrograma; o gosto é seu.
- Efeito sem conta: síntese (`ffmpeg -f lavfi`, NumPy). Com conta: API de efeitos da ElevenLabs (`POST /v1/sound-generation`, `duration_seconds` de 0,5 a 30, prompt curto em inglês, ex. "single soft cute bubble pop UI notification, short, clean, dry"); o plano gratuito vale só para uso pessoal (página lida em 2026-12-05; confira antes de usar). Epidemic Sound é por assinatura. Ambos entram no `CREDITS.md` (regra 6).

## 2. Fluxo em sete passos

Seções citadas na tabela são do `SKILL.md`.

| Passo | Faça | Onde |
|---|---|---|
| 1. Referência | Peça a análise de um vídeo ou print antes de criar; "premium" sem exemplo não vale. | seção 1; folha de contato, seção 5 |
| 2. Quadro de teste | Um quadro parado da cena-chave, comparado com a referência; só depois anime. | seção 6, Rodadas |
| 3. Roteiro com tempo | Tabela: tempo, emoção (uma por cena), câmera, texto, som. Só material real; comentário inventado o público percebe. | regras 2 e 9 |
| 4. Prévia | Anime com os princípios do §1 e renderize um quadro por momento-chave, lado a lado. | seção 5, `--quadros` |
| 5. Render final | Só depois de conferir a prévia; se algo mudar, refaça só o trecho. | seção 5, `--de` e `--ate` |
| 6. Som | Princípios do §1 e a conta da regra 10. | regra 10 |
| 7. Revisão com print | A IA abre os quadros e se corrige antes de mostrar; depois vêm as correções com print. | seção 6; `pedido.md` da skill |

## 3. Prompts

Análise de referência (passo 1):

```text
Segue a referência: <arquivo de vídeo ou print>. Gere a folha de contato, olhe quadro a quadro e diga o que o faz parecer caro: material, luz, câmera, movimento, ritmo e texto. Depois diga o que mudaria no STYLE do meu vídeo. Não gere nada ainda.
```

Direção (passo 4):

```text
Antes de animar, escreva por cena: o que a coisa na tela "pensa", para onde o público olha, por que a câmera se move, o que está em foco e que contraste muda em relação à cena anterior. Use preparação, amassa e estica, sobra e pausa onde o STYLE permitir, e três camadas de profundidade. Movimento sem motivo, tire.
```

Autorrevisão (passo 7), antes de mostrar qualquer quadro:

```text
Renderize os quadros (--quadros), monte a folha de contato e procure: objeto atravessando outro, texto cortado, letras encostando, card sobre a legenda, quadro vazio, tremor, branco estourado e cor diferente da marca ou do STYLE, movimento em velocidade constante. Rode --leitura. Corrija e só depois me mostre.
```

A mensagem de correção (uma por linha, com o que não muda) está no `pedido.md` da skill.

Funciona: vídeo de referência e print com seta; um pedido por linha; dizer o que não muda; prévia barata antes do render; material real. Não funciona: "não gostei", "refaz", dez ideias numa frase; "premium" ou "mais bonito" sem exemplo; aceitar a primeira versão; deixar a IA decidir o gosto (ela executa, o olho é seu).

## 4. 3D (Blender)

Esta skill não faz 3D em Blender (cena 3D em WebGL dentro do HTML: §7). Estes fatos valem se o vídeo vier de uma cena 3D; a execução fica com as skills `blender-*`. "Lido" nos links abaixo quer dizer que a página abriu; o que sai dela está marcado.

- **Borrão de movimento:** calculado no Cycles. `Shutter` é o tempo em quadros: 1,0 borra o comprimento de um quadro. O guia usa 0,55 a 30 quadros por segundo (escolha do autor). Não vale para câmera ortográfica e as luzes não borram. Borrão sozinho não dá peso: o movimento precisa acelerar e frear.
- **Lente:** 50 mm do começo ao fim (escolha do guia); a câmera chega perto andando, sem zoom. Mudar a distância focal com a câmera andando dá o efeito dolly zoom.
- **Foco:** objeto ou distância de foco na câmera; `F-Stop` menor dá mais desfoque. Foco no rosto, menos desfoque onde há texto.
- **Pelo:** fio fino, denso e penteado na mesma direção; fio grosso e bagunçado vira grama. Dá para criar fios por Python (`bpy.types.Curves`) e, pela sugestão do guia, animar o balanço com Geometry Nodes.
- **Logo de vidro:** use os números exatos do SVG; fundo escuro, borda grossa e luz que aparece só no reflexo. Em fundo liso e claro o vidro parece plástico.
- **Cartões e texto:** dentro da cena 3D, na frente e atrás do personagem; colados por cima do vídeo pronto, o 2D sobre 3D entrega a mistura.
- **Render:** prévia barata antes do Full HD; se algo mudar, refaça só os quadros afetados. No Modal, um quadro por chamada (`starmap`) em GPUs L40S; o exemplo oficial (lido em 2026-12-05) leva uns 3 minutos para 4 s de 1080p a 60 quadros em 10 GPUs. Custo: quadros x segundos por quadro x preço por segundo (lista de 2026-12-05: US$ 0,000553/s na L40S; os 750 quadros a 9 s do guia dão uns US$ 3,7). Render com fundo transparente deixa trocar o fundo sem refazer o 3D.
- **Números do guia (do autor, não conferidos como regra):** 30 quadros por segundo, `Shutter` 0,55, lente de 50 mm, 2,17 milhões de fios, 750 quadros em Full HD, uns 9 s por quadro numa L40S, 128 a 256 amostras com redução de ruído, -14 LUFS, olhos 4 quadros à frente do corpo.

## 5. Personagem que fala

Método adaptado do artigo de Magdiel no X (link em Links): personagem 2D em SVG animado por dados, sem keyframe à mão. O código é escrito do zero; os números abaixo são escolhas do autor, não regras.

- **Rig:** o personagem é um SVG em peças (cabeça, tronco, braço, antebraço, coxa, perna), cada uma num `<g>` com o pivô na junta (pescoço, ombro, cotovelo, quadril, joelho). Uma pose é uma lista de ângulos por junta, guardada em `poses.json`; um ciclo (ex.: andar em 4 poses, a segunda metade espelhada) fica em `ciclos.json`. Troca de pose com 6 quadros de suavização na entrada e na saída.
- **Em twos:** a pose muda a cada 2 quadros, como no desenho feito à mão; em `renderAt(t)`, use o tempo arredondado `tq = Math.floor(t * fps / 2) * 2 / fps` para o corpo e o tempo real para câmera e texto.
- **Boca:** 9 desenhos de boca com os nomes do Rhubarb Lip Sync (A a F básicos; G, H e X opcionais, X é a boca em repouso). Gere o mapa da fala com `rhubarb -r phonetic -f json -o fala.mouth.json fala.wav` (`phonetic` para fala que não é inglês); o JSON traz `mouthCues`, uma lista de `{start, end, value}` em segundos. A boca de `renderAt(t)` é o `value` do item cujo intervalo contém `t`. Rhubarb é licença MIT.
- **Olhos:** piscada em 4 quadros (aberto, meio, fechado, meio) em segundos fixos do `cena.json`, nunca aleatório (regra 3); os olhos chegam antes do corpo (§1).
- **Cenário em camadas:** cada camada anda uma fração da câmera (no artigo: céu 0,05, prédios do fundo 0,3, prédios da frente 0,6, chão 1); a câmera é só `x` e zoom por quadro.
- **Fluxo:** `roteiro.md` → `shotlist.json` (um plano por linha) → animatic (quadros parados com o tempo de cada plano e a fala, revisado antes de animar) → `cena.json` (a folha de exposição: por plano, pose, ciclo, boca, piscada e câmera) → `render.mjs` → folha de contato → corrija só o JSON e renderize de novo o trecho.
- **Voz:** a do usuário ou narração local (Piper, voz pt-BR `faber` no artigo; licença do modelo de voz não conferida). Rode o Rhubarb no mesmo `.wav` que vai para o vídeo.

## 6. Vídeo de referência

O usuário passa o arquivo; não baixe vídeo de terceiros sem permissão. Método inspirado no segundo post de Magdiel, que estudou um vídeo do Bitmap Studio quadro a quadro.

- **Cortes:** `ffmpeg -i ref.mp4 -vf "select='gt(scene,0.3)',showinfo" -an -f null - 2>&1 | grep -o "pts_time:[0-9.]*"` lista o segundo de cada corte seco; a diferença entre cortes é a duração de cada plano. Transição cruzada não passa de 0,3: abaixe para 0,1 e confira os quadros.
- **Curva de movimento:** um segundo de um movimento num print só, `ffmpeg -ss <início> -t 1 -i ref.mp4 -vf "fps=30,scale=384:-1,tile=6x5" -frames:v 1 mov.png` (30 quadros; `fps=30` faz um vídeo de 60 fps caber no mesmo segundo). Distância entre posições crescendo é aceleração, diminuindo é freada; conte em quantos quadros o objeto chega e quantos fica parado.
- **Saída:** uma tabela por plano (tempo, duração, movimento, curva, texto, som), que vira o roteiro da regra 9; refaça tudo em desenho próprio (regra 6).

## 7. Cena 3D realista em WebGL

Para cena 3D dentro do vídeo HTML (mar, tempestade, caverna), sem Blender. Referências: o prompt de GMIDave ("In threeJS, make a quick game demo scene ... an extremely realistic thunderstorm with lightning, and ambient sound effects of a canoe boat in the middle of a storm") e o jogo Slopwater, do post de Theo. O bundle do Slopwater, aberto em 2026-12-11: Three.js r180 (`window.__THREE__`), `WebGLRenderer`, `FogExp2`, `InstancedMesh`, `Points`, `MeshPhysicalMaterial`, som por Web Audio (filtro, reverberação, oscilador) e nenhum modelo ou áudio carregado de arquivo; nenhuma passada de bloom. O realismo vem de luz, neblina, partículas e movimento, não de arquivos prontos. Os autores dizem que um modelo de IA escreveu as cenas; não conferido.

- **Arquivo único:** escreva a cena num `.js` que importa `three` (versão fixada) e empacote com `npx esbuild@0.25.0 cena.js --bundle --format=iife --minify --outfile=cena.bundle.js`; cole o bundle num `<script>` do HTML (a skill pede um arquivo que abre offline). Rode o grep da regra 3 na `cena.js`, não no HTML: o three 0.180 empacotado tem 18 `Math.random` próprios.
- **Determinístico (regra 3):** tudo é função de `t`. Ondas: soma de senos em `x`, `z` e `t`. Chuva e bolhas: posições sorteadas uma vez com semente (`mulberry32(42)`) e deslocadas por `t` com módulo. Raio: lista fixa de segundos, intensidade `exp(-(t - s) * 12)`; o tremor da câmera é proporcional ao raio. Física que acumula passo a passo: simule do zero até `t` com passo fixo, ou pré-calcule.
- **Visual:** fundo quase preto, `scene.fog = new THREE.FogExp2(cor, 0.035)` da mesma cor do horizonte, `ACESFilmicToneMapping`, luz ambiente fraca e uma luz forte só no raio; brilho de lanterna, sonar ou bioluminescência por material emissivo; partículas com `Points` ou `InstancedMesh`. Bloom (`UnrealBloomPass`, em `three/examples/jsm/postprocessing`) é opcional e custa tempo de render.
- **Som:** áudio nunca gravado do navegador (seção 4 do `SKILL.md`). Sintetize no `ffmpeg` com a mesma lista de segundos: `ffmpeg -filter_complex "anoisesrc=color=pink:amplitude=0.3,highpass=f=400,lowpass=f=6000[chuva];anoisesrc=color=brown:amplitude=0.9,lowpass=f=120,volume='if(gte(t,2.1),exp(-(t-2.1)*1.5),0)':eval=frame[trovao];[chuva][trovao]amix=inputs=2:normalize=0,loudnorm=I=-20:TP=-2,aresample=48000" -t 6 -ac 2 -c:a aac tempestade.m4a` (chuva = ruído rosa filtrado, trovão = ruído marrom grave com decaimento no segundo do raio). Ou efeito com licença livre, no `CREDITS.md`.
- **Conferência:** quadro do raio e quadro calmo com `--quadros`; nenhum preto (WebGL que falhou sai preto) e o raio cai no mesmo segundo do trovão. Captura sem janela testada em 2026-12-11: cena Three.js 0.180 de 6 s gravou 180 quadros 1280x720 sem preto.

## 8. Cena 3D estilizada em C++ (atlas cpp-3d-styles)

Para um look 3D de material (argila, tinta na água, papel, Bauhaus) que a §7 não dá. Fonte: o atlas [cpp-3d-styles](https://github.com/petergpt/cpp-3d-styles), 630 estilos, cada um com um filme mudo de 6 s, uma receita e um programa C++ que roda offline. O repositório não declara licença (lido em 2026-12-12): estude a técnica e escreva o C++ do vídeo entregue; código dele só entra no vídeo com permissão escrita do autor (regra 6).

- **Pegar:** `git clone --depth 1 https://github.com/petergpt/cpp-3d-styles.git` numa pasta própria, fora do repositório do vídeo (99 MB; a biblioteca completa de 1,1 GB não é preciso). Rode `python3 -I styles.py <comando>` na raiz do clone.
- **Escolher:** `find "<duas ou três pistas de material, luz ou tempo>" --limit 3` (`--simple` para um look contido, `--classics` para um estilo conhecido); leve até três ao usuário e recomende um. `show N` dá a receita (forma, superfície, luz, movimento e o quadro de conferência); `related N` acha um vizinho; `sample N x.mp4` copia o filme de 6 s, mas o clone só traz os dos estudos 113 e 503; para os outros, `extract` e `bash run.sh` renderizam o filme (testado em 2026-12-12).
- **Estudar:** `extract N <pasta>`; leia `README.md`, `run.sh` e `src/*/build.sh` antes de rodar (pedem clang++ com C++20, ffmpeg e ffprobe; nada de rede). `bash run.sh --preview 56` grava um PNG em `src/<n>/scratch/`; `bash run.sh --frames 24 --output teste.mp4` grava 1 s (estudo 603 em 2026-12-12: uns 6 s de CPU no Mac). Anote duas propriedades visíveis para levar (ex.: um material fosco só, luz rasante nas dobras) e troque sujeito, ação e câmera pelos da história. O `run.sh` do estudo só vai até o quadro 143 (6 s); cena própria mais longa compila com `bash run.sh --solo shot.cpp --frames <n> --output <novo>.mp4`.
- **Provar o trecho difícil:** antes do filme todo, renderize em movimento a aproximação, a ação decisiva e a consequência do plano mais difícil, na resolução final; um quadro parado bonito não prova movimento. Compare quadros iguais com o estudo; nos estudos 1 a 500, `bash run.sh --control` tira a propriedade escolhida e mostra o que ela vale.
- **Formato:** o script do estudo sai em 16:9 a 24 fps, BT.709, largura múltipla de 32 (`--width 1920` dá 1920x1080). Serve para a Entrega (1920x1080, 30 fps no fim, seção 3); o modo Redes é 9:16 e o atlas não faz 9:16 (recorte não testado). Antes de juntar, passe o clipe para 30 fps: `ffmpeg -i cena.mp4 -vf "fps=30,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709" -c:v libx264 -crf 18 -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart cena30.mp4` (testado em 2026-12-12: 1920x1080, 30/1, BT.709); ele repete um quadro a cada quatro, o que treme em movimento lento, então prefira câmera e ação que não deslizem devagar. Junte as partes, todas a 1920x1080 e 30 fps, com `ffmpeg -f concat -safe 0 -i lista.txt -c:v libx264 -crf 18 -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart final.mp4` (testado em 2026-12-12 com duas partes iguais: mantém o fps e o BT.709).
- **Conferência:** a seção 6 do `SKILL.md` vale para o MP4 final. Linha no `CREDITS.md`: "técnica estudada no atlas cpp-3d-styles (petergpt), sem licença declarada; C++ próprio, nenhum código dele no vídeo".

## Ferramentas

O guia monta tudo com código. Para vídeo em HTML, só Playwright e FFmpeg já estão nesta skill (`render.mjs`); o resto vale para 3D e som.

| Ferramenta | Papel no fluxo | Link |
|---|---|---|
| Claude Code (Opus 5.5 no guia) | escreve o código, anima e revisa | https://code.claude.com/docs |
| T3 Code | o app onde se conversa com o agente (código aberto, licença MIT) | https://github.com/pingdotgg/t3code |
| Blender + Cycles | 3D controlado por Python; Cycles é o renderizador | https://docs.blender.org/manual/en/latest/render/cycles/index.html |
| Modal | placas de vídeo na nuvem, pagas por segundo | https://modal.com/docs/examples/blender_video |
| ElevenLabs | efeitos sonoros a partir de texto | https://elevenlabs.io/sound-effects |
| Epidemic Sound | trilha licenciada, por assinatura | https://epidemicsound.com |
| Playwright | HTML vira imagem (cartões e textos) | https://playwright.dev/python |
| FFmpeg | junta quadros e som | https://ffmpeg.org |
| Funnel Display | fonte do guia; licença não lida, confira antes (regra 6) | https://fonts.google.com/specimen/Funnel+Display |

## Links

Todos os links do guia, com o que aconteceu ao abrir (2026-12-05). "(não lido)" = não abriu ou só o título abriu; nada foi tirado dele.

- Exemplo de curta 3D feito só com código, lido; nada copiado, e o repositório não declara licença (só a ideia de a IA medir o que não ouve): https://github.com/awesomeguy2323/keep-warm
- Post de referência visual do guia, no X: https://x.com/ChatGPT/status/2128207254822519192 (não lido), erro 402
- T3 Code, lido: https://github.com/pingdotgg/t3code
- Documentação do Claude Code, só a visão geral: https://code.claude.com/docs
- Baixar o Blender: https://blender.org/download (não lido), erro 403
- Manual do Cycles, lido: https://docs.blender.org/manual/en/latest/render/cycles/index.html
- Fios por Python, lido: https://docs.blender.org/api/current/bpy.types.Curves.html
- Geometry Nodes, só o índice: https://docs.blender.org/manual/en/latest/modeling/geometry_nodes/index.html
- Borrão de movimento no Cycles, lido: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/motion_blur.html
- Câmera e foco no Blender, lido: https://docs.blender.org/manual/en/latest/render/cameras.html
- Blender no Modal, lido: https://modal.com/docs/examples/blender_video
- Preços do Modal, lido: https://modal.com/pricing
- Efeitos sonoros (planos e licença), lido: https://elevenlabs.io/sound-effects
- API de efeitos sonoros, lido: https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert
- Epidemic Sound, lido (só a página inicial): https://epidemicsound.com
- Pixar in a Box, curso grátis segundo o guia; a página não informa preço: https://pixar.com/pixar-in-a-box
- Artigo de Lasseter, 1987, só o resumo: https://history.siggraph.org/learning/principles-of-traditional-animation-applied-to-3d-computer-animation-by-lasseter/ (texto completo não lido)
- Os 12 princípios, lido: https://en.wikipedia.org/wiki/Twelve_basic_principles_of_animation
- Fonte Funnel Display: https://fonts.google.com/specimen/Funnel+Display (não lido), só o título abriu
- Playwright, só a página inicial: https://playwright.dev/python
- FFmpeg, só a página inicial: https://ffmpeg.org
- Promoção no fim do guia: https://dougbot.app (não lido), só o título abriu

Links das §5 a §7, abertos em 2026-12-11:

- Artigo de Magdiel sobre personagem animado por dados, lido: https://x.com/magdiel_rb/status/2131187306065211549
- Post de Magdiel estudando o vídeo do Bitmap Studio, lido: https://x.com/magdiel_rb/status/2125181804118458747
- Post do Bitmap Studio, do storyboard à tela, lido: https://x.com/bitmapstudio/status/2124906133660094712
- Rhubarb Lip Sync (README e LICENSE, MIT), lido: https://github.com/DanielSWolf/rhubarb-lip-sync
- Post de GMIDave com o prompt da tempestade, lido: https://x.com/GMIDave/status/2131484349023334851
- Post de Theo sobre o Slopwater, lido: https://x.com/theo/status/2131472985521607127
- Jogo Slopwater, página e bundle inspecionados, não jogado: https://games.tslop.org/slopwater/
- Atlas cpp-3d-styles (README, AGENTS.md, a skill `code-to-video-cpp` e o estudo 603 renderizado), lido em 2026-12-12: https://github.com/petergpt/cpp-3d-styles

## Fontes

Guia público em português sobre um curta 3D feito com código, colado em 2026-12-05, sem URL; provavelmente o artigo já citado no `SKILL.md`, mas não verifiquei. Os fatos da §4 vêm das páginas "lido" acima; os princípios, do guia e da página dos 12 princípios.
