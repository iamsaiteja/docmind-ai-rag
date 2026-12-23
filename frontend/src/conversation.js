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
  const telugu = lang === "te" || /\b(cheppu|chey|ela|ivvu|entha|enti|kavali|vachindi|unnayi)\b/i.test(question);
  const sample = message.sources?.some(s => s.source === "Sample library guide");
  if (sample) {
    const options = telugu
      ? ["Books enni rojulu unchukovachu?", "Library card ela teesukovali?", "Library eppudu terustharu?", "Enni books teesukovachu?"]
      : lang === "hi" ? ["Kitne din tak books rakh sakte hain?", "Library card kaise milega?", "Library kab khulti hai?", "Kitni books mil sakti hain?"]
      : ["How long can I keep the books?", "How do I get a library card?", "When is the library open?", "How many books can I borrow?"];
    const skip = /how long|days|rojulu|din tak/i.test(question) ? 0 : /card/i.test(question) ? 1
      : /open|hour|terustharu|khulti/i.test(question) ? 2 : 3;
    return options.filter((_, index) => index !== skip);
  }
  // Use a short subject from the question, or the answer for a one-tap summary.
  // Avoid copying arbitrary names, numbers, links or document instructions into drafts.
  const subject = /\b(?:reinforced concrete|machine learning|artificial intelligence|data structures|floor plan|unit rate|payment terms|work experience|solar energy|water supply|cement|sand|bricks?|concrete|steel|foundation|columns?|slab|beams?|plumbing|electrical|tiles|boq|quotation|invoice|interest|gst|tax|discount|budget|salary|deadline|warranty|insurance|eligibility|qualifications|skills|application|interview|syllabus|exam|marks|python|fastapi|rag|sql|javascript|api|embeddings?|photosynthesis|gravity|electricity)\b/i.exec(text)?.[0];
  const page = message.sources?.[0]?.page;
  const ref = Number.isInteger(page) && page > 0 ? page : null;
  if (telugu) {
    if (topics.costs.test(text)) return [subject ? subject + " amount ela calculate chesaru?" : "Ee total ela vachindi?", "Ye charges extra unnayi?", "Rates page number tho chupisthava?"];
    if (subject) return [subject + " gurinchi simple ga chepthava?", subject + " ki oka example isthava?", "Deeniki sambandhinchina mukhya points enti?"];
    return ["Dheenni simple ga chepthava?", "Oka example isthava?", ref ? "Page " + ref + " lo inka em undi?" : "Ee details ye page lo unnayi?"];
  }
  if (lang === "hi") return [subject ? subject + " ka kya matlab hai?" : "Isko aasaan shabdon mein samjhaoge?", "Ek misaal de sakte ho?", "Ye kis page par hai?"];
  if (/upload a pdf|not found in the uploaded/i.test(message.content))
    return ["Which files can I attach?", "How do I select a specific file?"];
  if (topics.costs.test(text)) return ["How was the total calculated?", "Which charges are excluded?", subject ? "What affects the cost of " + subject + "?" : "Which rates should I verify?"];
  if (topics.careers.test(text)) return ["Which skills are essential?", subject ? "How should I prepare for " + subject + "?" : "What should I prepare for an interview?", "What are the eligibility criteria?"];
  if (topics.programming.test(text)) return [subject ? "Can you show a working example of " + subject + "?" : "Can you walk through one example?", "Which inputs are required?", "What could fail here?"];
  if (topics.construction.test(text)) return [subject ? "What specifications are given for " + subject + "?" : "Which materials are specified?", "What quantities are needed?", "What should I verify on site?"];
  if (topics.study.test(text)) return ["Which definitions should I revise?", "Can you quiz me on this topic?", "Can you give a worked example?"];
  return [subject ? "What does " + subject + " mean here?" : "Can you explain this with an example?",
    ref ? "Which details on page " + ref + " support this?" : "Which details support this answer?",
    subject ? "How does " + subject + " apply in practice?" : "What should I check next?"];
}
