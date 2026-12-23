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
