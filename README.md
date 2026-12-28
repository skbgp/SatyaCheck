# SatyaCheck

**Which number should go in the expense register?**

On [this receipt](testdata/INK-04-02.png), Patram reads 850.22. The shop printed that amount next to “Total”. Two lines below, it also printed “CASH PAID 850.00”. The tiny minus sign after 0.22 explains the difference.

SatyaCheck asks Patram 1.5 to read the payment rows again. It checks whether the signed adjustment reconciles the two amounts and whether a second reading confirms what the customer paid. Here it accepts 850.00. If the evidence conflicts, it can ask a person to check. If the amount is missing, it can abstain.

[Two-page write-up](SatyaCheck-Track3.pdf) · [All 192 decisions](results.csv) · [Test protocol](protocol.md)

## Try it without a GPU

Use Python 3.11 or 3.12. The replay uses Patram's saved responses from two Kaggle T4s. It runs the verification rules again and checks the decisions against the original run. The correct answers are used for scoring.

```sh
python -m pip install -r requirements.txt
python satya.py --case INK-04-02
python satya.py --case INK-04-04
python satya.py --case INK-01-10
python satya.py --case WR-test-0242
python satya.py --out decisions.csv --tokens tokens.csv
python -m unittest -v
```

Those four examples show a correction, an unnecessary review, a missing amount and a mistake. A review or abstention returns a null answer. A printed zero is a valid answer.

## What happened on the held-out receipts?

We froze V11 before running these 192 pages. Each method saw the same pages. Vanilla asks for one number. V10 adds structured reads and verification. V11 reuses V10's evidence and asks for more reads on selected conflicts.

| Method | Correct | Wrong | Review | Abstain | Accuracy of accepted answers | Share accepted | Share reviewed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Vanilla Patram | 153 | 25 | 0 | 14 | 85.96% | 92.71% | 0% |
| V10 | 166 | 6 | 5 | 15 | 96.51% | 89.58% | 2.60% |
| V11 | 169 | 3 | 5 | 15 | 98.26% | 89.58% | 2.60% |

Of vanilla's 25 wrong numbers, V11 corrected 18, withheld four, sent one to review and still got two wrong. Of the 153 correct numbers, 150 stayed correct and three went to review. V11 also turned one abstention into a new error. The remaining abstentions produced one correct answer, one review and 11 abstentions.

| Source | Method | Accepted | Wrong among accepted | Accuracy | Reviewed | Abstained |
|---|---|---:|---:|---:|---:|---:|
| WildReceipt | Vanilla | 94/96 | 3 | 96.81% | 0 | 2 |
| WildReceipt | V11 | 94/96 | 3 | 96.81% | 2 | 0 |
| Indian stress set | Vanilla | 84/96 | 22 | 73.81% | 0 | 12 |
| Indian stress set | V11 | 78/96 | 0 | 100% | 3 | 15 |

**Where it helped.** All three extra fixes over V10 came from signed cash rounding on fictional Indian receipts. V11 made 14 extra calls on seven pages, adding 61 seconds to the V10 pipeline. The complete run took 54.5 minutes including setup. We did not measure production latency.

**Where it failed.** There was no net gain on WildReceipt. For WR-test-0242, vanilla said NONE. The structured read picked 132.20 labeled MVA-25%, the VAT on a 661.00 bill. The verifier accepted it. WR-test-0122 picked savings instead of the total. WR-test-0370 picked the subtotal instead of the card charge. Our next test would check tax and savings labels in more languages before allowing a fallback to override an abstention.

A silent error is an accepted number that differs from the reference, including a number returned when no payable was printed. Numeric comparisons use decimal values. Accepted accuracy excludes reviews and abstentions. Vanilla's 14 abstentions include 12 explicit NONE responses and two unparseable outputs. One page produced 640 invalid token probabilities across four calls. It went to review. The token export keeps those probabilities blank.

## Read new receipts on two GPUs

The original run used FP16 on two Tesla T4 GPUs and PyTorch 2.11.0+cu130. Start with a CUDA environment containing PyTorch and matching torchvision. Allow internet access and space for the model weights. Each fresh invocation downloads the pinned files into temporary storage, checks their hashes and loads the model's custom code. Review [the model lock](patram.lock.json) and [the loader](inference.py) first. The official model is [BharatGen Patram 1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B). The study used the pinned [Hugging Face mirror](https://huggingface.co/militresearch/Patram1.5-7B). No model weights are included.

```sh
python -m pip install -r requirements-gpu.txt
python satya.py --image testdata/INK-04-02.png --dataset india
python satya.py --batch india --out fresh-india.jsonl
python satya.py --responses fresh-india.jsonl --out india.csv
```

For the full test, obtain the [WildReceipt archive](https://download.openmmlab.com/mmocr/data/wildreceipt.tar) under its applicable terms. The preparation step checks the archive, the 96 selected pages and their Total_value annotations. WildReceipt images are excluded from this repository.

```sh
python prepare_public.py /path/to/wildreceipt.tar
python satya.py --batch all --out fresh.jsonl
python satya.py --responses fresh.jsonl --out fresh.csv --tokens fresh-tokens.csv
```

The standalone image adapter was checked by feeding it all 590 recorded model calls and comparing the decisions. The original Kaggle run supplied the measurements. Fresh GPU outputs can vary.

## How the test was built

We sampled 96 previously unused WildReceipt test pages with one parseable Total_value. We excluded prior pages and checked the new set against 2,865 earlier images. This is a project holdout. We cannot know what Patram saw during pretraining.

The [Indian set](testdata/) has eight fictional merchants and twelve cases per merchant. Each ledger records amounts in paise. Sixteen pages intentionally omit a payable. We use the adjusted cash amount when the receipt explicitly applies rounding to cash. A separate balance does not replace an invoice total. We developed the rules on earlier examples of similar problems. Real Indian shops may have very different layouts. The optional [generator](india.py) uses NumPy and macOS fonts. The rendered images are included so replay needs neither.

The [original freeze manifest](freeze.json) records the hashes of the experiment, including private packaging files omitted here. The replay checks the frozen rules, prompt files, scoring inputs and synthetic images. The released CLI wraps the original per-page scoring functions. The compressed file in testdata contains model outputs, token scores and decision traces. Python reads missing floating-point scores as NaN. The CSV export is easier to inspect.
