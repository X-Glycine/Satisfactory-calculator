# Satisfactory production plan

Minimum weighted external input score: 25 per minute.

| Allowed external input | Supply cap | Unit      | Input weight |
| ---------------------- | ---------- | --------- | ------------ |
| Iron Ore               | Unlimited  | items/min | 1            |

| Target     | Requested rate | Unit      |
| ---------- | -------------- | --------- |
| Iron Plate | 10             | items/min |
| Screws     | 40             | items/min |

Buildings are dedicated to one recipe and rounded up per recipe. A fractional 100% equivalent can be supplied by underclocking. Surplus outlets require ongoing removal or other downstream use.

Example report for 10 iron plates/min and 40 screws/min.

## Optimal plan 1

| Flow            | Material   | Rate | Unit      |
| --------------- | ---------- | ---- | --------- |
| External input  | Iron Ore   | 25   | items/min |
| Target delivery | Iron Plate | 10   | items/min |
| Target delivery | Screws     | 40   | items/min |

| Workstation | 100% equivalents | Buildings |
| ----------- | ---------------- | --------- |
| Constructor | 1.3              | 2         |
| Smelter     | 0.833333333      | 1         |
| Total       | 2.13333333       | 3         |

### Production route

Rounded nodes are shared materials. Rectangles identify recipes and external connections.

```mermaid
flowchart TD
    m0(["Iron Ingot"])
    m1(["Iron Plate"])
    m2(["Screws"])
    m3(["Iron Ore"])
    r1["R1 Alternate: Cast Screws (Constructor)"]
    m0 -->|"10 items/min"| r1
    r1 -->|"40 items/min"| m2
    r2["R2 Iron Ingot (Smelter)"]
    m3 -->|"25 items/min"| r2
    r2 -->|"25 items/min"| m0
    r3["R3 Iron Plate (Constructor)"]
    m0 -->|"15 items/min"| r3
    r3 -->|"10 items/min"| m1
    s0["Supply"]
    s0 -->|"25 items/min"| m3
    t0["Target"]
    m1 -->|"10 items/min"| t0
    t1["Target"]
    m2 -->|"40 items/min"| t1
```

| Step / recipe             | Workstation | Cycles/min | Inputs                  | Outputs                 | 100% equivalents | Buildings |
| ------------------------- | ----------- | ---------- | ----------------------- | ----------------------- | ---------------- | --------- |
| R1 Alternate: Cast Screws | Constructor | 2          | Iron Ingot 10 items/min | Screws 40 items/min     | 0.8              | 1         |
| R2 Iron Ingot             | Smelter     | 25         | Iron Ore 25 items/min   | Iron Ingot 25 items/min | 0.833333333      | 1         |
| R3 Iron Plate             | Constructor | 5          | Iron Ingot 15 items/min | Iron Plate 10 items/min | 0.5              | 1         |

## Optimal plan 2

| Flow            | Material   | Rate | Unit      |
| --------------- | ---------- | ---- | --------- |
| External input  | Iron Ore   | 25   | items/min |
| Target delivery | Iron Plate | 10   | items/min |
| Target delivery | Screws     | 40   | items/min |

| Workstation | 100% equivalents | Buildings |
| ----------- | ---------------- | --------- |
| Constructor | 2.16666667       | 3         |
| Smelter     | 0.833333333      | 1         |
| Total       | 3                | 4         |

### Production route

Rounded nodes are shared materials. Rectangles identify recipes and external connections.

```mermaid
flowchart TD
    m0(["Iron Ingot"])
    m1(["Iron Plate"])
    m2(["Iron Rod"])
    m3(["Screws"])
    m4(["Iron Ore"])
    r1["R1 Iron Ingot (Smelter)"]
    m4 -->|"25 items/min"| r1
    r1 -->|"25 items/min"| m0
    r2["R2 Iron Plate (Constructor)"]
    m0 -->|"15 items/min"| r2
    r2 -->|"10 items/min"| m1
    r3["R3 Iron Rod (Constructor)"]
    m0 -->|"10 items/min"| r3
    r3 -->|"10 items/min"| m2
    r4["R4 Screws (Constructor)"]
    m2 -->|"10 items/min"| r4
    r4 -->|"40 items/min"| m3
    s0["Supply"]
    s0 -->|"25 items/min"| m4
    t0["Target"]
    m1 -->|"10 items/min"| t0
    t1["Target"]
    m3 -->|"40 items/min"| t1
```

| Step / recipe | Workstation | Cycles/min | Inputs                  | Outputs                 | 100% equivalents | Buildings |
| ------------- | ----------- | ---------- | ----------------------- | ----------------------- | ---------------- | --------- |
| R1 Iron Ingot | Smelter     | 25         | Iron Ore 25 items/min   | Iron Ingot 25 items/min | 0.833333333      | 1         |
| R2 Iron Plate | Constructor | 5          | Iron Ingot 15 items/min | Iron Plate 10 items/min | 0.5              | 1         |
| R3 Iron Rod   | Constructor | 10         | Iron Ingot 10 items/min | Iron Rod 10 items/min   | 0.666666667      | 1         |
| R4 Screws     | Constructor | 10         | Iron Rod 10 items/min   | Screws 40 items/min     | 1                | 1         |

Complete: 2 optimal extreme plan(s), 0 optional circulation(s).

All optimal steady-state flows are represented: take any weighted average of the listed plans (nonnegative shares summing to 1), then add any nonnegative multiples of the optional circulations. Combine recipe rates first, then round buildings per recipe.

