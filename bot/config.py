"""Configuracao do bot de parafusos."""

# Conexao ADB
ADB_HOST = "127.0.0.1"
ADB_PORT = 5037

# Regiao do jogo na tela (sera detectada automaticamente, mas pode ser ajustada)
# Formato: (x_min, y_min, x_max, y_max) em pixels da screenshot
GAME_REGION = None  # None = tela inteira

# Cores dos parafusos em HSV (matiz, saturacao, valor)
# Cada cor tem um range [H_min, S_min, V_min, H_max, S_max, V_max]
SCREW_COLORS = {
    "rosa":     {"lower": (140, 50, 100), "upper": (170, 255, 255)},
    "vermelho": {"lower": (0, 80, 100),   "upper": (10, 255, 255)},
    "vermelho2":{"lower": (170, 80, 100), "upper": (180, 255, 255)},
    "laranja":  {"lower": (10, 80, 100),  "upper": (25, 255, 255)},
    "amarelo":  {"lower": (25, 80, 100),  "upper": (35, 255, 255)},
    "verde":    {"lower": (35, 50, 100),  "upper": (85, 255, 255)},
    "azul":     {"lower": (85, 50, 100),  "upper": (130, 255, 255)},
    "roxo":     {"lower": (130, 50, 100), "upper": (145, 255, 255)},
    "marrom":   {"lower": (10, 50, 50),   "upper": (20, 200, 150)},
}

# Parametros de deteccao de parafusos (HoughCircles)
SCREW_MIN_RADIUS = 15
SCREW_MAX_RADIUS = 40
SCREW_MIN_DIST = 30
SCREW_HOUGH_PARAM1 = 50
SCREW_HOUGH_PARAM2 = 30

# Regioes da tela (proporcionais, 0.0 a 1.0)
BOX_REGION_TOP = 0.05
BOX_REGION_BOTTOM = 0.18
QUEUE_REGION_TOP = 0.18
QUEUE_REGION_BOTTOM = 0.22
PLAY_REGION_TOP = 0.22
PLAY_REGION_BOTTOM = 0.85

# Slots por caixa
SLOTS_PER_BOX = 4
MAX_BOXES = 4

# Tempo entre acoes (segundos)
ACTION_DELAY = 0.8
SCREENSHOT_DELAY = 0.5
ANIMATION_WAIT = 1.2

# IA / Solver
SOLVER_DEPTH = 3        # Quantas jogadas pensar a frente (3-5)
SOLVER_MAX_BRANCH = 6   # Candidatos por nivel da busca

# Modo debug - salva imagens com anotacoes
DEBUG = True
DEBUG_DIR = "debug_output"
