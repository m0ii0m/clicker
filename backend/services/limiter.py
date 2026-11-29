import ipaddress
from flask import request
from flask_limiter import Limiter


def client_key():
    addr = request.remote_addr or ''
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return addr
    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f'{ip}/64', strict=False))
    return str(ip)


limiter = Limiter(key_func=client_key, swallow_errors=True)
