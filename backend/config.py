import os

REDIS_HOST = os.environ.get('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.environ.get('REDIS_PORT', 6379))

PROXY_COUNT = int(os.environ.get('PROXY_COUNT', 0))

MAX_DB_KEYS = int(os.environ.get('MAX_DB_KEYS', 60000))

RATE_LIMITS = {
    'state': "30 per minute",
    'save': "10 per second;120 per minute",
    'new_save': "20 per hour;100 per day",
    'new_save_global': "2000 per day",
    'reset': "5 per minute",
}

MAX_CONTENT_LENGTH = 16 * 1024

TTL_SECONDS = 2592000

DEFAULT_STATE = {
    "trombones": 0,
    "production_rate": 0,
    "upgrades": {}
}
