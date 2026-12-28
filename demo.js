const cases = [
  {
    id: "INK-04-02", title: "Cash rounding", source: "Fictional Indian receipt",
    alt: "Receipt showing Total 850.22, Round off 0.22 minus, and Cash Paid 850.00.",
    caption: "The printed total and the cash paid differ by 22 paise.",
    finding: "The rounding row ends with a minus sign. Taking 0.22 off 850.22 gives 850.00. A separate Patram read confirms that amount on the cash paid row.",
  },
  {
    id: "INK-04-04", title: "Split payment", source: "Fictional Indian receipt",
    alt: "Receipt showing Net payable 1,085.72, cash tendered of 600 and 650, and change of 164.28.",
    caption: "The customer used two cash payments and received change.",
    finding: "The original answer was right. The two payments add up to 1,250.00. After subtracting 164.28 in change, the amount is 1,085.72. SatyaCheck still sent it to review.",
  },
  {
    id: "INK-01-10", title: "Missing amount", source: "Fictional Indian receipt",
    alt: "Receipt with a GST breakdown and no final amount payable.",
    caption: "The page shows tax. It has no printed amount payable.",
    finding: "The reads found the tax, but neither established an amount payable. SatyaCheck leaves the answer blank.",
  },
  {
    id: "WR-test-0242", title: "Tax mistaken for total", source: "WildReceipt · recorded reads",
    fields: [["Subtotal", "661.00"], ["Tax label", "MVA-25%"], ["Tax amount", "132.20"]],
    caption: "Only the saved model reads are shown for this benchmark receipt.",
    finding: "Patram’s first read left the amount blank. The structured read labeled 132.20 as payable, and SatyaCheck accepted it. That number was the tax. The benchmark reference is 661.00.",
  },
];

const el = (id) => document.getElementById(id);
const write = (id, value) => { el(id).textContent = value; };
const actions = { accept: "Accept", review: "Review", abstain: "Abstain" };
const outcomes = { correct: "Matches the reference", wrong: "Silent error", review: "Sent to a person", abstain: "Left blank" };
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
  write("progress", "The result will show Patram’s first answer, SatyaCheck’s decision and the reference amount.");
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
  write("confidence", result.digitConfidence == null ? "" : "Lowest digit token " + percent(result.digitConfidence));
  write("decision", actions[result.status]);
  write("answer", result.answer == null ? "No amount returned" : amount(result.answer));
  write("reference", amount(result.reference));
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
  write("structured", pretty(result.structured ?? "No structured value returned"));
  el("reread").hidden = result.paymentRows == null;
  if (result.paymentRows != null) {
    write("payment", pretty(result.paymentRows) + (result.confirmation == null ? "" : "\n\nSeparate read: " + result.confirmation));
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
  write("progress", worker ? "Checking the saved reads…" : "Loading the verifier. This can take a few seconds the first time.");
  try {
    const result = await replay("case", receipt.id);
    showCase(result, receipt);
    write("progress", "");
  } catch (error) {
    write("progress", "The replay couldn’t run. Try again, or open the source code for the saved results.");
    console.error(error);
  } finally {
    busy(false);
  }
});

el("run-study").addEventListener("click", async () => {
  busy(true);
  el("study-status").hidden = false;
  el("study-result").hidden = true;
  write("study-status", "Replaying all 192 saved receipts…");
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
    write("study-status", "Finished all 192 receipts.");
    el("study-result").hidden = false;
  } catch (error) {
    write("study-status", "The replay couldn’t run. Try again, or open the source code for the saved results.");
    console.error(error);
  } finally {
    busy(false);
  }
});
