"""SSRF 防护单元测试：协议、IP 段、DNS 场景。"""

import pytest

from app.utils.url_validator import _check_ip, validate_request_url


@pytest.mark.asyncio
async def test_rejects_unsupported_scheme():
    with pytest.raises(ValueError, match="unsupported scheme"):
        await validate_request_url("ftp://example.com/file")


@pytest.mark.asyncio
async def test_rejects_url_without_hostname():
    with pytest.raises(ValueError):
        await validate_request_url("http:///path")


@pytest.mark.asyncio
async def test_allows_loopback_in_development():
    url = "http://127.0.0.1:5000/api/health"
    assert await validate_request_url(url) == url


@pytest.mark.asyncio
async def test_allows_localhost_in_development():
    url = "http://localhost:8080/"
    assert await validate_request_url(url) == url


@pytest.mark.parametrize(
    "ip",
    [
        "10.0.0.1",
        "192.168.1.10",
        "172.16.0.5",
        "127.0.0.2",
        "169.254.169.254",
        "100.64.0.1",
        "100.127.255.254",
        "::1",
        "fd00::1",
    ],
)
def test_private_and_reserved_ranges_rejected(ip):
    with pytest.raises(ValueError):
        _check_ip(ip)


@pytest.mark.parametrize("ip", ["8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_allowed(ip):
    assert _check_ip(ip) is None


def test_ipv4_mapped_ipv6_private_rejected():
    with pytest.raises(ValueError):
        _check_ip("::ffff:10.0.0.1")


@pytest.mark.asyncio
async def test_public_ip_url_allowed_without_dns():
    url = "https://8.8.8.8/dns-query"
    assert await validate_request_url(url) == url
