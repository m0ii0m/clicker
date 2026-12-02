import pytest
from redis.exceptions import ResponseError
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from config import RATE_LIMITS
from services.redis_service import redis_service


@pytest.fixture
def client():
    app = create_app({'TESTING': True, 'RATELIMIT_ENABLED': False})
    with app.test_client() as client:
        yield client


@pytest.fixture
def limited_client():
    app = create_app({'TESTING': True, 'RATELIMIT_STORAGE_URI': 'memory://', 'PROXY_COUNT': 2})
    with app.test_client() as client:
        yield client


def test_get_state_missing_header(client):
    rv = client.get('/api/state')
    assert rv.status_code == 400
    assert b"User ID missing" in rv.data


def test_get_state_valid(client):
    rv = client.get('/api/state', headers={'X-User-ID': 'test_user'})
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert "trombones" in json_data


def test_save_and_load(client):
    save_data = {"trombones": 42, "production_rate": 3, "upgrades": {"zone": 2}}
    rv = client.post('/api/save',
                     json=save_data,
                     headers={'X-User-ID': 'test_cycle'})
    assert rv.status_code == 200

    rv = client.get('/api/state', headers={'X-User-ID': 'test_cycle'})
    json_data = rv.get_json()
    assert json_data["trombones"] == 42
    assert json_data["upgrades"]["zone"] == 2


def test_reset(client):
    rv = client.delete('/api/reset', headers={'X-User-ID': 'test_reset'})
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data["trombones"] == 0


def test_offline_seconds(client):
    client.post('/api/save', json={"trombones": 10}, headers={'X-User-ID': 'test_offline'})

    rv = client.get('/api/state', headers={'X-User-ID': 'test_offline'})
    json_data = rv.get_json()
    assert 0 <= json_data["offline_seconds"] < 5
    assert "last_saved" not in json_data


def test_save_invalid_body(client):
    rv = client.post('/api/save', json=[1, 2, 3], headers={'X-User-ID': 'test_invalid'})
    assert rv.status_code == 400


@pytest.mark.parametrize("state", [
    {"trombones": -5},
    {"trombones": "1000"},
    {"trombones": True},
    {"trombones": 10, "upgrades": {"zone": -1}},
    {"trombones": 10, "upgrades": {"zone": 1.5}},
    {"trombones": 10, "upgrades": {"Zone Résidentielle": 1}},
    {"trombones": 10, "bonuses": "boost_zone"},
    {"trombones": 10, "bonuses": [42]},
])
def test_save_rejects_malformed_state(client, state):
    rv = client.post('/api/save', json=state, headers={'X-User-ID': 'test_malformed'})
    assert rv.status_code == 400


def test_save_rejects_non_finite_number(client):
    rv = client.post('/api/save', data='{"trombones": Infinity}',
                     content_type='application/json',
                     headers={'X-User-ID': 'test_infinity'})
    assert rv.status_code == 400


def test_save_strips_unknown_fields(client):
    save_data = {"trombones": 5, "upgrades": {}, "bonuses": ["boost_zone", "boost_zone"], "admin": True}
    client.post('/api/save', json=save_data, headers={'X-User-ID': 'test_strip'})

    json_data = client.get('/api/state', headers={'X-User-ID': 'test_strip'}).get_json()
    assert "admin" not in json_data
    assert json_data["bonuses"] == ["boost_zone"]


def test_save_payload_too_large(client):
    rv = client.post('/api/save', json={"trombones": 1, "padding": "x" * 20000},
                     headers={'X-User-ID': 'test_big'})
    assert rv.status_code == 413


@pytest.mark.parametrize("user_id", ["a" * 65, "user id", "../etc", "user:1"])
def test_invalid_user_id(client, user_id):
    rv = client.get('/api/state', headers={'X-User-ID': user_id})
    assert rv.status_code == 400
    assert b"Invalid user ID" in rv.data


def test_rate_limit(limited_client):
    headers = {'X-User-ID': 'test_rate', 'X-Forwarded-For': '203.0.113.1, 10.0.0.1'}
    codes = [limited_client.delete('/api/reset', headers=headers).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]
    rv = limited_client.delete('/api/reset', headers=headers)
    assert rv.get_json() == {"error": "Too many requests"}


def test_rate_limit_per_client_ip(limited_client):
    for i in range(5):
        headers = {'X-User-ID': 'test_rate_ip', 'X-Forwarded-For': f'1.2.3.{i}, 203.0.113.1, 10.0.0.1'}
        assert limited_client.delete('/api/reset', headers=headers).status_code == 200
    headers['X-Forwarded-For'] = '9.9.9.9, 203.0.113.1, 10.0.0.1'
    assert limited_client.delete('/api/reset', headers=headers).status_code == 429

    other = {'X-User-ID': 'test_rate_ip', 'X-Forwarded-For': '203.0.113.2, 10.0.0.1'}
    assert limited_client.delete('/api/reset', headers=other).status_code == 200


def test_rate_limit_ipv6_per_64(limited_client):
    for i in range(1, 6):
        headers = {'X-User-ID': 'test_rate_v6', 'X-Forwarded-For': f'2001:db8:1:1::{i}, 10.0.0.1'}
        assert limited_client.delete('/api/reset', headers=headers).status_code == 200
    headers['X-Forwarded-For'] = '2001:db8:1:1:ffff::99, 10.0.0.1'
    assert limited_client.delete('/api/reset', headers=headers).status_code == 429

    other = {'X-User-ID': 'test_rate_v6', 'X-Forwarded-For': '2001:db8:1:2::1, 10.0.0.1'}
    assert limited_client.delete('/api/reset', headers=other).status_code == 200


def test_new_save_limit(limited_client):
    limited_client.application.config['RATE_LIMITS'] = {**RATE_LIMITS, 'save': "1000 per minute", 'new_save': "3 per hour"}
    ids = [f'test_new_save_{i}' for i in range(4)]
    for user_id in ids:
        redis_service.delete_game(user_id)
    headers = {'X-Forwarded-For': '203.0.113.7, 10.0.0.1'}
    try:
        for user_id in ids[:3]:
            rv = limited_client.post('/api/save', json={"trombones": 1}, headers={**headers, 'X-User-ID': user_id})
            assert rv.status_code == 200
        rv = limited_client.post('/api/save', json={"trombones": 1}, headers={**headers, 'X-User-ID': ids[3]})
        assert rv.status_code == 429

        rv = limited_client.post('/api/save', json={"trombones": 2}, headers={**headers, 'X-User-ID': ids[0]})
        assert rv.status_code == 200
    finally:
        for user_id in ids:
            redis_service.delete_game(user_id)


def test_storage_full_returns_503(client, monkeypatch):
    def full(*_):
        raise ResponseError("OOM command not allowed when used memory > 'maxmemory'.")
    monkeypatch.setattr(redis_service, 'save_game', full)
    rv = client.post('/api/save', json={"trombones": 1}, headers={'X-User-ID': 'test_oom'})
    assert rv.status_code == 503
    assert rv.get_json() == {"error": "Storage unavailable"}


def _new_save(client, user_id, ip, body=None):
    redis_service.delete_game(user_id)
    return client.post('/api/save', json={"trombones": 1} if body is None else body,
                       headers={'X-User-ID': user_id, 'X-Forwarded-For': f'{ip}, 10.0.0.1'})


def test_new_save_global_limit(limited_client, caplog):
    limited_client.application.config['RATE_LIMITS'] = {
        **RATE_LIMITS, 'save': "1000 per minute", 'new_save': "1000 per hour", 'new_save_global': "3 per day"}
    ids = [f'test_global_{i}' for i in range(4)]
    try:
        for i, user_id in enumerate(ids[:3]):
            assert _new_save(limited_client, user_id, f'203.0.113.{i}').status_code == 200
        assert _new_save(limited_client, ids[3], '203.0.113.50').status_code == 429
        assert "Limite globale de nouvelles sauvegardes atteinte" in caplog.text

        rv = limited_client.post('/api/save', json={"trombones": 2},
                                 headers={'X-User-ID': ids[0], 'X-Forwarded-For': '203.0.113.0, 10.0.0.1'})
        assert rv.status_code == 200
    finally:
        for user_id in ids:
            redis_service.delete_game(user_id)


def test_new_save_global_counts_only_created_saves(limited_client):
    limited_client.application.config['RATE_LIMITS'] = {
        **RATE_LIMITS, 'save': "1000 per minute", 'new_save': "1 per day", 'new_save_global': "2 per day"}
    ids = [f'test_global_count_{i}' for i in range(5)]
    try:
        assert _new_save(limited_client, ids[0], '198.51.100.1').status_code == 200
        assert _new_save(limited_client, ids[1], '198.51.100.1').status_code == 429
        assert _new_save(limited_client, ids[2], '198.51.100.2', body={"trombones": -1}).status_code == 400
        assert _new_save(limited_client, ids[3], '198.51.100.3').status_code == 200
        assert _new_save(limited_client, ids[4], '198.51.100.4').status_code == 429
    finally:
        for user_id in ids:
            redis_service.delete_game(user_id)


def test_max_db_keys(limited_client, caplog):
    limited_client.application.config['RATE_LIMITS'] = {
        **RATE_LIMITS, 'save': "1000 per minute", 'new_save': "1000 per hour", 'new_save_global': "1 per day"}
    existing, new = 'test_cap_existing', 'test_cap_new'
    redis_service.save_game(existing, {"trombones": 1, "upgrades": {}, "bonuses": []})
    try:
        limited_client.application.config['MAX_DB_KEYS'] = 1
        rv = _new_save(limited_client, new, '192.0.2.1')
        assert rv.status_code == 503
        assert rv.get_json() == {"error": "Storage unavailable"}
        assert "Redis plein" in caplog.text
        assert not redis_service.exists(new)

        rv = limited_client.post('/api/save', json={"trombones": 2},
                                 headers={'X-User-ID': existing, 'X-Forwarded-For': '192.0.2.1, 10.0.0.1'})
        assert rv.status_code == 200

        limited_client.application.config['MAX_DB_KEYS'] = 10 ** 9
        assert _new_save(limited_client, new, '192.0.2.2').status_code == 200
    finally:
        redis_service.delete_game(existing)
        redis_service.delete_game(new)
