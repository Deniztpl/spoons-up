import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { describe, expect, it, vi } from "vitest";

import { ModalDialog } from "./ModalDialog";

function Dialog({ onClose }: { onClose: () => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <ModalDialog labelledBy="heading" initialFocusRef={inputRef} onClose={onClose}>
      <h2 id="heading">Rename</h2>
      <input ref={inputRef} aria-label="Name" />
    </ModalDialog>
  );
}

describe("ModalDialog", () => {
  it("closes from its backdrop, but not with the double-click that opened it", () => {
    const onClose = vi.fn();
    render(<Dialog onClose={onClose} />);
    const backdrop = screen.getByRole("dialog").parentElement!;

    // The first click opened the dialog, so its backdrop only gets the second.
    expect(fireEvent.mouseDown(backdrop, { detail: 2 })).toBe(false);
    fireEvent.click(backdrop, { detail: 2 });
    fireEvent.click(screen.getByLabelText("Name"), { detail: 1 });
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.click(backdrop, { detail: 1 });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("keeps a press inside the dialog working, such as placing the cursor in a field", () => {
    render(<Dialog onClose={vi.fn()} />);

    expect(fireEvent.mouseDown(screen.getByLabelText("Name"))).toBe(true);
  });
});
