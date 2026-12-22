import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import axios from "axios";
import App from "./App";
import { Estimates, Recovery, ShareAnswer } from "./BuilderTools";

jest.mock("axios");

beforeEach(() => {
  Element.prototype.scrollIntoView = jest.fn();
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = jest.fn();
});

afterEach(() => jest.restoreAllMocks());

test("a new chat clears focus and file deletion requires confirmation", async () => {
  const api = { delete: jest.fn().mockResolvedValue({}) };
  render(<App workspace={{ profile: { role: "user", email: "test@example.com" }, files: ["a.pdf"], chats: [], revision: 0 }} api={api} />);
  const file = screen.getByTitle("a.pdf");
  expect(file).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByText("New chat"));
  expect(file).toHaveAttribute("aria-pressed", "false");
  const confirm = jest.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
  const remove = screen.getByLabelText("Delete a.pdf");
  fireEvent.click(remove);
  expect(api.delete).not.toHaveBeenCalled();
  fireEvent.click(remove);
  expect(confirm).toHaveBeenCalledTimes(2);
  await waitFor(() => expect(file).not.toBeInTheDocument());
  expect(api.delete).toHaveBeenCalledWith("/documents", { params: { filename: "a.pdf" } });
});

test("WhatsApp needs a user decision and encodes the answer", () => {
  jest.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
  const open = jest.spyOn(window, "open").mockImplementation(() => {});
  render(<ShareAnswer text="a & b" />);
  fireEvent.click(screen.getByRole("button"));
  expect(open).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button"));
  expect(open).toHaveBeenCalledWith("https://wa.me/?text=a%20%26%20b", "_blank", "noopener,noreferrer");
});

test("shows unmatched supplier baskets without recommending a supplier", async () => {
  const api = { post: jest.fn().mockResolvedValue({ data: { totals: [["ABC", "25"]], items: [], comparable: false } }) };
  render(<Estimates api={api} close={() => {}} />);
  fireEvent.change(screen.getByLabelText("BOQ workbook"), { target: { files: [new File(["test"], "sample.xlsx")] } });
  fireEvent.click(screen.getByText("Calculate totals"));
  expect(await screen.findByRole("status")).toHaveTextContent("No winner");
});

test("reset moves from account email to code to login", async () => {
  axios.post.mockResolvedValue({ data: {ok:true} });
  render(<Recovery close={() => {}} />);
  fireEvent.change(screen.getByLabelText("Account email"), {target:{value:"test@example.com"}});
  fireEvent.click(screen.getByText("Send reset code"));
  fireEvent.change(await screen.findByLabelText("Email code"), {target:{value:"x".repeat(43)}});
  fireEvent.change(screen.getByLabelText(/New password/), {target:{value:"demo-test-password"}});
  fireEvent.click(screen.getByText("Save password"));
  expect(await screen.findByRole("status")).toHaveTextContent("Password changed");
});
