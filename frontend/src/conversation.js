// Derive coarse hints from this workspace only. No raw older messages or filenames
// are copied to another chat. Deleting chats removes their influence.
const topics = {
  construction: /\b(cement|concrete|foundation|steel|civil|building|boq|construction|slab)\b/i,
  programming: /\b(python|fastapi|developer|coding|api|code|rag|langgraph|javascript)\b/i,
  costs: /\b(rate|quotation|cost|price|total|estimate|budget|invoice|gst)\b|₹/i,
  study: /\b(syllabus|revision|exam|marks|jntuh|semester|study)\b/i,
  careers: /\b(job|interview|resume|hiring|skills|salary)\b/i,
  design: /\b(interior|design|layout|drawing|floor plan)\b/i,
};
const styles = {
  steps: /step.by.step|dry run|okka step|steps|line by line/i,
  brief: /brief|short|concise|only \d+ lines|suthi vaddu/i,
  simple: /simple|beginner|basic|like i'm 5|easy words/i,
  detailed: /detail|in.depth|deep ga/i,
  table: /\btable\b|tabular/i,
};
function ranked(patterns, questions) {
  return Object.entries(patterns).map(([key, pattern]) =>
    [key, questions.filter(q => pattern.test(q)).length])
    .filter(([, count]) => count >= 2).sort((a, b) => b[1] - a[1]).map(([key]) => key);
}

export function preferences(chats, language, style) {
  const questions = chats.slice(0, 20).flatMap(c => (c.messages || [])
    .filter(m => m.role === "user" && typeof m.content === "string")
    .slice(-8).reverse().map(m => m.content.slice(0, 400))).slice(0, 60);
  const roman = questions.filter(q => /\b(cheppu|chey|cheyyi|enti|telugu|kavali|ela|entha|ivvu|avuthundi)\b/i.test(q)).length >= 2;
  return {
    topics: ranked(topics, questions).slice(0, 2),
    language: language === "te" ? "roman-te" : language === "hi" ? "roman-hi" : roman ? "roman-te" : "auto",
    style: style === "auto" ? ranked(styles, questions)[0] || "auto" : style,
  };
}

export function nextQuestions(message, question, lang) {
  const supplied = Array.isArray(message.questions) ? message.questions.filter(q =>
    typeof q === "string" && q.length <= 150 && q.endsWith("?") && !/https?:|@|www\./i.test(q)) : [];
  if (supplied.length) return [...new Set(supplied)].slice(0, 3);
  const text = question + " " + message.content;
  if (lang === "te") return topics.costs.test(text)
    ? ["Ee total ela vachindi?", "Ye charges extra unnayi?", "Rates page number tho chupisthava?"]
    : ["Dheenni simple ga chepthava?", "Oka example isthava?", "Ee details ye page lo unnayi?"];
  if (lang === "hi") return ["Isko aasaan shabdon mein samjhaoge?", "Ek misaal de sakte ho?", "Ye kis page par hai?"];
  if (/upload a pdf|not found in the uploaded/i.test(message.content))
    return ["Which files can I attach?", "How do I select a specific file?"];
  if (topics.costs.test(text)) return ["How was the total calculated?", "Which charges are excluded?", "Which rates should I verify?"];
  if (topics.programming.test(text)) return ["Can you walk through one example?", "Which inputs are required?", "What could fail here?"];
  if (topics.study.test(text)) return ["Which definitions should I revise?", "Can you quiz me on this topic?", "Can you give a worked example?"];
  if (topics.careers.test(text)) return ["Which skills are essential?", "What should I prepare for an interview?", "What are the eligibility criteria?"];
  return ["Can you explain this with an example?", "Which details support this answer?", "What should I check next?"];
}
