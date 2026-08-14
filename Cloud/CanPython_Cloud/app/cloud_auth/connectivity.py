"""区分用户电脑断网和 CAN Cloud 服务端下线。

这里只探测公网 IP 的 TCP 连通性，不上传任何用户数据。使用两个不同网络的
探测点，避免单个公共服务临时不可用造成误判。
"""

from __future__ import annotations

import socket


_CONNECTIVITY_PROBES = (
    ("223.5.5.5", 53),  # 阿里公共 DNS
    ("1.1.1.1", 443),  # Cloudflare HTTPS
)


def internet_is_available(timeout_seconds: float = 1.2) -> bool:
    """只要任一公网探测点可连接，就认为用户电脑当前能够访问互联网。"""
    for host, port in _CONNECTIVITY_PROBES:
        try:
            with socket.create_connection((host, port), timeout=timeout_seconds):
                return True
        except OSError:
            continue
    return False
