import os

# Redis
REDIS_HOST = os.environ.get('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.environ.get('REDIS_PORT', 6379))

PROXY_COUNT = int(os.environ.get('PROXY_COUNT', 0))

RATE_LIMITS = {
    'state': "30 per minute",
    'save': "10 per second;120 per minute",
    'new_save': "20 per hour;100 per day",
    'reset': "5 per minute",
}

# Taille max d'une requête (une sauvegarde normale fait quelques centaines d'octets)
MAX_CONTENT_LENGTH = 16 * 1024

# TTL pour les sauvegardes (30 jours en secondes)
TTL_SECONDS = 2592000

# Etat par défaut d'un nouveau joueur
DEFAULT_STATE = {
    "trombones": 0,
    "production_rate": 0,
    "upgrades": {}
}
