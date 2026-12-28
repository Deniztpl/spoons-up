import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { TimeRangeFields } from "./TimeRangeFields";

function Fields({ start, minutes }: { start: string; minutes: number }) {
  const [startTime, setStartTime] = useState(start);
  const [durationMinutes, setDurationMinutes] = useState(minutes);
  return (
    <TimeRangeFields
      startTime={startTime}
      durationMinutes={durationMinutes}
      onStartTimeChange={setStartTime}
      onDurationChange={setDurationMinutes}
    />
  );
}

const start = () => screen.getByLabelText("Start time");
const end = () => screen.getByLabelText("End time");

describe("TimeRangeFields", () => {
  it("moves the end with the start and sets the length from the end", () => {
    render(<Fields start="09:00" minutes={540} />);
    expect(end()).toHaveValue("18:00");
    expect(screen.getByText("9h")).toBeInTheDocument();

    fireEvent.change(start(), { target: { value: "10:15" } });
    expect(end()).toHaveValue("19:15");

    fireEvent.change(end(), { target: { value: "18:00" } });
    expect(start()).toHaveValue("10:15");
    expect(screen.getByText("7h 45m")).toBeInTheDocument();
  });

  it("puts an end at or before the start on the next day", () => {
    render(<Fields start="23:30" minutes={30} />);
    expect(end()).toHaveValue("00:00");
    expect(screen.getByText("30m")).toBeInTheDocument();

    fireEvent.change(end(), { target: { value: "07:30" } });
    expect(screen.getByText("8h, ends the next day")).toBeInTheDocument();

    fireEvent.change(end(), { target: { value: "23:30" } });
    expect(screen.getByText("24h, ends the next day")).toBeInTheDocument();
  });

  it("asks for the start before the end", () => {
    render(<Fields start="" minutes={60} />);
    expect(end()).toBeDisabled();
    expect(end()).toHaveValue("");

    fireEvent.change(start(), { target: { value: "12:00" } });
    expect(end()).toBeEnabled();
    expect(end()).toHaveValue("13:00");
  });
});
