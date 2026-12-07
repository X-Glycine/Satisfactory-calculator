# Satisfactory Production Planner
By Guoyang Zhou and Yifei Song

This is an English terminal calculator for the supplied collection of 155 items, 246 recipes and eight workstation types. It includes standard and alternate recipes. All rates use one minute as the time basis.

## Contributors
* **Guoyang Zhou**([gzhou19@jh.edu]) - Proposed this idea, came up with the concept of this project, and participated in the code writing process.
* **Yifei Song**([ysong121@jh.edu]) - Participate in code writing and testing.


## Run the calculator

Extract the ZIP, open a terminal in the folder containing `planner.py`, and run the following commands with Python 3.9 or newer.

```sh
python -m pip install numpy scipy
python planner.py
```

Type `?` at a material prompt to see the available English names. Enter multiple items separated by commas. You can also print the full catalog with `python planner.py --list-items`. On Windows, you can use `py` in place of `python` in both commands.

The terminal prints the chosen constraints, optimum, actual inputs, deliveries, surpluses and building counts for each plan. Each successful run also creates a new `production_plan_*.md` in the directory where you launched the command. The report includes a Mermaid flowchart and a plain Markdown recipe table for every route. The three JSON files are read from beside the script. Use `--data-dir PATH` to select another folder with the same schema.

## Choose an objective

| Mode | Supply entry | Target entry | Criterion |
| --- | --- | --- | --- |
| Maximize output | Every item needs a cap, e.g. `Iron Ore=60` | One item, e.g. `Screws`, or a mix, e.g. `Iron Plate=2, Iron Rod=1` | Maximize the delivery rate of one item or scale the entire mix in the given ratio. Unused supply is allowed. |
| Minimize input | List available items, e.g. `Iron Ore, Water`. Add a cap with `Water=30` if desired. | Specify each required delivery, e.g. `Screws=40` | Minimize the sum of actual external input rates multiplied by their individual weights. Each weight defaults to 1. |

One unit of a solid is one item. One unit of a liquid or gas is one cubic meter. Equal weights assign the same score to one item and one cubic meter. For example, a water weight of 0.1 makes ten cubic meters of water count the same as one equally weighted unit of ore. The score is a user-defined tradeoff, while each material's reported flow keeps its own units.

Only selected supplies can enter from outside. You may supply water, ores or an intermediate delivered from another factory. The same material cannot be both a supply and a target. All recipes in the supplied dataset are treated as unlocked.

## Command-line examples

**Maximize one product.** With an iron ore cap of 60 items/min, the single-target optimum is 240 screws/min.

```sh
python planner.py --mode max --supply "Iron Ore=60" --target "Screws"
```

**Find tied routes and a shared intermediate.** Deliver 10 iron plates and 40 screws per minute. Both screw routes require a total factory input of 25 iron ore/min. In the diagram, the Iron Ingot node feeds both the plate branch and the screw branch. The example report in this package was generated from this command.

```sh
python planner.py --mode min --supply "Iron Ore" --target "Iron Plate=10" --target "Screws=40"
```

**Maximize a delivery mix.** With 60 iron ore/min, the 2:1 mix below yields 30 iron plates/min and 15 iron rods/min.

```sh
python planner.py --mode max --supply "Iron Ore=60" --target "Iron Plate=2" --target "Iron Rod=1"
```

**Assign a different cost to water.** The following plan delivers 65 iron ingots/min using 35 iron ore/min and 20 cubic meters of water/min. Its score is 35.2.

```sh
python planner.py --mode min --supply "Iron Ore" --supply "Water=30" --weight "Water=0.01" --target "Iron Ingot=65"
```

## Read a plan

- **Material balance.** For each item, external supply plus gross recipe production equals recipe consumption plus target delivery plus any surplus. Every output of a multi-output recipe is included. A surplus outlet is available up to the amount produced by those recipes. A real factory needs a way to remove a continuing surplus.
- **Shared materials.** Each material has one node per diagram. Follow the labeled arrows out of that node to see how much each branch receives. Follow returning arrows to trace recycling. The table below the diagram gives the same flows and machine assignments in readers without Mermaid support.
- **Buildings.** A recipe running at 10 cycles/min with a 4-second cycle on a speed-1 machine uses 10 × 4 / 60 = 0.667 machines at full clock. Build one dedicated machine for that recipe and set its average utilization to about 66.7%. Counts are rounded up separately for each recipe, then summed by workstation. Power, belt capacity, extractors, startup inventories and construction costs are outside the steady-state model.
- **Ties.** The calculator lists each extreme optimal plan. For instance, if the cast-screw route and the rod-to-screw route tie, any split between them also achieves the optimum. A 25/75 split uses 25% of the first plan's recipe rates and 75% of the second's. Round machine counts after combining the rates. Building counts can differ among resource-optimal plans.
- **Circulation.** A self-sustaining flow such as packaging followed by unpackaging can be added without changing the primary objective. The report lists extreme circulation directions separately. A zero multiplier gives the basic plan. A recycling loop may require an initial stock to start.
- **Enumeration.** The solver works on recipes reachable from the chosen supplies and upstream of the targets, including all outputs of each retained recipe. It enumerates the vertices and normalized extreme rays of the optimal steady-state region using numerical linear programming. There is no preset route limit. Many tied alternatives can take time. Results are written progressively, and the completion line confirms that enumeration finished.
