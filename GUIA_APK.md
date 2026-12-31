# ScrewBot - Guia Completo do Projeto Android APK

## O que e o ScrewBot

Bot que joga o jogo Screw Puzzle (Screw Jam / Nuts & Bolts) automaticamente no celular Android. Ele analisa a tela em tempo real, detecta os parafusos e suas cores, decide qual desparafusar usando IA com lookahead de ate 5 jogadas, e pode tocar automaticamente na tela.

---

## Arquitetura do App

```
+------------------------------------------+
|            Celular Android               |
|                                          |
|  +-------------+    +----------------+  |
|  | Jogo (Screw |    | ScrewBot APK   |  |
|  | Puzzle)     |    |                |  |
|  |             |    | MediaProjection|  |
|  |  tela do    |<---| (captura tela) |  |
|  |  jogo       |    |                |  |
|  |             |<---| Accessibility  |  |
|  |             |    | Service        |  |
|  |             |    | (envia toques) |  |
|  +-------------+    +----------------+  |
+------------------------------------------+
```

### APIs Android utilizadas

| API | Funcao | Root necessario |
|-----|--------|-----------------|
| MediaProjection | Captura de tela do jogo | Nao |
| AccessibilityService | Enviar toques automaticos | Nao |
| WindowManager (TYPE_APPLICATION_OVERLAY) | Bolha flutuante sobre o jogo | Nao |

### Dois modos de operacao

1. **Modo Sugestao**: Overlay mostra seta verde apontando qual parafuso clicar. O usuario clica.
2. **Modo Automatico**: O bot clica sozinho nos parafusos usando AccessibilityService.

---

## Estrutura do Projeto

```
android-app/
├── build.gradle.kts                    # Config raiz do Gradle
├── settings.gradle.kts                 # Modulos do projeto
├── gradle.properties                   # Propriedades do Gradle
└── app/
    ├── build.gradle.kts                # Dependencias do app
    └── src/main/
        ├── AndroidManifest.xml         # Permissoes e servicos
        ├── java/com/screwbot/
        │   ├── ScrewBotApp.kt          # Application - inicializa OpenCV
        │   ├── MainActivity.kt         # Tela principal com controles
        │   ├── service/
        │   │   ├── OverlayService.kt   # Servico de overlay + captura + analise
        │   │   └── AutoTapService.kt   # Servico de acessibilidade (auto-tap)
        │   ├── vision/
        │   │   └── ScrewDetector.kt    # Deteccao de parafusos com OpenCV
        │   └── solver/
        │       └── ScrewSolverEngine.kt # IA com busca em arvore
        └── res/
            ├── layout/
            │   ├── activity_main.xml    # Layout da tela principal
            │   └── overlay_bubble.xml   # Layout da bolha flutuante
            ├── drawable/
            │   ├── bg_bubble.xml        # Background da bolha
            │   ├── ic_bot.xml           # Icone do app
            │   └── ic_arrow.xml         # Seta verde de sugestao
            ├── values/
            │   ├── strings.xml          # Textos do app
            │   └── themes.xml           # Tema Material dark
            └── xml/
                └── accessibility_config.xml # Config do AccessibilityService
```

---

## Stack Tecnologica

| Componente | Tecnologia | Versao |
|-----------|-----------|--------|
| Linguagem | Kotlin | 1.9.22 |
| Build | Gradle KTS | 8.2.0 |
| Min SDK | Android 8.0 (API 26) | - |
| Target SDK | Android 14 (API 34) | - |
| Visao computacional | OpenCV Android | 4.9.0 |
| UI | Material Components | 1.11.0 |
| AndroidX | Core KTX, AppCompat | 1.12.0, 1.6.1 |

---

## Componentes Detalhados

### 1. ScrewDetector.kt (Visao Computacional)

Detecta parafusos na tela usando OpenCV:

- **HoughCircles**: Detecta circulos (parafusos) na imagem em escala de cinza
- **Classificacao HSV**: Identifica a cor de cada parafuso por ranges HSV
- **Padrao de cruz**: Verifica se o centro tem padrao de cruz (confirma que e parafuso)
- **Deteccao de bloqueio**: Parafusos sobrepostos sao marcados como bloqueados
- **Agrupamento de shapes**: Parafusos proximos na mesma camada sao agrupados em pecas

Cores detectadas: rosa, vermelho, laranja, amarelo, verde, ciano, azul, roxo, magenta, marrom

### 2. ScrewSolverEngine.kt (IA)

Decide qual parafuso remover usando busca em arvore:

- **SimState**: Estado simulado do jogo (parafusos, caixas, slots)
- **Busca recursiva**: Profundidade configuravel de 2 a 5 jogadas
- **Poda**: Avalia no maximo 6 candidatos por nivel para manter a performance
- **Simulacao completa**: Remove parafuso -> coloca na caixa -> verifica se 4 iguais completam -> libera slots -> desbloqueia vizinhos
- **Cadeia de desbloqueio**: Entende que remover todos os parafusos de uma peca libera as pecas de baixo

Criterios de pontuacao:
- +200 se completa caixa (4 da mesma cor)
- +90 se ja tem 2 da mesma cor na caixa
- +45 se ja tem 1 da mesma cor na caixa
- +30 se tem 4+ dessa cor no tabuleiro (pode completar)
- +25 por cada vizinho bloqueado que desbloqueia
- +35 bonus se desbloqueia vizinho da mesma cor (combo)
- -100 se vai lotar caixa com cor nova e so tem 1 slot vazio
- -40 se cor solitaria (1 no tabuleiro) sem match na caixa

### 3. OverlayService.kt (Servico Principal)

Servico foreground que roda em background:

- Captura frames da tela via MediaProjection + ImageReader
- Analisa cada frame com ScrewDetector
- Escolhe jogada com ScrewSolverEngine
- Mostra bolha flutuante arrastavel com status
- Mostra seta verde apontando pro parafuso escolhido
- No modo auto, envia toque via AutoTapService
- Intervalo de analise: 1.5 segundos entre frames

### 4. AutoTapService.kt (Auto-Tap)

AccessibilityService que envia toques na tela:

- Usa GestureDescription API para simular toques
- Singleton acessivel pelo OverlayService
- Precisa ser ativado manualmente pelo usuario em Configuracoes > Acessibilidade

### 5. MainActivity.kt (Tela Principal)

Interface do usuario:

- Switch para alternar entre modo Sugestao e Automatico
- SeekBar para ajustar profundidade da IA (2-5 jogadas)
- Botao Iniciar/Parar
- Verificacao de permissoes (overlay, captura de tela, acessibilidade)
- Minimiza automaticamente ao iniciar (vai pro jogo)

---

## Permissoes Necessarias

| Permissao | Tipo | Como ativar |
|-----------|------|-------------|
| SYSTEM_ALERT_WINDOW | Runtime | O app abre a tela de config automaticamente |
| MediaProjection | Runtime | Popup do sistema ao iniciar (aceitar uma vez) |
| FOREGROUND_SERVICE | Manifest | Automatica |
| FOREGROUND_SERVICE_MEDIA_PROJECTION | Manifest | Automatica |
| POST_NOTIFICATIONS | Runtime | Notificacao do servico foreground |
| BIND_ACCESSIBILITY_SERVICE | Sistema | Configuracoes > Acessibilidade > ScrewBot (so modo auto) |

---

## Como Compilar e Gerar o APK

### Prerequisitos

1. Android Studio instalado (ultima versao)
2. Android SDK 34 instalado
3. JDK 17

### Passos

1. Abrir o Android Studio
2. File > Open > selecionar a pasta `android-app/`
3. Aguardar o Gradle sincronizar
4. Build > Build Bundle(s) / APK(s) > Build APK(s)
5. APK gerado em: `app/build/outputs/apk/debug/app-debug.apk`

### Instalar no celular

**Via ADB (cabo USB):**
```bash
adb install app/build/outputs/apk/debug/app-debug.apk
```

**Via arquivo:**
1. Copiar o APK pro celular
2. Abrir o arquivo no celular
3. Permitir "Fontes desconhecidas" se solicitado
4. Instalar

---

## Como Usar o App

### Primeira vez

1. Abrir o **ScrewBot** no celular
2. Conceder permissao de **Sobrepor outros apps** (o app te leva la)
3. Se quiser modo automatico: ativar **Acessibilidade** em Configuracoes > Acessibilidade > ScrewBot
4. Aceitar a **captura de tela** quando o popup aparecer

### Uso normal

1. Abrir o ScrewBot
2. Escolher modo: Sugestao ou Automatico
3. Ajustar jogadas a frente (3 recomendado)
4. Tocar INICIAR BOT
5. O app minimiza sozinho
6. Abrir o jogo de parafusos
7. A bolha do ScrewBot aparece no canto da tela
8. Setas verdes apontam qual parafuso jogar
9. No modo auto, o bot toca sozinho

### Controles

- **Arrastar a bolha**: segure e arraste pra mover a bolha de posicao
- **Voltar pro ScrewBot**: toque na notificacao ou abra o app de novo
- **Parar o bot**: abra o app e toque PARAR BOT

---

## Fluxo do Jogo

```
1. Bot captura screenshot da tela (MediaProjection)
         |
2. OpenCV converte pra HSV e detecta circulos (HoughCircles)
         |
3. Classifica cor de cada parafuso por ranges HSV
         |
4. Detecta bloqueio (quais parafusos estao cobertos)
         |
5. Agrupa parafusos em pecas (shapes)
         |
6. IA faz busca em arvore de N jogadas a frente
   - Simula cada caminho possivel
   - Calcula pontuacao (completar caixa, desbloquear, etc)
   - Escolhe o caminho com maior pontuacao total
         |
7. Mostra seta verde no parafuso escolhido
         |
8. (Modo auto) Envia toque via AccessibilityService
         |
9. Espera 1.5s e repete do passo 1
```

---

## Logica de Cores (HSV Ranges)

| Cor | H min | H max | S min | V min |
|-----|-------|-------|-------|-------|
| rosa | 140 | 175 | 60 | 120 |
| vermelho | 0 | 8 | 80 | 120 |
| laranja | 8 | 22 | 80 | 120 |
| amarelo | 22 | 35 | 80 | 120 |
| verde | 35 | 85 | 60 | 80 |
| ciano | 85 | 100 | 60 | 80 |
| azul | 100 | 130 | 60 | 80 |
| roxo | 130 | 145 | 40 | 80 |
| magenta | 145 | 165 | 40 | 80 |
| marrom | 5 | 20 | 40 | 40 |

---

## Mecanica do Jogo (Regras)

- Pecas geometricas (triangulos, cruzes, retangulos) se sobrepoem no tabuleiro
- Cada peca e presa por parafusos coloridos
- Tocar num parafuso remove ele e coloca sua cor na caixa coletora (topo)
- Cada caixa tem 4 slots
- Quando 4 parafusos da mesma cor enchem uma caixa, ela limpa (libera os 4 slots)
- Se a caixa lotar com cores diferentes, o jogador perde
- Pecas de cima bloqueiam acesso aos parafusos das pecas de baixo
- Remover todos os parafusos de uma peca remove ela, liberando as de baixo
- Estrategia chave: as vezes precisa remover 4-5 parafusos de uma peca inteira so pra liberar parafusos importantes embaixo

---

## Projeto Python (via USB) - Alternativa

O repositorio tambem contem uma versao Python que roda no computador e controla o celular via ADB/cabo USB. Veja a pasta `bot/` e o `bot/README.md`.

Comparacao:

| | APK (celular) | Python (USB) |
|--|--------------|-------------|
| Onde roda | No celular | No computador |
| Conexao | Nenhuma | Cabo USB |
| Performance | Celular processa | PC processa (mais rapido) |
| Praticidade | So o celular | Precisa PC + cabo |
| Root | Nao | Nao |
| Captura | MediaProjection API | ADB screencap |
| Toques | AccessibilityService | ADB input tap |
