import React from "react";
import { TextDecoder, TextEncoder } from "util";
import { fireEvent, render, screen } from "@testing-library/react";
import App from "./App";

const workspace = {
  profile: { role: "user", email: "user@example.com" },
  files: ["quote.pdf"], chats: [], revision: 0,
};

beforeEach(() => {
  Element.prototype.scrollIntoView = jest.fn();
});

test("Agent mode stays hidden for guest accounts", () => {
  render(<App workspace={{ ...workspace, profile: { role: "guest" } }} />);
  expect(screen.queryByRole("button", { name: /Agent mode/ })).toBeNull();
});

test("opt in to an agent run and inspect completed tools", async () => {
  const events = [
    { type: "step", label: "Document search · 1 match" },
    { type: "step", label: "BOQ total · ₹20000.00" },
    { type: "sources", sources: [{ source: "quote.pdf", page: 3, snippet: "Cement" }] },
    { type: "delta", text: "The cost is ₹20,000." },
    { type: "done" },
  ];
  const reader = {
    read: async () => ({ done: false, value: new TextEncoder().encode(
      events.map((event) => "data: " + JSON.stringify(event) + "\n\n").join("")) }),
    cancel: async () => {},
  };
  const oldFetch = global.fetch;
  const oldDecoder = global.TextDecoder;
  global.TextDecoder = TextDecoder;
  global.fetch = jest.fn().mockResolvedValue({ ok: true, body: { getReader: () => reader } });
  try {
    const api = { post: jest.fn().mockResolvedValue({ data: { revision: 1 } }) };
    render(<App workspace={workspace} api={api} token="test" />);
    const toggle = screen.getByRole("button", { name: /Agent mode/ });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    fireEvent.change(screen.getByPlaceholderText(/Try 50 bags/), { target: { value: "Cost for 50 bags?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));
    const activity = await screen.findByText("Agent activity · 2");
    fireEvent.click(activity);
    expect(screen.getByText("BOQ total · ₹20000.00")).toBeVisible();
    expect(screen.getByText(/The cost is/)).toBeVisible();
    expect(JSON.parse(global.fetch.mock.calls[0][1].body)).toMatchObject({
      agent: true, document: "quote.pdf", question: "Cost for 50 bags?",
    });
  } finally {
    global.fetch = oldFetch;
    global.TextDecoder = oldDecoder;
  }
});

test.each([["quote.pdf", /Summarize/], ["photo.jpg", /Describe this image/]])(
  "Send without typing uses the focused file and offers editable follow-ups for %s", async (file, prompt) => {
    const oldFetch = global.fetch;
    const oldDecoder = global.TextDecoder;
    global.TextDecoder = TextDecoder;
    const events = [
      {type: "delta", text: "The price is ₹500."},
      {type: "suggestions", questions: ["Does ₹500 include tax?"]},
      {type: "done"},
    ];
    const reader = {read: async () => ({done: false, value: new TextEncoder().encode(
      events.map(e => "data: " + JSON.stringify(e) + "\n\n").join(""))}), cancel: async () => {}};
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: {getReader: () => reader} });
    try {
      const api = {post: jest.fn().mockResolvedValue({data: {revision: 1}})};
      render(<App workspace={{...workspace, files:[file]}} api={api} token="test" />);
      fireEvent.click(screen.getByRole("button", { name: "Send message" }));
      fireEvent.click(await screen.findByRole("button", {name: /Does ₹500 include tax/}));
      expect(screen.getByDisplayValue("Does ₹500 include tax?")).toBeVisible();
      expect(global.fetch).toHaveBeenCalledTimes(1);
      expect(JSON.parse(global.fetch.mock.calls[0][1].body)).toMatchObject({
        document: file, question: expect.stringMatching(prompt), follow_ups: true, overview: true,
      });
    } finally {
      global.fetch = oldFetch;
      global.TextDecoder = oldDecoder;
    }
  }
);
