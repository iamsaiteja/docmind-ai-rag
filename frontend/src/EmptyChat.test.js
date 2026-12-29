import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import App from "./App";
jest.mock("axios");

test("empty chat offers usable questions and indexed files keep summary actions", () => {
  const original = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = jest.fn();
  try {
    const workspace = { profile: { role: "user", email: "qa@example.invalid" }, chats: [], files: [], revision: 0 };
    const chat = render(<App workspace={workspace} />);
    expect(screen.queryByText("Summarize this document")).toBeNull();
    const prompt = "Which files can I attach?";
    fireEvent.click(screen.getByText(prompt));
    expect(screen.getByDisplayValue(prompt)).toBeTruthy();
    chat.unmount();
    render(<App workspace={{ ...workspace, files: ["example.pdf"] }} />);
    expect(screen.getByText("Summarize this document")).toBeTruthy();
  } finally {
    Element.prototype.scrollIntoView = original;
  }
});
