// The browser displays saved MCP responses. Only the user's local setup runs the engine.
const reasons = {
  pilot_conditions_met: "Within the limit. All purchase conditions are met.",
  amount_above_pilot_limit: "Over the $5,000.00 limit. Human review is required.",
  supplier_blocked: "The supplier is blocked. The policy declines the purchase at any price.",
  budget_unavailable: "The budget is unavailable. Human review is required.",
  supplier_new: "This supplier is new. Human review is required.",
};
const actions = ["ALLOW", "DECLINE", "REVIEW"];
const questions = {
  cent: "What if the price goes up by one cent to $5,000.01?",
  blocked: "What if the price stays at $5,000.00 but the supplier is blocked?",
  budget: "What if the price stays at $5,000.00 but the budget is unavailable?",
  new: "What if the price stays at $5,000.00 but we use a new supplier?",
};
const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

function card(title, record, baseline) {
  const { fields, decision } = record;
  const action = actions[decision.action_type];
  const reason = reasons[decision.outputs.reason];
  if (!action || !reason || fields.currency !== "USD") throw new Error("Unexpected record");
  const content = document.querySelector("#result").content.cloneNode(true);
  const find = selector => content.querySelector(selector);
  find("h2").textContent = title;
  find(".badge").textContent = action;
  find(".badge").dataset.action = action;
  find(".price").textContent = money.format(fields.amount_minor / 100);
  const facts = {
    supplier_status: {approved: "Approved supplier", blocked: "Blocked supplier", new: "New supplier"}[fields.supplier_status],
    budget_available: fields.budget_available ? "Budget available" : "No budget",
    manual_review_required: fields.manual_review_required ? "Manual check requested" : "No manual check requested",
  };
  for (const [key, value] of Object.entries(facts)) {
    const item = document.createElement("li");
    item.textContent = value;
    if (fields[key] !== baseline[key]) item.className = "changed";
    find(".facts").append(item);
  }
  find(".reason").textContent = reason;
  find("summary code").textContent = decision.rule_name;
  find(".digest").textContent = "SHA-256  " + record.decision_hash.slice(0, 16) + "…";
  find("pre").textContent = JSON.stringify(record, null, 2);
  return content;
}

function setupPrompt() {
  const prompt = document.querySelector("#prompt");
  if (typeof prompt.showModal !== "function") return;
  const input = prompt.querySelector("textarea");
  const status = prompt.querySelector('[role="status"]');
  document.querySelector("#ask").addEventListener("click", () => {
    status.textContent = "";
    prompt.showModal();
  });
  prompt.querySelector("#copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(input.value);
      status.textContent = "Prompt copied.";
    } catch {
      input.focus();
      input.select();
      status.textContent = "The prompt is selected. Use your device’s Copy command.";
    }
  });
  document.querySelector(".ask").hidden = false;
}

async function start() {
  const response = await fetch("records.json");
  if (!response.ok) throw new Error("Missing records");
  const records = await response.json();
  const choices = document.querySelector("#choices");
  const buttons = choices.querySelectorAll("button");
  const original = records.limit;
  const variants = {};
  for (const button of buttons) {
    const key = button.dataset.case;
    variants[key] = card("Second request", records[key], original.fields);
    button.addEventListener("click", () => choose(key));
  }
  function choose(key) {
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(button.dataset.case === key));
    }
    document.querySelector("#question").textContent = questions[key];
    document.querySelector("#comparison").replaceChildren(variants[key].cloneNode(true));
    document.querySelector("#replay-note").textContent = key === "cent"
      ? "Local replay matched both decisions returned to Codex"
      : "Replay the five purchase decisions locally";
    const requests = [original, records[key]].map(({ rule_id, fields, now_utc_ms }) =>
      JSON.stringify({ rule_id, fields, now_utc_ms }));
    document.querySelector("#prompt textarea").value = [
      document.querySelector("#request").textContent,
      "",
      "Use the ruledsl_usd MCP server to call evaluate_case once per request below.",
      "Amounts are in whole US cents. Show both decisions, matching rules and reasons.",
      "If the server is unavailable, say so. Do not simulate a result or place an order.",
      "",
      ...requests,
    ].join("\n");
  }
  document.querySelector("#baseline").append(card("First request", original, original.fields));
  choose("cent");
  document.querySelector("#fallback").hidden = true;
  document.querySelector("#cards").hidden = false;
  choices.hidden = false;
  setupPrompt();
}

start().catch(() => {
  document.querySelector("#fallback").hidden = false;
  document.querySelector("#fallback").prepend("Interactive preview unavailable. ");
});
