#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path

ALLOWED_MACHINE_IDS = {
    "Build_SmelterMk1_C",
    "Build_ConstructorMk1_C",
    "Build_AssemblerMk1_C",
    "Build_FoundryMk1_C",
    "Build_OilRefinery_C",
    "Build_Packager_C",
    "Build_ManufacturerMk1_C",
    "Build_Blender_C",
}

# Starting with the original SAM material, recursively exclude all recipes that take SAM derivatives as input.
SAM_ROOT_ITEM_IDS = {"Desc_SAM_C"}

# Extract item ClassName and Amount from UE export string
ITEM_AMOUNT_RE = re.compile(r'ItemClass="([^"]+)",Amount=([0-9]+(?:\.[0-9]+)?)')
FORM_NAMES = {"RF_SOLID": "solid", "RF_LIQUID": "liquid", "RF_GAS": "gas",}


def load_source(path):
    return json.loads(path.read_text(encoding="utf-16"))


def find_recipe_classes(data):
    for group in data:
        native_class = group.get("NativeClass", "")
        if native_class.endswith("FactoryGame.FGRecipe'"):
            return group["Classes"]
    raise ValueError("cannot find FGRecipe")


def build_descriptor_index(data):
    descriptors = {}
    for group in data:
        for item in group.get("Classes", []):
            class_name = item.get("ClassName", "")

            if not class_name or "mForm" not in item:
                continue

            if class_name in descriptors:
                raise ValueError(f"Duplicate Item Descriptor ID:{class_name}")

            descriptors[class_name] = item
    return descriptors


def build_machine_index(data):
    machines = {}
    for group in data:
        for machine in group.get("Classes", []):
            class_name = machine.get("ClassName")

            if class_name in ALLOWED_MACHINE_IDS:
                machines[class_name] = machine

    missing = ALLOWED_MACHINE_IDS - machines.keys()
    if missing:
        raise ValueError(f"cannot find mechine：{sorted(missing)}")
    return machines


def parse_item_amounts(text, recipe_id, field_name):
    if not text:
        return {}
    matches = ITEM_AMOUNT_RE.findall(text)
    result = {}
    for item_path, amount_text in matches:
        item_id = item_path.rsplit(".", 1)[-1].strip("'")
        if not re.fullmatch(r"[A-Za-z0-9_]+", item_id):
            raise ValueError(f"cannot extract item ID: {item_path}")
        amount = float(amount_text)
        if item_id in result:
            raise ValueError(f"{recipe_id} in {field_name} item ID duplicate: {item_id}")
        result[item_id] = amount
    return result


def recipe_machine_ids(recipe):
    produced_in = recipe.get("mProducedIn", "")

    return {
        machine_id
        for machine_id in ALLOWED_MACHINE_IDS
        if re.search(rf"\b{re.escape(machine_id)}\b",produced_in,)
    }


def prepare_selected_recipes(recipe_classes):
    selected = []
    for recipe in recipe_classes:
        machine_ids = recipe_machine_ids(recipe)

        if not machine_ids:
            continue

        if len(machine_ids) != 1:
            raise ValueError(f"recipe {recipe.get('ClassName')} "f"Corresponds to multiple target：{sorted(machine_ids)}")

        recipe_id = recipe["ClassName"]
        duration = float(recipe["mManufactoringDuration"])

        if duration <= 0:
            raise ValueError(
                f"{recipe_id} must>=0")
        selected.append({
            "id": recipe_id,
            "name": recipe.get("mDisplayName", recipe_id),
            "machine": next(iter(machine_ids)),
            "time_seconds": duration,
            "raw_inputs": parse_item_amounts(recipe.get("mIngredients", ""), recipe_id, "mIngredients",),
            "raw_outputs": parse_item_amounts(recipe.get("mProduct", ""),recipe_id,"mProduct",),
        })
    return selected


def remove_sam_recipes(selected):
    sam_items = set(SAM_ROOT_ITEM_IDS)

    while True:
        expanded = set(sam_items)

        for recipe in selected:
            if sam_items.intersection(recipe["raw_inputs"]):
                expanded.update(recipe["raw_outputs"])
        if expanded == sam_items:
            break

        sam_items = expanded

    kept = []
    excluded = []
    for recipe in selected:
        if sam_items.intersection(recipe["raw_inputs"]):
            excluded.append(recipe)
        else:
            kept.append(recipe)
    return kept, excluded, sam_items


def normalize_number(value):
    return int(value) if value.is_integer() else value


def get_item_form(item_id, descriptors):
    """Retrieve the item form and verify that the descriptor is complete."""
    if item_id not in descriptors:
        raise ValueError(f"cannot found：{item_id}")

    form = descriptors[item_id].get("mForm")

    if form not in FORM_NAMES:
        raise ValueError(
            f" {item_id} unknown：{form!r}")
    return FORM_NAMES[form]


def convert_amounts(raw_amounts, descriptors):
    """Convert input and output amounts:
    - Solid: retain original count;
    - Liquid, gas: original Amount divided by 1000, converted to m³.
    """
    converted = {}
    for item_id, raw_amount in raw_amounts.items():
        form = get_item_form(item_id, descriptors)

        if form in {"liquid", "gas"}:
            amount = raw_amount / 1000
        else:
            amount = raw_amount

        converted[item_id] = normalize_number(amount)
    return dict(sorted(converted.items()))


def write_json(path, value):
    """Write formatted JSON using UTF-8 encoding"""
    path.write_text(
        json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path, help="Original en-US.json path",)
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("data"), help="Output directory",)
    args = parser.parse_args()
    data = load_source(args.source)
    recipe_classes = find_recipe_classes(data)
    descriptors = build_descriptor_index(data)
    machine_classes = build_machine_index(data)

    selected = prepare_selected_recipes(recipe_classes)
    selected, sam_excluded, sam_items = remove_sam_recipes(selected)
    selected.sort(key=lambda recipe: recipe["id"])

    recipes = []
    used_item_ids = set()
    produced_item_ids = set()

    for recipe in selected:
        inputs = convert_amounts(recipe["raw_inputs"], descriptors,)
        outputs = convert_amounts(recipe["raw_outputs"], descriptors,)
        used_item_ids.update(inputs)
        used_item_ids.update(outputs)
        produced_item_ids.update(outputs)

        recipes.append({"id": recipe["id"],"name": recipe["name"],"machine": recipe["machine"],"time_seconds": normalize_number(recipe["time_seconds"]), "inputs": inputs,"outputs": outputs,})
    items = {}

    for item_id in sorted(used_item_ids):
        descriptor = descriptors[item_id]

        items[item_id] = {"name": descriptor.get("mDisplayName", item_id), "form": get_item_form(item_id, descriptors), "is_raw": item_id not in produced_item_ids,}

    machines = {}
    for machine_id in sorted(ALLOWED_MACHINE_IDS):
        machine = machine_classes[machine_id]

        machines[machine_id] = {"name": machine.get("mDisplayName", machine_id,), "speed": float(machine.get("mManufacturingSpeed", "1")), "power_consumption_mw": float( machine.get("mPowerConsumption", "0")),}
    args.output_dir.mkdir(parents=True, exist_ok=True,)

    write_json(
        args.output_dir / "items.json",
        {"items": items},
    )
    write_json(
        args.output_dir / "machines.json",
        {"machines": machines},
    )
    write_json(
        args.output_dir / "recipes.json",
        {
            "units": {
                "time": "seconds_per_cycle",
                "solid": "items_per_cycle",
                "liquid_and_gas": (
                    "cubic_meters_per_cycle"
                ),
            },
            "recipes": recipes,
        },
    )

    print(f"Original records: {len(recipe_classes)}")
    print("Target Workstation Recipe: "f"{len(selected) + len(sam_excluded)}")
    print(f"Excluded formulas: {len(sam_excluded)}")

    for recipe in sorted(sam_excluded,key=lambda item: item["id"],):
        print(f"  - {recipe['id']}({recipe['name']})")

    print(f"final recipes: {len(recipes)}")
    print(f"items: {len(items)}; "f"machines:{len(machines)}")
    print(f"SAM: {sorted(sam_items)}")
    print(f"dir: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()