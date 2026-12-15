"""Make forge_recipes.json: every forge recipe in the NEU repo (MIT licence).

Run it when Hypixel adds forge items: python build_forge.py
Downloads the repo once as a zip (~25 MB), keeps only the forge recipes (~30 KB).
"""

import io
import json
import os
import re
import zipfile

import httpx

REPO_ZIP = "https://codeload.github.com/NotEnoughUpdates/NotEnoughUpdates-REPO/zip/refs/heads/master"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_FILE = os.path.join(HERE, "forge_recipes.json")


def clean_name(name):
    # "§5Refined Mithril" -> "Refined Mithril"
    return re.sub("§.", "", name).strip()


def parse_requirements(craft_text):
    # "Requires: Mithril X & HotM 5" -> hotm 5, [("Mithril", 10)]
    hotm, collections = 0, []
    text = craft_text.replace("Requires:", "").strip()
    for part in text.split("&"):
        part = part.strip()
        match = re.fullmatch(r"HotM (\d+)", part)
        if match:
            hotm = int(match.group(1))
            continue
        match = re.fullmatch(r"(.+) ([IVXL]+)", part)
        if match:
            collections.append([match.group(1), roman_to_int(match.group(2))])
    return hotm, collections


def roman_to_int(text):
    values = {"I": 1, "V": 5, "X": 10, "L": 50}
    total = 0
    for index, letter in enumerate(text):
        value = values[letter]
        if index + 1 < len(text) and values[text[index + 1]] > value:
            total -= value
        else:
            total += value
    return total


def main():
    print("downloading NEU repo...")
    data = httpx.get(REPO_ZIP, timeout=120, follow_redirects=True).content
    recipes = []
    with zipfile.ZipFile(io.BytesIO(data)) as repo:
        for path in repo.namelist():
            if "/items/" not in path or not path.endswith(".json"):
                continue
            item = json.loads(repo.read(path))
            for recipe in item.get("recipes", []):
                if recipe.get("type") != "forge":
                    continue
                inputs = {}
                for entry in recipe.get("inputs", []):
                    item_id, _, count = entry.rpartition(":")
                    inputs[item_id] = inputs.get(item_id, 0) + float(count)
                hotm, collections = parse_requirements(item.get("crafttext", ""))
                recipes.append({
                    "id": recipe.get("overrideOutputId") or item["internalname"],
                    "name": clean_name(item.get("displayname", item["internalname"])),
                    "count": recipe.get("count", 1),
                    "inputs": inputs,
                    "duration": recipe.get("duration", 0),     # seconds, before Quick Forge
                    "hotm": hotm,
                    "collections": collections,
                    "requires": item.get("crafttext", ""),
                })
    recipes.sort(key=lambda recipe: recipe["id"])
    with open(OUT_FILE, "w", encoding="utf-8") as file:
        json.dump(recipes, file, indent=1)
    print(f"{len(recipes)} forge recipes -> forge_recipes.json")


if __name__ == "__main__":
    main()
