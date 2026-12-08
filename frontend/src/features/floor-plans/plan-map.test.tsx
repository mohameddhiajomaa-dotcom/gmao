import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PlanMap } from "./PlanMap";

describe("PlanMap (Leaflet réel dans jsdom)", () => {
  it("monte le plan, les zones et les machines avec leur badge d'OT", () => {
    const { container } = render(
      <div style={{ width: 800, height: 500 }}>
        <PlanMap
          imageUrl="blob:plan"
          size={{ width: 80, height: 50 }}
          machines={[
            {
              id: "m1",
              code: "PR-400",
              name: "Presse",
              status: "BROKEN_DOWN",
              x: 10,
              y: 10,
              rotation: 90,
              width: 4,
              depth: 2,
              openOrders: 3,
              overdueOrders: 1,
            },
          ]}
          zones={[
            {
              id: "z1",
              name: "Atelier",
              type: "ATEX",
              color: "",
              polygon: [
                { x: 1, y: 1 },
                { x: 20, y: 1 },
                { x: 20, y: 20 },
              ],
            },
          ]}
          points={[{ id: "p1", code: "Q1", label: "Sectionneur", type: "VALVE", x: 5, y: 5 }]}
          warehouses={[{ id: "w1", code: "MAG", name: "Magasin", x: 30, y: 30 }]}
          selectedId="m1"
        />
      </div>,
    );
    expect(container.querySelector(".leaflet-container")).not.toBeNull();
    const machine = container.querySelector(".plan-machine");
    expect(machine).toHaveClass("plan-machine--late", "plan-machine--selected");
    expect(machine?.textContent).toBe("3");
    expect(container.querySelector(".plan-point--valve")?.textContent).toBe("V");
    expect(container.querySelector(".plan-warehouse")).not.toBeNull();
  });
});
