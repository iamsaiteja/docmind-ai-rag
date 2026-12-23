import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";
import { prepareFile, uploadFiles } from "./uploads";

const pdf = name => new File(["%PDF-1.7"], name, { type: "application/pdf" });
const ok = filename => ({ data: { files: [{ filename }] } });

test("Add offers a rear camera and multiple photos and PDFs", async () => {
  Element.prototype.scrollIntoView = jest.fn();
  const workspace = { profile: { role: "user", email: "a@example.com" }, files: [], chats: [], revision: 0 };
  const api = { post: jest.fn(async (url, data) => ok(data.get("files").name)) };
  const { container } = render(<App workspace={workspace} api={api} />);
  for (const [name, selector] of [
    ["Take photo", 'input[capture="environment"][accept="image/*"]'],
    ["Photos & images", 'input[accept="image/*"][multiple]'],
    ["PDF files", 'input[accept="application/pdf,.pdf"][multiple]'],
  ]) {
    const picker = container.querySelector(selector);
    const click = jest.spyOn(picker, "click");
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    fireEvent.click(screen.getByRole("button", { name }));
    expect(click).toHaveBeenCalledTimes(1);
  }
  fireEvent.change(container.querySelector('input[accept="application/pdf,.pdf"]'), {
    target: { files: [pdf("a.pdf"), pdf("b.pdf")] },
  });
  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(2));
  expect(screen.getByText("a.pdf")).toBeInTheDocument();
  expect(screen.getByText("b.pdf")).toBeInTheDocument();
  expect(screen.getByText(/Search all files/)).toBeInTheDocument();
});

test("large selections keep at most two uploads active and keep partial results", async () => {
  const active = [];
  const ready = jest.fn();
  const progress = jest.fn();
  const api = { post: jest.fn((url, data, options) => {
    expect(url).toBe("/upload-pdf");
    expect(data.getAll("files")).toHaveLength(1);
    options.onUploadProgress({ loaded: 1, total: 2 });
    options.onUploadProgress({ loaded: 2, total: 2 });
    return new Promise((resolve, reject) => active.push({ resolve, reject }));
  }) };
  const run = uploadFiles(api, ["a.pdf", "b.pdf", "c.pdf"].map(pdf), false,
    progress, ready, new AbortController().signal);
  await waitFor(() => expect(active).toHaveLength(2));
  expect(progress).toHaveBeenCalledWith(0, "sending", 50);
  expect(progress).toHaveBeenCalledWith(0, "indexing");
  active[0].resolve(ok("a.pdf"));
  await waitFor(() => expect(active).toHaveLength(3));
  active[1].reject({ response: { status: 409, data: { detail: "Duplicate" } } });
  active[2].resolve(ok("c.pdf"));
  const { errors, results } = await run;
  expect(results).toEqual(["a.pdf", "c.pdf"]);
  expect(errors).toEqual(["b.pdf — Duplicate"]);
});

test("a daily limit stops the queue without dropping a successful photo", async () => {
  const api = { post: jest.fn().mockResolvedValueOnce(ok("a.jpg"))
    .mockRejectedValueOnce({ response: { status: 429, data: { detail: "Daily limit" } } }) };
  const photos = ["a.jpg", "b.jpg", "c.jpg"].map(n => new File(["jpg"], n, { type: "image/jpeg" }));
  const { errors, results } = await uploadFiles(api, photos, false, jest.fn(), jest.fn(), new AbortController().signal);
  expect(api.post).toHaveBeenCalledTimes(2);
  expect(results).toEqual(["a.jpg"]);
  expect(errors.join(" ")).toMatch(/Daily limit.*1 file/);
});

test("camera names are normalized and empty files are rejected", async () => {
  const photo = await prepareFile(new File(["test"], "image", { type: "image/jpeg" }), true);
  expect(photo.name).toMatch(/^Photo-\d+\.jpg$/);
  await expect(prepareFile(new File([], "empty.png"))).rejects.toThrow("Empty file");
});
