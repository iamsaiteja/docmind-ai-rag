import { nextQuestions, preferences } from "./conversation";

test("derive repeated interests from this user's own questions only", () => {
  const mine = [{ messages: [
    { role: "user", content: "cement cost simple ga cheppu" },
    { role: "user", content: "slab cost simple ga cheppu" },
    { role: "assistant", content: "Python job" },
    { role: "assistant", content: "Python job" }
  ] }];
  expect(preferences(mine, "en", "auto")).toEqual({
    topics: ["construction", "costs"], language: "roman-te", style: "simple"
  });
  expect(preferences([], "en", "auto")).toEqual({topics: [], language: "auto", style: "auto"});
  expect(preferences(mine, "hi", "brief").style).toBe("brief");
});

test("filter duplicate and link questions and provide relevant local alternatives", () => {
  expect(nextQuestions({questions: ["Price?", "Price?", "https://fake.test?"]}, "", "en")).toEqual(["Price?"]);
  expect(nextQuestions({content: "The total is ₹400"}, "", "en")[0]).toMatch(/total/);
});

test("missing model questions use the subject, source and current language", () => {
  const demo = {content: "You can borrow three books.", sources: [{source: "Sample library guide", page: 1}]};
  const questions = nextQuestions(demo, "How many books can I borrow?", "en");
  expect(questions).toHaveLength(3);
  expect(questions[0]).toMatch(/keep the books/);
  expect(questions).not.toContain("How many books can I borrow?");
  expect(nextQuestions({content: "Use concrete."}, "foundation ela cheyali?", "en")[0]).toMatch(/foundation gurinchi/);
  expect(nextQuestions({content: "Photosynthesis", sources:[{page:8}]}, "Summarize this file", "en")[1]).toMatch(/page 8/);
});
