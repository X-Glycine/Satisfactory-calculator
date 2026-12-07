"""English command-line Satisfactory production planner. See README.md."""
import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

try:
    import numpy as np
    from scipy.optimize import linprog
except ImportError:
    sys.exit("Install the dependencies with: python -m pip install numpy scipy")


HERE = Path(__file__).resolve().parent
TOL = 1e-8


def number(x):
    return format(float(x) if x else 0.0, ".9g")


def load_data(folder):
    def read(name):
        with (folder / (name + ".json")).open(encoding="utf-8-sig") as stream:
            return json.load(stream)[name]
    items, machines, recipes = (read(name) for name in ("items", "machines", "recipes"))
    if len({r["id"] for r in recipes}) != len(recipes):
        raise ValueError("Recipe IDs must be unique.")
    for r in recipes:
        speed = machines[r["machine"]]["speed"]
        values = [speed, r["time_seconds"], *r["inputs"].values(), *r["outputs"].values()]
        if not r["inputs"] or not r["outputs"] or not all(math.isfinite(x) and x > 0 for x in values):
            raise ValueError(f"Invalid duration, speed, or quantities in {r['id']}.")
        if (r["inputs"].keys() | r["outputs"].keys()) - items.keys():
            raise ValueError(f"Unknown item in {r['id']}.")
    return items, machines, recipes


def unit(item):
    return "items/min" if item["form"] == "solid" else "m^3/min"


def identify(query, items):
    query = query.strip().casefold()
    matches = [k for k, v in items.items() if query in (k.casefold(), v["name"].casefold())]
    if len(matches) == 1:
        return matches[0]
    raise ValueError(f"Unknown or ambiguous item '{query}'. Use --list-items and enter an exact name or ID.")


def parse_entries(entries, items, default=None, allow_zero=False):
    result = {}
    for entry in entries:
        name, sep, val = entry.rpartition("=")
        if not sep:
            if default is None:
                raise ValueError(f"A numeric value is required for '{entry}'.")
            name, value = entry, default
        else:
            value = float(val)
            if not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
                raise ValueError(f"Invalid value in '{entry}'.")
        key = identify(name, items)
        if key in result:
            raise ValueError(f"Duplicate item '{name}'.")
        result[key] = value
    return result


def relevant_recipes(recipes, supplies, targets, items):
    # Forward closure permits startup from the chosen boundary materials.
    reachable = {k for k, cap in supplies.items() if cap > 0}
    while True:
        usable = [r for r in recipes if r["inputs"].keys() <= reachable]
        expanded = reachable.union(*(r["outputs"] for r in usable))
        if expanded == reachable:
            break
        reachable = expanded
    missing = targets.keys() - reachable
    if missing:
        names = sorted(items[k]["name"] for k in missing)
        raise ValueError("Unreachable from the selected supplies: " + ", ".join(names))
    # Keep upstream alternatives and all of their outputs (including coproducts).
    needed = set(targets)
    while True:
        relevant = [r for r in usable if needed.intersection(r["outputs"])]
        expanded = needed.union(*(r["inputs"] for r in relevant))
        if expanded == needed:
            return relevant
        needed = expanded


class Model:
    """Standard form A x = b, x >= 0. Recipe variables are cycles/min."""

    def __init__(self, data, mode, supplies, targets, weights):
        self.items, self.machines, catalog = data
        self.mode, self.supplies, self.targets, self.weights = mode, supplies, targets, weights
        self.recipes = relevant_recipes(catalog, supplies, targets, self.items)
        material = set(supplies) | set(targets)
        coproducts = set()
        for r in self.recipes:
            material.update(r["inputs"], r["outputs"])
            if len(r["outputs"]) > 1:
                coproducts.update(r["outputs"])
        row = {k: i for i, k in enumerate(sorted(material))}
        caps = [k for k in supplies if math.isfinite(supplies[k])]
        # An outlet may remove at most the amount from active multi-output recipes.
        # This prevents surplus balances from turning unused imports into fake waste.
        outlet_row = {k: i for i, k in enumerate(sorted(coproducts), len(row) + len(caps))}
        n_rows = len(row) + len(caps) + len(outlet_row)
        columns = []

        def add():
            columns.append(np.zeros(n_rows))
            return len(columns) - 1

        for r in self.recipes:
            j = add()
            for k, v in r["inputs"].items():
                columns[j][row[k]] -= v
            for k, v in r["outputs"].items():
                columns[j][row[k]] += v
                if len(r["outputs"]) > 1:
                    columns[j][outlet_row[k]] += v
        self.imports = {k: add() for k in supplies}
        for k, j in self.imports.items():
            columns[j][row[k]] = 1
        self.excess = {k: add() for k in sorted(coproducts)}
        for k, j in self.excess.items():
            columns[j][row[k]] = -1
            columns[j][outlet_row[k]] = -1
            columns[add()][outlet_row[k]] = -1  # retained coproduct
        self.scale = add() if mode == "max" else None
        self.b = np.zeros(n_rows)
        for k, v in targets.items():
            if mode == "max":
                columns[self.scale][row[k]] = -v
            else:
                self.b[row[k]] = v
        for i, k in enumerate(caps, len(row)):
            columns[self.imports[k]][i] = 1
            columns[add()][i] = 1  # unused supply capacity
            self.b[i] = supplies[k]
        self.A = np.array(columns).T
        self.cost = np.zeros(len(columns))
        if mode == "max":
            self.cost[self.scale] = -1
        else:
            for k, j in self.imports.items():
                self.cost[j] = weights[k]

    def delivery(self, x, direction=False):
        scale = x[self.scale] if self.mode == "max" else float(not direction)
        return {k: v * scale for k, v in self.targets.items()}


def solve_lp(A, b, c, fixed=()):
    bounds = [(0, None)] * len(c)
    for j in fixed:
        bounds[j] = (0, 0)
    res = linprog(c, A_eq=A, b_eq=b, bounds=bounds, method="highs-ds",
                  options={"primal_feasibility_tolerance": 1e-9,
                           "dual_feasibility_tolerance": 1e-9})
    if res.status == 2:
        return None
    if res.status == 3:
        raise ValueError("The objective is unbounded. Check the supplies and recipe cycles.")
    if not res.success:
        raise ValueError("Optimization failed: " + res.message)
    if not np.allclose(A @ res.x, b, rtol=1e-9, atol=TOL):
        raise ValueError("The numerical solution failed its material-balance check.")
    return res


def vertices(A, b):
    """Enumerate basic points. On x>=0, distinct vertices have incomparable supports."""
    n = A.shape[1]
    # A positive cost gives a bounded auxiliary optimum even for an unbounded face.
    cost = np.ones(n)
    stack, visited, impossible, emitted = [frozenset()], set(), [], set()
    witnesses = []
    while stack:
        fixed = stack.pop()
        if fixed in visited or any(cut <= fixed for cut in impossible):
            continue
        visited.add(fixed)
        support = next((s for s in witnesses if fixed.isdisjoint(s)), None)
        if support is None:
            res = solve_lp(A, b, cost, fixed)
            if res is None:
                impossible.append(fixed)
                continue
            support = frozenset(np.flatnonzero(res.x > TOL))
            if support not in emitted:
                emitted.add(support)
                witnesses.append(support)
                yield res.x
        # Every different vertex sets at least one of these coordinates to zero.
        for j in sorted(support, reverse=True):
            child = fixed.union((j,))
            if child not in visited and not any(cut <= child for cut in impossible):
                stack.append(child)


def optimal_family(model):
    res = solve_lp(model.A, model.b, model.cost)
    if res is None or (model.mode == "max" and -res.fun <= TOL):
        raise ValueError("No positive feasible plan. Check the supplies, caps, and targets.")
    A = np.vstack([model.A, model.cost])
    b = np.append(model.b, res.fun)
    # A positive reduced cost certifies zero activity throughout the optimal face.
    keep = np.flatnonzero((res.lower.marginals <= 1e-10) | (res.x > TOL))
    reduced = A[:, keep]

    def restore(points):
        for point in points:
            x = np.zeros_like(model.cost)
            x[keep] = point
            yield x

    # Extreme rays are vertices of the normalized nonnegative homogeneous system.
    ray_A = np.vstack([reduced, np.ones(len(keep))])
    ray_b = np.append(np.zeros_like(b), 1)
    return res.fun, restore(vertices(reduced, b)), restore(vertices(ray_A, ray_b))


def table(headers, rows):
    cells = [[str(c).replace("|", "\\|") for c in row] for row in [headers, *rows]]
    widths = [max(3, *(len(v) for v in column)) for column in zip(*cells)]
    def line(row):
        return "| " + " | ".join(v.ljust(w) for v, w in zip(row, widths)) + " |"
    separator = line(["-" * w for w in widths])
    return "\n".join([line(cells[0]), separator, *(line(r) for r in cells[1:])])


def route_result(m, x, direction=False):
    steps, eq, builds = [], Counter(), Counter()
    for i, r in enumerate(m.recipes):
        if x[i] <= TOL:
            continue
        machine = m.machines[r["machine"]]
        load = x[i] * r["time_seconds"] / (60 * machine["speed"])
        count = max(1, math.ceil(load - 1e-9))
        steps.append((r, x[i], load, count))
        eq[machine["name"]] += load
        builds[machine["name"]] += count
    rates = []
    for k, j in m.imports.items():
        rates.append(("External input", m.items[k]["name"], number(x[j]), unit(m.items[k])))
    for k, v in m.delivery(x, direction).items():
        rates.append(("Target delivery", m.items[k]["name"], number(v), unit(m.items[k])))
    for k, j in m.excess.items():
        if x[j] > TOL:
            rates.append(("Surplus outlet", m.items[k]["name"], number(x[j]), unit(m.items[k])))
    summary = [table(["Flow", "Material", "Rate", "Unit"], rates), "",
               table(["Workstation", "100% equivalents", "Buildings"],
                     [(k, number(eq[k]), builds[k]) for k in sorted(eq)] +
                     [("Total", number(sum(eq.values())), sum(builds.values()))])]
    return "\n".join(summary), steps


def route_details(m, x, steps, direction=False):
    def label(s):
        return re.sub(r'[^a-zA-Z0-9 .,:()^/+-]', ' ', s)
    def description(flows, cycles):
        return ", ".join(f"{m.items[k]['name']} {number(v * cycles)} {unit(m.items[k])}"
                         for k, v in flows.items())
    keys = sorted(set().union(*(r["inputs"].keys() | r["outputs"].keys() for r, *_ in steps),
                              m.targets.keys()))
    nodes = {k: f"m{i}" for i, k in enumerate(keys)}
    graph = ["```mermaid", "flowchart TD"]
    for k in keys:
        graph.append(f'    {nodes[k]}(["{label(m.items[k]["name"])}"])')
    rows = []
    for i, (r, cycles, load, count) in enumerate(steps, 1):
        machine = m.machines[r["machine"]]["name"]
        graph.append(f'    r{i}["R{i} {label(r["name"])} ({label(machine)})"]')
        for side in ("inputs", "outputs"):
            for k, v in r[side].items():
                src, dst = (nodes[k], f"r{i}") if side == "inputs" else (f"r{i}", nodes[k])
                graph.append(f'    {src} -->|"{number(v * cycles)} {unit(m.items[k])}"| {dst}')
        rows.append((f"R{i} {r['name']}", machine, number(cycles),
                     description(r["inputs"], cycles), description(r["outputs"], cycles),
                     number(load), count))
    outlets = [("s", "Supply", {k: x[j] for k,j in m.imports.items()}),
               ("t", "Target", m.delivery(x, direction)),
               ("o", "Surplus", {k: x[j] for k,j in m.excess.items()})]
    for prefix, title, flows in outlets:
        for i, (k, v) in enumerate(flows.items()):
            if v <= TOL:
                continue
            end = f"{prefix}{i}"
            graph.append(f'    {end}["{title}"]')
            src, dst = (end, nodes[k]) if prefix == "s" else (nodes[k], end)
            graph.append(f'    {src} -->|"{number(v)} {unit(m.items[k])}"| {dst}')
    graph.append("```")
    return "\n".join(graph) + "\n\n" + table(
        ["Step / recipe", "Workstation", "Cycles/min", "Inputs", "Outputs", "100% equivalents", "Buildings"], rows)


def run(m):
    optimum, plans, rays = optimal_family(m)
    raw_rows = [(m.items[k]["name"], number(v) if math.isfinite(v) else "Unlimited",
                 unit(m.items[k]), number(m.weights[k]) if m.mode == "min" else "-")
                for k, v in m.supplies.items()]
    target_rows = [(m.items[k]["name"], number(v), unit(m.items[k])) for k,v in m.targets.items()]
    if m.mode == "max":
        objective = f"Maximum target scale: {number(-optimum)} (multiply each target rate by this value)."
    else:
        objective = f"Minimum weighted external input score: {number(optimum)} per minute."
    title = "Satisfactory production plan"
    intro = "\n\n".join(["# " + title, objective,
        table(["Allowed external input", "Supply cap", "Unit", "Input weight"], raw_rows),
        table(["Target", "Requested rate" if m.mode == "min" else "Rate at scale 1", "Unit"], target_rows),
        "Buildings are dedicated to one recipe and rounded up per recipe. "
        "A fractional 100% equivalent can be supplied by underclocking. "
        "Surplus outlets require ongoing removal or other downstream use."])
    filename = Path.cwd() / ("production_plan_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".md")
    with filename.open("x", encoding="utf-8") as out:
        def both(s):
            print(s, flush=True)
            out.write(s + "\n\n")
            out.flush()
        both(intro)
        both(f"Report: {filename.name}")
        count = ray_count = 0
        try:
            for count, x in enumerate(plans, 1):
                both(f"## Optimal plan {count}")
                summary, steps = route_result(m, x)
                both(summary)
                out.write("### Production route\n\nRounded nodes are shared materials. "
                          "Rectangles identify recipes and external connections.\n\n")
                out.write(route_details(m, x, steps) + "\n\n")
            for ray_count, x in enumerate(rays, 1):
                both(f"## Optional circulation {ray_count} (one normalized increment)")
                summary, steps = route_result(m, x, direction=True)
                both(summary)
                out.write(route_details(m, x, steps, direction=True) + "\n\n")
        except (KeyboardInterrupt, ValueError) as err:
            both("Enumeration incomplete. Only the plans above have been checked.")
            raise err
        both(f"Complete: {count} optimal extreme plan(s), {ray_count} optional circulation(s).")
        if count > 1 or ray_count:
            both("All optimal steady-state flows are represented: take any weighted average of the "
                 "listed plans (nonnegative shares summing to 1), then add any nonnegative multiples "
                 "of the optional circulations. Combine recipe rates first, then round buildings per recipe.")
    return filename


def interactive(items):
    print("Satisfactory production planner\n1. Maximize output under supply caps\n"
          "2. Minimize external input for fixed target rates")
    choice = input("Mode [1/2]: ").strip()
    if choice not in ("1", "2"):
        raise ValueError("Choose 1 or 2.")
    mode = "max" if choice == "1" else "min"
    print("Use English item names or IDs. Separate entries with commas. Type ? to list items.")

    def entries(prompt):
        while True:
            s = input(prompt).strip()
            if s != "?":
                return [v.strip() for v in s.split(",") if v.strip()]
            print(", ".join(sorted(v["name"] for v in items.values())))

    if mode == "max":
        raw = entries("Supplies with caps (e.g. Iron Ore=60, Water=30): ")
        goals = entries("Targets (e.g. Screws, or Iron Plate=2, Iron Rod=1 for a 2:1 mix): ")
        weights = []
    else:
        raw = entries("Allowed supplies, optional caps (e.g. Iron Ore, Water=30): ")
        goals = entries("Required target rates (e.g. Screws=40): ")
        weights = entries("Optional input weights, default 1 (Enter to skip): ")
    return mode, raw, goals, weights


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=HERE, help="Folder containing the three JSON files.")
    parser.add_argument("--list-items", action="store_true", help="List English item names, units and IDs.")
    parser.add_argument("--mode", choices=("min", "max"), help="Omit all optimization arguments for guided input.")
    parser.add_argument("--supply", action="append", default=[], metavar="ITEM[=CAP]", help="Repeat for each supply.")
    parser.add_argument("--target", action="append", default=[], metavar="ITEM[=RATE]", help="Rate for min, ratio for max.")
    parser.add_argument("--weight", action="append", default=[], metavar="ITEM=WEIGHT", help="Positive input cost for min.")
    args = parser.parse_args()
    data = load_data(args.data_dir)
    items = data[0]
    if args.list_items:
        for item_id, v in sorted(items.items(), key=lambda kv: kv[1]["name"]):
            print(f"{v['name']:<35} {unit(v):<10} {item_id}")
        return
    mode, raw, goals, weights = args.mode, args.supply, args.target, args.weight
    if mode is None:
        if raw or goals or weights:
            raise ValueError("Provide --mode min or --mode max with command-line inputs.")
        mode, raw, goals, weights = interactive(items)
    supplies = parse_entries(raw, items, math.inf if mode == "min" else None, allow_zero=True)
    targets = parse_entries(goals, items, 1 if mode == "max" else None)
    prices = parse_entries(weights, items)
    if not supplies or not targets or supplies.keys() & targets.keys():
        raise ValueError("Choose separate, nonempty sets of supplies and targets.")
    if prices.keys() - supplies.keys() or (mode == "max" and prices):
        raise ValueError("Weights apply only to selected supplies in min mode.")
    model = Model(data, mode, supplies, targets, {k: prices.get(k, 1) for k in supplies})
    run(model)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"Error: {error}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("Input or calculation interrupted.")
