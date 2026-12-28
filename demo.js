const cases = [
  {
    id: "INK-04-02", title: "Cash rounding", source: "Fictional Indian receipt",
    alt: "Receipt showing Total 850.22, Round off 0.22 minus, and Cash Paid 850.00.",
    caption: "Look for the tiny minus sign after the 22 paise.",
    finding: "Patram picked the printed total. The minus sign tells us to take 22 paise off that amount. Patram checked the cash paid line separately and read the same ₹850.00, so SatyaCheck accepted it.",
  },
  {
    id: "INK-04-04", title: "Split payment", source: "Fictional Indian receipt",
    alt: "Receipt showing Net payable 1,085.72, cash tendered of 600 and 650, and change of 164.28.",
    caption: "Two cash payments went in. Some change came back.",
    finding: "Patram had the right answer here. Add ₹600 and ₹650, then take away ₹164.28 in change. That leaves ₹1,085.72. SatyaCheck asked for a second look, so this review could have been avoided.",
  },
  {
    id: "INK-01-10", title: "Missing amount", source: "Fictional Indian receipt",
    alt: "Receipt with a GST breakdown and no final amount payable.",
    caption: "There’s a GST breakdown at the bottom of this receipt.",
    finding: "Patram could see the tax, but the receipt never says how much the customer paid. SatyaCheck left the answer blank.",
  },
  {
    id: "WR-test-0242", title: "The tax line", source: "WildReceipt · saved readings",
    fields: [["Subtotal", "661.00"], ["Tax label", "MVA-25%"], ["Tax amount", "132.20"]],
    caption: "These are the lines Patram read from the receipt.",
    finding: "This is one we got wrong. Patram’s first answer was blank. On another read, it copied 132.20 as the amount due. SatyaCheck accepted it even though it was the tax. The expected amount was 661.00.",
  },
];

const el = (id) => document.getElementById(id);
const write = (id, value) => { el(id).textContent = value; };
const actions = { accept: "Accepted", review: "Asked for review", abstain: "Left blank" };
const outcomes = { correct: "SatyaCheck got it right", wrong: "SatyaCheck got it wrong", review: "No amount accepted", abstain: "No amount accepted" };
const amount = (value) => value == null || value === "NONE" ? "Blank" : String(value);
const percent = (value) => (100 * value).toFixed(2) + "%";

let current = cases[0];
let worker;
let sequence = 0;

function startWorker() {
  worker = new Worker("replay-worker.js");
  return worker;
}

function replay(kind, receipt) {
  const currentWorker = worker ?? startWorker();
  const request = ++sequence;
  return new Promise((resolve, reject) => {
    const finish = (error, value) => {
      clearTimeout(timeout);
      currentWorker.removeEventListener("message", receive);
      currentWorker.removeEventListener("error", failed);
      if (error) {
        currentWorker.terminate();
        worker = undefined;
        reject(new Error(error));
      } else {
        resolve(value);
      }
    };
    const receive = ({ data }) => {
      if (data.request === request) finish(data.error, data.result);
    };
    const failed = (event) => finish(event.message || "The browser replay could not start.");
    const timeout = setTimeout(() => finish("The replay took too long to load."), 45000);
    currentWorker.addEventListener("message", receive);
    currentWorker.addEventListener("error", failed);
    currentWorker.postMessage({ request, kind, receipt });
  });
}

function select(receipt) {
  current = receipt;
  document.querySelectorAll(".choice").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.case === receipt.id));
  });
  write("case-source", receipt.source);
  write("case-name", receipt.title);
  write("case-id", receipt.id);
  write("receipt-caption", receipt.caption);
  el("result").hidden = true;
  el("result").querySelector("details").open = false;
  const image = el("receipt");
  const fields = el("receipt-fields");
  image.hidden = Boolean(receipt.fields);
  fields.hidden = !receipt.fields;
  if (receipt.fields) {
    fields.replaceChildren(...receipt.fields.map(([label, value]) => {
      const row = document.createElement("div");
      const term = document.createElement("dt");
      const desc = document.createElement("dd");
      term.textContent = label;
      desc.textContent = value;
      row.append(term, desc);
      return row;
    }));
    image.removeAttribute("src");
  } else {
    image.alt = receipt.alt;
    image.src = "assets/" + receipt.id + ".webp";
  }
  write("progress", "Check the receipt to see what Patram picked and what SatyaCheck did with it.");
}

for (const receipt of cases) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "choice";
  button.dataset.case = receipt.id;
  button.textContent = receipt.title;
  button.addEventListener("click", () => select(receipt));
  el("choices").append(button);
}
select(current);

function showCase(result, receipt) {
  write("baseline", amount(result.vanilla));
  write("confidence", result.digitConfidence == null ? "" : "Lowest confidence on a digit: " + percent(result.digitConfidence));
  write("decision", actions[result.status]);
  write("answer", result.answer == null ? "" : amount(result.answer));
  write("reference", result.reference == null ? "No amount printed" : amount(result.reference));
  write("outcome", outcomes[result.outcome]);
  write("finding", receipt.finding);
  el("tokens").replaceChildren(...result.tokens.map((token) => {
    const item = document.createElement("li");
    item.textContent = JSON.stringify(token.text) + " " + (token.probability == null ? "unavailable" : percent(token.probability));
    return item;
  }));
  function pretty(read) {
    try { return JSON.stringify(JSON.parse(read), null, 2); } catch { return read; }
  }
  write("structured", pretty(result.structured ?? "Patram returned no fields."));
  el("reread").hidden = result.paymentRows == null;
  if (result.paymentRows != null) {
    write("payment", pretty(result.paymentRows) + (result.confirmation == null ? "" : "\n\nAmount from the separate read: " + result.confirmation));
  }
  el("result").hidden = false;
}

function busy(value) {
  el("run").disabled = value;
  el("run-study").disabled = value;
  document.querySelectorAll(".choice").forEach((button) => { button.disabled = value; });
}

el("run").addEventListener("click", async () => {
  const receipt = current;
  busy(true);
  el("result").hidden = true;
  write("progress", worker ? "Checking the receipt…" : "Getting the checks ready. The first run takes a few seconds.");
  try {
    const result = await replay("case", receipt.id);
    showCase(result, receipt);
    write("progress", "");
  } catch (error) {
    write("progress", "The checks couldn’t run just now. Try again, or see the results in the write-up below.");
    console.error(error);
  } finally {
    busy(false);
  }
});

el("run-study").addEventListener("click", async () => {
  busy(true);
  el("study-status").hidden = false;
  el("study-result").hidden = true;
  write("study-status", "Checking all 192 receipts…");
  try {
    const result = await replay("study");
    const rows = [["All 192", result.all], ["WildReceipt", result.wildreceipt], ["Indian stress set", result.india]];
    el("study-rows").replaceChildren(...rows.map(([label, values]) => {
      const row = document.createElement("tr");
      const heading = document.createElement("th");
      heading.scope = "row";
      heading.textContent = label;
      row.append(heading);
      for (const value of [values.before_wrong, values.after_wrong, percent(values.after_accuracy), percent(values.after_review / values.n)]) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      return row;
    }));
    write("study-status", "Checked all 192 receipts.");
    write("study-note", "The gains came from the fictional Indian receipts. On WildReceipt, both methods still let three wrong amounts through.");
    el("study-result").hidden = false;
  } catch (error) {
    write("study-status", "The checks couldn’t run just now. Try again, or see the results in the write-up below.");
    console.error(error);
  } finally {
    busy(false);
  }
});
