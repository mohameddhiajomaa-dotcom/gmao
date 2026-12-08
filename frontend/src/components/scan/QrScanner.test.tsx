import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import "@/lib/i18n";
import { QrScanner } from "./QrScanner";

const original = navigator.mediaDevices;

function setMediaDevices(value: unknown) {
  Object.defineProperty(navigator, "mediaDevices", { value, configurable: true });
}

describe("lecteur de QR code (bloc 7.1)", () => {
  afterEach(() => setMediaDevices(original));

  it("sans caméra : message et saisie manuelle validée par Entrée", async () => {
    setMediaDevices(undefined);
    const onResult = vi.fn();
    render(<QrScanner open title="Scanner" onResult={onResult} onClose={() => {}} />);
    expect(await screen.findByText(/Caméra indisponible/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Code de la machine"), "PR-400{Enter}");
    expect(onResult).toHaveBeenCalledWith("PR-400");
  });

  it("caméra refusée : message dédié", async () => {
    const denied = Object.assign(new Error("denied"), { name: "NotAllowedError" });
    setMediaDevices({ getUserMedia: vi.fn().mockRejectedValue(denied) });
    render(<QrScanner open title="Scanner" onResult={() => {}} onClose={() => {}} />);
    expect(await screen.findByText(/Accès à la caméra refusé/)).toBeInTheDocument();
  });

  it("la fermeture arrête la caméra", async () => {
    const stop = vi.fn();
    const stream = { getTracks: () => [{ stop }] };
    setMediaDevices({ getUserMedia: vi.fn().mockResolvedValue(stream) });
    const { rerender } = render(
      <QrScanner open title="Scanner" onResult={() => {}} onClose={() => {}} />,
    );
    await waitFor(() => expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalled());
    rerender(<QrScanner open={false} title="Scanner" onResult={() => {}} onClose={() => {}} />);
    await waitFor(() => expect(stop).toHaveBeenCalled());
  });
});
