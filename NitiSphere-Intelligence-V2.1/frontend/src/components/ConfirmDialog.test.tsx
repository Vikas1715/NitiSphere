import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ConfirmDialog } from "./ConfirmDialog";

describe("ConfirmDialog", () => {
  it("requires typed confirmation for destructive actions", () => {
    const onConfirm = vi.fn();
    render(<ConfirmDialog open title="Delete?" danger requireText="My project" confirmLabel="Delete" onConfirm={onConfirm} onCancel={() => {}}>x</ConfirmDialog>);
    const btn = screen.getByRole("button", { name: /delete/i });
    expect(btn).toBeDisabled();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "My project" } });
    expect(btn).not.toBeDisabled();
    fireEvent.click(btn);
    expect(onConfirm).toHaveBeenCalled();
  });
});
