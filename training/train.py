"""Fine-tune a small pretrained encoder on synthetic agent tool requests, CPU only."""

import json
from pathlib import Path
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer, set_seed

MODEL = "google/bert_uncased_L-2_H-128_A-2"
LABELS = ["search_documents", "query_rates", "boq_total"]
ITEMS = [
    "cement",
    "TMT steel",
    "sand",
    "bricks",
    "tiles",
    "concrete",
    "timber",
    "paint",
    "glass",
    "gravel",
]
TRAIN = [
    [
        "What does the {x} agreement say?",
        "Find the {x} delivery date",
        "Summarize the {x} document",
        "Explain the {x} contract",
        "Read the warranty on {x}",
        "Where is the {x} clause?",
        "Show terms for {x}",
    ],
    [
        "Which quote has the lowest {x} rate?",
        "List {x} prices by supplier",
        "Average rate for {x}",
        "Maximum {x} unit price",
        "Compare all {x} rates",
        "Cheapest {x} per unit",
        "Count listed prices of {x}",
    ],
    [
        "Total for {n} bags of {x} at INR 400",
        "Multiply {n} by 25 for {x}",
        "Calculate {n} units of {x} at 80 each",
        "What is {n} times 90 for {x}?",
        "Estimate {n} boxes of {x} at 30 each",
        "Cost for {n} kg {x} at INR 45 per kg",
        "Add up {n} pieces of {x} at 19 each",
    ],
]
TEST = [
    [
        "Locate the payment clause",
        "Explain the uploaded quotation",
        "When is delivery due?",
        "Show me the warranty conditions",
    ],
    [
        "Which vendor offers the cheapest pipes?",
        "Show minimum labour rates",
        "Compare supplier prices for wood",
        "Mean price of copper per kg",
    ],
    [
        "Compute 15 units at 33 each",
        "Total of 20 bags at INR 50",
        "Multiply 17 by 5",
        "How much for 6 rolls at 18 per roll?",
    ],
]


def main():
    torch.set_num_threads(2)
    set_seed(17)
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL,
        num_labels=3,
        id2label=dict(enumerate(LABELS)),
        label2id={s: i for i, s in enumerate(LABELS)},
    )
    # Update both attention blocks and the head, but keep word embeddings fixed.
    model.base_model.embeddings.requires_grad_(False)
    rows = [
        (template.format(x=x, n=i + 2), label)
        for label, group in enumerate(TRAIN)
        for template in group
        for i, x in enumerate(ITEMS)
    ]
    test = [(q, i) for i, group in enumerate(TEST) for q in group]

    def batch(data):
        return tokenizer(
            [q for q, _ in data],
            padding=True,
            truncation=True,
            max_length=64,
            return_tensors="pt",
        )

    @torch.no_grad()
    def score():
        model.eval()
        y = model(**batch(test)).logits.argmax(1).tolist()
        return sum(p == t for p, (_, t) in zip(y, test)), y

    before, _ = score()
    opt = torch.optim.AdamW(
        [
            {"params": model.base_model.encoder.parameters(), "lr": 0.00015},
            {"params": model.base_model.pooler.parameters(), "lr": 0.0003},
            {"params": model.classifier.parameters(), "lr": 0.002},
        ]
    )
    for epoch in range(10):
        model.train()
        order = torch.randperm(len(rows)).tolist()
        for start in range(0, len(rows), 16):
            examples = [rows[i] for i in order[start : start + 16]]
            opt.zero_grad()
            loss = model(
                **batch(examples), labels=torch.tensor([y for _, y in examples])
            ).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
    after, preds = score()
    folder = Path("router")
    model.save_pretrained(folder, safe_serialization=True)
    tokenizer.save_pretrained(folder)
    report = dict(
        base=MODEL,
        revision=model.config._commit_hash,
        train=len(rows),
        test=len(test),
        initial_correct=before,
        final_correct=after,
        predictions=[
            dict(question=q, actual=LABELS[i], predicted=LABELS[p])
            for (q, i), p in zip(test, preds)
        ],
    )
    print("ROUTER_RESULT", before, after, len(test))
    (folder / "metrics.json").write_text(json.dumps(report, indent=2))
    if after < 9 or after <= before:
        raise RuntimeError("Router failed the fixture quality threshold")


if __name__ == "__main__":
    main()
