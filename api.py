"""Talk to the Mojang and Hypixel APIs."""

import httpx

from config import API_KEY
from networth import get_prices


class InvalidUsernameError(Exception):
    pass


def get_minecraft_uuid(client, username):
    #mojang api
    username = username.strip()
    if not username:
        raise InvalidUsernameError("Please enter a Minecraft username.")

    mojang_url = f"https://api.minecraftservices.com/minecraft/profile/lookup/name/{username}"
    mojang_response = client.get(mojang_url)

    if mojang_response.status_code == 200:
        mojang_data = mojang_response.json()
        return mojang_data["id"]

    elif mojang_response.status_code in (400, 404):
        raise InvalidUsernameError("Invalid username or player not found.")

    raise RuntimeError(f"Mojang API Error: {mojang_response.status_code}")


def get_hypixel_data(client, uuid):
    # hypixel API
    hypixel_url = f"https://api.hypixel.net/v2/skyblock/profiles?uuid={uuid}"
    headers = {
        "API-Key": API_KEY
    }
    hypixel_response = client.get(hypixel_url, headers=headers)

    if hypixel_response.status_code != 200:
        raise RuntimeError(f"Hypixel API Error: {hypixel_response.status_code}")

    return hypixel_response.json()


def get_skills_resource(client):
    #skills api
    skills_url = "https://api.hypixel.net/v2/resources/skyblock/skills"
    skills_response = client.get(skills_url)

    if skills_response.status_code != 200:
        raise RuntimeError(f"Skills API Error: {skills_response.status_code}")

    return skills_response.json().get("skills") or {}


def load_skyblock_data(username):
    #load profile data
    with httpx.Client(
        http2=False,
        timeout=30
    ) as client:
        uuid = get_minecraft_uuid(client, username)
        hypixel_data = get_hypixel_data(client, uuid)
        skills_data = get_skills_resource(client)

        # prices are a bonus: if GitHub is down, everything else still works
        try:
            prices = get_prices(client)
        except (RuntimeError, httpx.RequestError, ValueError):
            prices = None

    return {
        "uuid": uuid,
        "hypixel_data": hypixel_data,
        "skills_resource": skills_data,
        "prices": prices,
        "profiles": hypixel_data.get("profiles") or [],
    }
