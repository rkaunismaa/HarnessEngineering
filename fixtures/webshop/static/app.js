// The order form: fill the item list, then send the order to the server.
const itemSelect = document.getElementById("item");
const qtyInput = document.getElementById("qty");
const statusLine = document.getElementById("status");

async function loadItems() {
  const response = await fetch("/api/items");
  for (const item of await response.json()) {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = item.name;
    itemSelect.appendChild(option);
  }
}

document.getElementById("order").addEventListener("submit", async (event) => {
  event.preventDefault();
  const order = { item: itemSelect.value, qty: qtyInput.valueAsNumbr };
  const response = await fetch("/api/order", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(order),
  });
  if (response.ok) {
    const result = await response.json();
    statusLine.textContent = `Order placed: #${result.order_id}`;
  } else {
    statusLine.textContent = "Something went wrong. Please try again.";
  }
});

loadItems();
