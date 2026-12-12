// The browser displays saved MCP responses. Only the local demo runs the engine.
const reasons = {
  pilot_conditions_met: "The price is within the limit and all purchase conditions are met.",
  amount_above_pilot_limit: "One cent over the $5,000.00 limit. A person must review the request.",
  supplier_blocked: "The supplier is blocked. The policy declines the purchase at any price.",
  budget_unavailable: "The budget is unavailable. A person must review the request.",
  supplier_new: "This supplier is new. A person must review the request.",
};
const actions = ["ALLOW", "DECLINE", "REVIEW"];
const headings = {
  cent: "One cent more", blocked: "Blocked supplier",
  budget: "No budget", new: "New supplier",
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
    manual_review_required: fields.manual_review_required ? "Manual check" : "No manual check",
  };
  for (const [key, value] of Object.entries(facts)) {
    const item = document.createElement("li");
    item.textContent = value;
    if (fields[key] !== baseline[key]) item.className = "changed";
    find(".facts").append(item);
  }
  find(".reason").textContent = reason;
  find("summary code").textContent = decision.rule_name;
  find("pre").textContent = JSON.stringify(record, null, 2);
  return content;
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
    variants[key] = card(headings[key], records[key], original.fields);
    button.addEventListener("click", () => choose(key));
  }
  function choose(key) {
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(button.dataset.case === key));
    }
    document.querySelector("#comparison").replaceChildren(variants[key].cloneNode(true));
  }
  document.querySelector("#baseline").append(card("Original request", original, original.fields));
  choose("cent");
  document.querySelector("#fallback").hidden = true;
  document.querySelector("#cards").hidden = false;
  choices.hidden = false;
}

start().catch(() => {
  // Leave the static one-cent example and quickstart available if the file cannot load.
  document.querySelector("#fallback").prepend("Interactive preview unavailable. ");
});
