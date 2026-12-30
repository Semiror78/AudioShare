"""
Network utilities for discovering local IPv4 addresses and checking port availability.
"""
import socket
from typing import Any, Dict, List

import psutil


def get_network_interfaces() -> List[Dict[str, Any]]:
    """
    Return a prioritized list of active IPv4 interfaces.
    Physical Wi-Fi and Ethernet adapters are ranked above VPN/virtual adapters.
    """
    interfaces: List[Dict[str, Any]] = []

    vpn_keywords = (
        "radmin",
        "amnezia",
        "tailscale",
        "zerotier",
        "wireguard",
        "openvpn",
        "tap",
        "tun",
        "hyper-v",
        "virtualbox",
        "vmware",
        "vbox",
        "loopback",
        "wsl",
        "vethernet",
        "hamachi",
    )

    outbound_ip = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        outbound_ip = sock.getsockname()[0]
        sock.close()
    except Exception:
        pass

    if_addrs = psutil.net_if_addrs()
    if_stats = psutil.net_if_stats()

    for iface_name, addrs in if_addrs.items():
        is_up = if_stats[iface_name].isup if iface_name in if_stats else True
        lower_name = iface_name.lower()
        is_vpn = any(k in lower_name for k in vpn_keywords)

        for addr in addrs:
            if addr.family != socket.AF_INET:
                continue
            ip = addr.address
            if ip.startswith("127.") or ip.startswith("169.254."):
                continue

            score = 0
            if is_up:
                score += 10
            if ip.startswith("192.168."):
                score += 20
            elif ip.startswith("10.") and not is_vpn:
                score += 15
            elif ip.startswith("172.") and not is_vpn:
                score += 12

            if ("wi-fi" in lower_name or "wifi" in lower_name or "wlan" in lower_name or "ethernet" in lower_name) and not is_vpn:
                score += 8
            if ip == outbound_ip and not is_vpn:
                score += 5
            if is_vpn:
                score -= 50

            interfaces.append({
                "name": iface_name,
                "ip": ip,
                "is_up": is_up,
                "is_vpn": is_vpn,
                "is_localhost": False,
                "score": score,
            })

    interfaces.sort(key=lambda x: x["score"], reverse=True)

    interfaces.append({
        "name": "Localhost",
        "ip": "127.0.0.1",
        "is_up": True,
        "is_vpn": False,
        "is_localhost": True,
        "score": -100,
    })

    return interfaces


def get_best_local_ip() -> str:
    """Return the highest-priority local IPv4 address."""
    ifaces = get_network_interfaces()
    return ifaces[0]["ip"] if ifaces else "127.0.0.1"


def is_port_available(host: str, port: int) -> bool:
    """Check whether binding TCP (host, port) succeeds right now."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


if __name__ == "__main__":
    for iface in get_network_interfaces():
        print(f"[{iface['score']}] {iface['name']} -> {iface['ip']} (Up: {iface['is_up']}, VPN: {iface['is_vpn']})")
    print("Best IP:", get_best_local_ip())
