from __future__ import annotations
import itertools
from typing import Optional
from ui.site_manager import get_live_sites
from ui.geocoder import geocode


# Module docstring explaining the anti-hijack rule
"""
The module provides functions to manage community site suggestions, ensuring that verified listings are not hijacked.
Suggestions are stored in a separate list and can be approved or blocked based on various criteria.
"""

_suggestions: list[dict] = []
_ids = itertools.count(1)


def _norm(text: str) -> str:
    """Normalize text to lowercase and keep only letters and digits."""
    return ''.join(c for c in text.lower() if c.isalnum())


def find_matching_site(name: str, address: str) -> Optional[dict]:
    """
    Find a matching live site by name or address.
    Returns the first site whose normalized name matches the given name or whose normalized address matches the given address.
    """
    for site in get_live_sites():
        if _norm(name) == _norm(site['name']) or (_norm(address) == _norm(site['address']) and _norm(address)):
            return site
    return None


def submit_suggestion(name: str, site_type: str, location: str, offer: str, capacity: int, contact: str, checkin_minutes_ago: int = 0) -> dict:
    """
    Submit a new site suggestion.
    Builds a suggestion dictionary with a unique ID, normalized name, type, location, offer, capacity, contact, check-in time, status, and hijack flags.
    If the suggestion matches a verified site, it sets the hijack flags accordingly.
    Appends the suggestion to the _suggestions list and returns it.
    """
    suggestion = {
        "id": f"sug_{next(_ids)}",
        "name": name,
        "type": site_type.lower(),
        "location": location,
        "offer": offer,
        "capacity": capacity,
        "contact": contact,
        "checkin_minutes_ago": checkin_minutes_ago,
        "status": "pending",
        "hijack_flag": False,
        "hijack_reason": "",
        "matched_site_id": None
    }

    matching_site = find_matching_site(name, location)
    if matching_site:
        suggestion["matched_site_id"] = matching_site["id"]
        if (contact and _norm(contact) != _norm(matching_site["phone"])) or (_norm(location) != _norm(matching_site["address"])):
            suggestion["hijack_flag"] = True
            suggestion["hijack_reason"] = f"Possible hijack: changes contact or location of verified site {matching_site['name']}"
        else:
            suggestion["hijack_reason"] = f"Duplicate of verified site {matching_site['name']}"

    _suggestions.append(suggestion)
    return suggestion


def list_suggestions(status: Optional[str] = None) -> list[dict]:
    """
    List all suggestions or those with a specific status.
    """
    if status:
        return [s for s in _suggestions if s['status'] == status]
    return _suggestions


def approve_suggestion(sug_id: str) -> dict:
    """
    Approve a suggestion, blocking if it matches a verified site or if it's not pending.
    Returns a dictionary with allowed status, message, and the approved site if applicable.
    """
    sug = next((s for s in _suggestions if s['id'] == sug_id), None)
    if not sug:
        return {"allowed": False, "message": "Suggestion not found", "site": None}
    if sug['status'] != "pending":
        return {"allowed": False, "message": "Suggestion is not pending", "site": None}
    if sug["matched_site_id"]:
        return {"allowed": False, "message": f"Blocked: suggestion matches verified site {sug['matched_site_id']}; changes to verified sites go through the site manager permission gate.", "site": None}
    point = geocode(sug["location"])
    if not point or point.get("lat") is None or point.get("lon") is None:
        return {"allowed": False, "message": "Cannot place on map: location not found", "site": None}
    new_site = {
        "id": f"community_{next(_ids)}",
        "name": sug["name"],
        "type": sug["type"],
        "address": sug["location"],
        "phone": "",
        "manager_id": "community",
        "checkin_minutes_ago": sug["checkin_minutes_ago"],
        "confirmations": 1,
        "capacity": sug["capacity"],
        "status": "open",
        "capabilities": [],
        "source": "community_suggestion",
        "lat": float(point["lat"]),
        "lon": float(point["lon"])
    }
    get_live_sites().append(new_site)
    sug["status"] = "approved"
    return {"allowed": True, "message": f"Approved: {sug['name']} published with fresh check-in.", "site": new_site}


def block_suggestion(sug_id: str) -> dict:
    """
    Block a suggestion, setting its status to blocked.
    Returns a dictionary with allowed status and a message.
    """
    sug = next((s for s in _suggestions if s['id'] == sug_id), None)
    if not sug:
        return {"allowed": False, "message": "Suggestion not found", "site": None}
    sug["status"] = "blocked"
    return {"allowed": True, "message": f"Blocked: {sug['name']} discarded.", "site": None}


def reset_suggestions() -> None:
    """
    Reset the suggestions list and restart the ID counter.
    """
    global _suggestions, _ids
    _suggestions = []
    _ids = itertools.count(1)
