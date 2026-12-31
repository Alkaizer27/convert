# Bot de Parafusos (Screw Puzzle Bot)

Bot que joga automaticamente jogos de puzzle de parafusos (como Screw Jam, Nuts & Bolts).
Usa visao computacional para detectar parafusos, classificar cores e decidir qual desparafusar.

## Como funciona

1. **Captura de tela** via ADB (celular Android conectado por USB)
2. **Visao computacional** com OpenCV detecta parafusos e suas cores
3. **IA/Estrategia** decide qual parafuso remover para melhor progresso
4. **Automacao** envia toques no celular via ADB

## Requisitos

- Python 3.8+
- Android com **Depuracao USB** ativada
- ADB (Android Debug Bridge) instalado no computador
- Cabo USB

### Instalar dependencias

```bash
pip install -r requirements.txt
```

### Instalar ADB

- **Windows**: Baixe [Platform Tools](https://developer.android.com/tools/releases/platform-tools) e adicione ao PATH
- **Mac**: `brew install android-platform-tools`
- **Linux**: `sudo apt install adb`

### Ativar Depuracao USB no celular

1. Configuracoes > Sobre o telefone > toque 7x no "Numero da versao"
2. Volte em Configuracoes > Opcoes de desenvolvedor > ative "Depuracao USB"
3. Conecte o cabo USB e aceite a permissao no celular

## Uso

### Modo automatico (joga sozinho)
```bash
cd bot
python main.py --auto --advanced
```

### Modo passo a passo (espera Enter para cada jogada)
```bash
python main.py --step
```

### Modo visualizacao (apenas analisa, nao joga)
```bash
python main.py
```

### Com overlay visual (mostra janela no computador)
```bash
python main.py --auto --overlay
```

### Testar com uma imagem (sem celular)
```bash
python main.py --image screenshot.jpg --debug
```

### Calibrar deteccao de cores
```bash
python calibrate.py screenshot.jpg
```

## Opcoes

| Flag | Descricao |
|------|-----------|
| `--auto` | Joga automaticamente |
| `--step` | Passo a passo (Enter para jogar) |
| `--overlay` | Janela visual com estado do jogo |
| `--debug` | Salva imagens com anotacoes em `debug_output/` |
| `--advanced` | Solver com lookahead (mais inteligente) |
| `--image ARQUIVO` | Analisa uma imagem (modo teste) |
| `--device SERIAL` | Especifica dispositivo ADB |
| `--delay SEGUNDOS` | Tempo entre jogadas (padrao: 0.8) |

## Arquitetura

```
bot/
  main.py        - Ponto de entrada e loop principal
  capture.py     - Captura de tela via ADB + envio de toques
  vision.py      - Deteccao de parafusos e classificacao de cores
  solver.py      - Estrategia/IA para escolher jogadas
  overlay.py     - Overlay visual (janela no computador)
  calibrate.py   - Ferramenta de calibracao de cores
  config.py      - Configuracoes ajustaveis
```

## Estrategia do Solver

O bot prioriza:
1. Completar caixas (3+ parafusos da mesma cor)
2. Adicionar a caixas com cores ja presentes
3. Cores que estao na fila de espera
4. Parafusos que desbloqueiam outros ao serem removidos
5. Evitar encher caixas com cores misturadas

## Dicas

- Se a deteccao nao for boa, use `calibrate.py` para ajustar os ranges de cor HSV
- Ajuste `config.py` para adaptar ao tamanho/resolucao do seu celular
- O `--delay` pode ser reduzido para jogar mais rapido (0.3 - 0.5s)
- Use `--debug` para ver o que o bot esta "vendo"
