"""
tests/test_geo_weather.py — Track C (Geo, Map & Weather) unit tests.
"""

from __future__ import annotations

import html
import pathlib
import sys
from unittest.mock import MagicMock, patch

import requests

_ROOT = str(pathlib.Path(__file__).parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from ui.flood_zones import load_flood_zones
from ui.map_builder import (
    _legend_html,
    build_aid_and_risk_map,
    build_coordinator_map,
    build_map,
    build_resident_map,
    build_site_map,
)
from ui.site_manager import (
    clear_live_reports,
    load_report_clusters,
    load_sites,
    rank_sites_by_proximity,
    record_live_report,
)
from ui.weather_feed import get_weather_advisory


class TestProximityRanking:
    def test_ordering_and_annotations(self):
        sites = load_sites()
        # Near Eastbank Community Shelter (26.634, -81.858)
        ranked = rank_sites_by_proximity(26.634, -81.858, sites)

        assert len(ranked) == len(sites)
        assert ranked[0]["id"] == "shelter_a"
        assert ranked[0]["distance_mi"] == 0.0
        assert ranked[0]["distance_km"] == 0.0
        assert all("distance_mi" in s and "distance_km" in s and "freshness" in s for s in ranked)

        distances = [s["distance_mi"] for s in ranked]
        assert distances == sorted(distances)

    def test_site_type_filtering(self):
        sites = load_sites()
        shelters = rank_sites_by_proximity(26.625, -81.870, sites, site_type="shelter")
        foods = rank_sites_by_proximity(26.625, -81.870, sites, site_type="food")

        assert len(shelters) > 0
        assert all(s["type"] == "shelter" for s in shelters)
        assert len(foods) > 0
        assert all(s["type"] == "food" for s in foods)
        assert len(shelters) + len(foods) == len(sites)

    def test_fresh_only_filtering(self):
        sites = load_sites()
        fresh_sites = rank_sites_by_proximity(
            26.625, -81.870, sites, site_type="all", fresh_only=True
        )
        assert len(fresh_sites) > 0
        assert all(s["freshness"] == "fresh" for s in fresh_sites)
        assert all(s["checkin_minutes_ago"] < 120 for s in fresh_sites)
        # Stale food_e (540 min) and ageing shelter_c (250 min) must be excluded
        ids = {s["id"] for s in fresh_sites}
        assert "food_e" not in ids
        assert "shelter_c" not in ids


class TestReportClusters:
    def test_load_and_record_live_report(self):
        clear_live_reports()
        base = load_report_clusters()
        assert len(base) >= 10

        added = record_live_report(26.630, -81.865, 22, "Test Suspicious Flyer")
        assert added["live"] is True
        assert added["scam_reports"] == 1

        updated = load_report_clusters()
        assert len(updated) == len(base) + 1
        assert any(c.get("area") == "Test Suspicious Flyer" for c in updated)

        clear_live_reports()
        assert len(load_report_clusters()) == len(base)


class TestWeatherFeed:
    def test_graceful_fallback_on_network_error(self):
        with patch("ui.weather_feed.requests.get") as mock_get:
            mock_get.side_effect = requests.exceptions.ConnectionError("offline")
            result = get_weather_advisory(26.625, -81.870, "Lee County, FL")

        assert result["status"] == "fallback"
        assert result["note"]
        assert "unavailable" in result["note"].lower()
        assert result["alerts"] == []

        urls = {link["url"] for link in result["links"]}
        assert "https://forecast.weather.gov/MapClick.php?lat=26.6250&lon=-81.8700" in urls
        assert "https://water.noaa.gov/" in urls
        assert "https://www.nhc.noaa.gov/" in urls
        assert "https://www.fema.gov/disaster" in urls
        assert "https://water.noaa.gov/" in result["summary_html"]
        assert result["note"] in result["summary_html"]

    def test_live_alerts_parsing(self):
        fake_resp = MagicMock()
        fake_resp.raise_for_status.return_value = None
        fake_resp.json.return_value = {
            "features": [
                {
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[-81.9, 26.6], [-81.8, 26.6], [-81.8, 26.7], [-81.9, 26.7], [-81.9, 26.6]]],
                    },
                    "properties": {
                        "event": "Flood Watch",
                        "severity": "Moderate",
                        "urgency": "Expected",
                        "headline": "Flood Watch in effect through evening",
                        "areaDesc": "Lee County",
                        "expires": "2026-10-01T23:00:00Z",
                    },
                }
            ]
        }
        with patch("ui.weather_feed.requests.get", return_value=fake_resp):
            result = get_weather_advisory(26.625, -81.870, "Lee County, FL")

        assert result["status"] == "live"
        assert result["note"] is None
        assert len(result["alerts"]) == 1
        assert len(result["alert_geometries"]) == 1
        assert result["alerts"][0]["event"] == "Flood Watch"
        assert "Flood Watch" in result["summary_html"]
        assert len(result["links"]) == 4


class TestMapBuilder:
    def test_aid_and_risk_map_contains_layers_sites_and_heatmap(self):
        sites = load_sites()
        flood_zones = load_flood_zones("lee_fl")
        clusters = load_report_clusters(include_live=False)

        html_out = build_aid_and_risk_map(
            sites=sites,
            flood_zones=flood_zones,
            report_clusters=clusters,
            claim_pin={"lat": 26.640, "lon": -81.872, "label": "Flagged Post", "trust_score": 18},
            nearest_site=sites[0],
            claim_locations=[
                {"lat": 26.612, "lon": -81.840, "label": "Claim B", "trust_score": 45, "signals": ["unverified"]}
            ],
        )

        assert isinstance(html_out, str) and len(html_out) > 500
        # Folium _repr_html_() HTML-escapes srcdoc and JS-escapes '&' as '\u0026'
        decoded = html.unescape(html_out).replace("\\u0026", "&")
        assert "Verified Shelters & Food" in decoded
        assert "Flood Risk Zones" in decoded
        assert "Community Report Heatmap" in decoded
        assert "Scanned Claims" in decoded
        assert "Eastbank Community Shelter" in decoded
        # Rich popup fields (address & phone)
        assert "2400 Palm Beach Blvd" in decoded
        assert "(239) 555-0114" in decoded
        # Folium HeatMap JS
        assert "heatLayer" in decoded

    def test_legend_dark_carbon_and_show_claims_toggle(self):
        without_claims = _legend_html(show_claims=False)
        with_claims = _legend_html(show_claims=True)

        assert "rgba(22,22,22,0.92)" in without_claims
        assert "#F4F4F4" in without_claims
        assert "#3d3d3d" in without_claims
        assert "Claim Verdict" not in without_claims
        assert "Claim Verdict" in with_claims

    def test_existing_map_builders_preserved(self):
        sites = load_sites()
        flood_zones = load_flood_zones("lee_fl")

        site_html = build_site_map(sites, flood_zones)
        assert "Eastbank Community Shelter" in site_html
        assert "Claim Verdict" not in site_html

        res_html = build_resident_map(
            26.630, -81.860, "Test Claim", 25, flood_zones, sites=sites, nearest_site=sites[0]
        )
        assert "Test Claim" in res_html

        coord_html = build_coordinator_map(
            sites,
            [{"lat": 26.620, "lon": -81.850, "label": "Coord Claim", "trust_score": 72, "signals": []}],
            flood_zones,
        )
        assert "Coord Claim" in coord_html

        legacy_html = build_map([{"lat": 26.625, "lon": -81.870, "label": "Legacy", "trust_score": 80}])
        assert "Legacy" in legacy_html

    def test_miles_directions_and_alert_zones_on_map(self):
        sites = rank_sites_by_proximity(26.625, -81.870, load_sites())
        alert_geoms = [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[-81.9, 26.6], [-81.8, 26.6], [-81.8, 26.7], [-81.9, 26.7], [-81.9, 26.6]]],
                },
                "properties": {"event": "Flood Warning", "severity": "Severe"},
            }
        ]
        html_out = build_aid_and_risk_map(
            sites=sites,
            alert_geometries=alert_geoms,
            user_pin={"lat": 26.625, "lon": -81.870, "label": "Searched: ZIP 33901"},
        )
        decoded = html.unescape(html_out).replace("\\u0026", "&")
        assert "Active NWS Alert Zones" in decoded
        assert "Searched: ZIP 33901" in decoded
        assert " mi" in decoded
        assert "https://www.google.com/maps/dir/?api=1&destination=" in decoded


class TestZipFirstTriage:
    def test_auto_match_zone_and_out_of_area_safety_net(self):
        from ui.resident_view import _auto_match_zone, _on_zip_search

        assert _auto_match_zone("33901", "harris_tx") == "lee_fl"
        assert _auto_match_zone("77002", "lee_fl") == "harris_tx"
        assert _auto_match_zone("28801", "lee_fl") == "buncombe_nc"
        assert _auto_match_zone("73102", "lee_fl") == "oklahoma_ok"
        assert _auto_match_zone("74103", "lee_fl") == "oklahoma_ok"
        assert _auto_match_zone("10001", "lee_fl") == "none"

        ok_zones = load_flood_zones("oklahoma_ok")
        assert len(ok_zones) == 4

        with patch("ui.weather_feed.requests.get", side_effect=requests.exceptions.ConnectionError("offline")):
            zone_local, triage_local, _, nearby_local, _ = _on_zip_search("33901", "lee_fl", "All", False)
            zone_ok, triage_ok, map_ok, nearby_ok, _ = _on_zip_search("73102", "lee_fl", "All", False)
            zone_remote, triage_remote, _, _, _ = _on_zip_search("77002", "lee_fl", "All", False)

        assert zone_local == "lee_fl"
        assert "Nearest Open Shelter" in triage_local
        assert "https://www.google.com/maps/dir/?api=1&destination=" in triage_local
        assert " mi" in nearby_local

        assert zone_ok == "oklahoma_ok"
        assert "Metro Relief Shelter (OKC)" in triage_ok
        assert "Central Oklahoma Food Hub" in nearby_ok
        assert "Storm Shelter" in nearby_ok
        assert "Backup Power" in nearby_ok
        assert "Eastbank Community Shelter" not in nearby_ok
        decoded_ok = html.unescape(map_ok).replace("\\u0026", "&")
        assert "Tornado & Wind Swath Zones" in decoded_ok

        assert zone_remote == "harris_tx"
        assert "Out-of-Area Safety Net" in triage_remote
        assert "211.org" in triage_remote
        assert "fema.gov" in triage_remote

    def test_alert_event_colors_for_multi_hazard(self):
        from ui.map_builder import _alert_event_color

        assert _alert_event_color("Tornado Warning", "Extreme") == "#da1e28"
        assert _alert_event_color("Hurricane Warning", "Severe") == "#8a3ffc"
        assert _alert_event_color("Flash Flood Warning", "Severe") == "#0f62fe"

    def test_expandable_map_and_fullscreen_control(self):
        from ui.resident_view import _on_toggle_expand

        html_out = build_aid_and_risk_map(sites=load_sites(), height_px=780)
        decoded = html.unescape(html_out).replace("\\u0026", "&")
        assert "height:780px;" in html_out
        assert 'allowfullscreen="true"' in html_out
        assert "Expand map to full screen" in decoded

        with patch("ui.weather_feed.requests.get", side_effect=requests.exceptions.ConnectionError("offline")):
            sidebar_upd, _, map_expanded, _, _ = _on_toggle_expand("33901", "lee_fl", "All", False, True)
        assert sidebar_upd["visible"] is False
        assert "height:780px;" in map_expanded
