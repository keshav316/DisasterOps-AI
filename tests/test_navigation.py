import pytest
from pydantic import ValidationError

from disasterops.config import Settings

API = "/api/v1"


def test_navigation_page_allows_only_the_needed_sources(client):
    page = client.get("/navigate")
    assert page.status_code == 200 and "Rescue navigation" in page.text
    csp = page.headers["content-security-policy"]
    assert "connect-src 'self' https://router.project-osrm.org;" in csp
    assert "https://unpkg.com/leaflet-routing-machine@3.2.12/dist/leaflet-routing-machine.js" in csp
    assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert "frame-ancestors 'none'" in csp
    script = client.get("/navigate.js")
    assert script.status_code == 200
    assert script.headers["content-type"].startswith("application/javascript")


def test_routing_url_is_public_config(client, settings):
    assert client.get(API + "/config").json()["routing_url"] == "https://router.project-osrm.org"
    settings.routing_url = "https://osrm.example.org/osrm"
    assert client.get(API + "/config").json()["routing_url"] == "https://osrm.example.org/osrm"
    assert "connect-src 'self' https://osrm.example.org;" in client.get(
        "/navigate"
    ).headers["content-security-policy"]


@pytest.mark.parametrize(
    "value, expected",
    [
        ("https://osrm.example.org/", "https://osrm.example.org"),
        ("http://127.0.0.1:5000", "http://127.0.0.1:5000"),
        ("https://example.org/osrm/", "https://example.org/osrm"),
    ],
)
def test_routing_url_normalised(value, expected):
    assert Settings(_env_file=None, routing_url=value).routing_url == expected


@pytest.mark.parametrize(
    "value",
    ["ftp://osrm.example.org", "osrm.example.org", "https://user:pw@osrm.example.org",
     "https://osrm.example.org/?key=secret", "javascript:alert(1)"],
)
def test_routing_url_rejects_unsafe_values(value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, routing_url=value)
