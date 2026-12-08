import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import "@/lib/i18n";
import { assignmentLook, initials, teamLoad } from "./gantt";
import { AssignmentCard, GanttLegend, PersonLabel, TeamLoadGauge } from "./GanttContent";

describe("contenu du Gantt (refonte 2)", () => {
  it("assignment card shows code, title and machine with its priority stripe", () => {
    const { container } = render(
      <AssignmentCard
        code="OT-2026-00333"
        title="Fuite d'huile"
        machineCode="PR-250"
        outOfWeek={false}
        look={assignmentLook({ priority: 2, to_reassign: false, check_result: "OK" })}
      />,
    );
    const card = container.firstElementChild as HTMLElement;
    expect(card).toHaveAttribute("data-stripe", "#ea580c");
    expect(card).toHaveTextContent("OT-2026-00333");
    expect(card).toHaveTextContent("Fuite d'huile");
    expect(card).toHaveTextContent("PR-250");
    expect(card).not.toHaveClass("border-dashed");
  });

  it("marks a card to reassign and a forced assignment", () => {
    const { container } = render(
      <AssignmentCard
        code="OT-1"
        title="Graissage"
        machineCode={null}
        outOfWeek
        look={assignmentLook({ priority: 1, to_reassign: true, check_result: "OVERRIDDEN" })}
      />,
    );
    expect(container.firstElementChild).toHaveClass("border-dashed");
    expect(screen.getByRole("img", { name: "Affectation forcée" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Hors semaine d'échéance" })).toBeInTheDocument();
  });

  it("draws the team load gauge", () => {
    render(<TeamLoadGauge load={teamLoad(12, 48)} label="12 h / 48 h" />);
    const gauge = screen.getByRole("meter", { name: "12 h / 48 h" });
    expect(gauge).toHaveAttribute("aria-valuenow", "25");
    expect(gauge).toHaveAttribute("data-level", "low");
    const fill = gauge.querySelector("[data-fill]") as HTMLElement;
    expect(fill.style.width).toBe("25%");
  });

  it("caps an overloaded gauge at full width and keeps the real figure", () => {
    render(<TeamLoadGauge load={teamLoad(60, 48)} label="60 h / 48 h" />);
    const gauge = screen.getByRole("meter", { name: "60 h / 48 h" });
    expect(gauge).toHaveAttribute("aria-valuenow", "100");
    expect(gauge).toHaveAttribute("aria-valuetext", "125 %");
    expect((gauge.querySelector("[data-fill]") as HTMLElement).style.width).toBe("100%");
  });

  it("shows the initials of a person", () => {
    expect(initials("Karim Trabelsi")).toBe("KT");
    expect(initials("Amine")).toBe("A");
    expect(initials("  rania  ben  ali ")).toBe("RB");
    render(<PersonLabel name="Karim Trabelsi" />);
    expect(screen.getByText("KT")).toBeInTheDocument();
    expect(screen.getByText("Karim Trabelsi")).toBeInTheDocument();
  });

  it("lists the legend", () => {
    render(<GanttLegend />);
    const legend = screen.getByRole("list", { name: "Légende du planning" });
    expect(
      within(legend)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual([
      "P1",
      "P2",
      "P3",
      "P4-P5",
      "Poste",
      "Absence",
      "Astreinte",
      "Fermeture",
      "Surcharge",
      "Hors semaine d'échéance",
    ]);
  });
});
