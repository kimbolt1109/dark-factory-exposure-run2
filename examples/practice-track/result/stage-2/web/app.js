"use strict";

const display = document.querySelector('[data-testid="counter-value"]');
const button = document.querySelector('[data-testid="increment-button"]');
const problem = document.querySelector(".problem");

// Sends one request and shows the number the server answered with. On a failed
// request the number shown stays as it was.
async function show(method, path) {
  try {
    const response = await fetch(path, { method, cache: "no-store" });
    const body = response.ok ? await response.json() : null;
    if (!body || !Number.isInteger(body.value)) {
      throw new Error("no value in the answer");
    }
    display.textContent = String(body.value);
    problem.hidden = true;
  } catch {
    problem.hidden = false;
  }
}

// Requests run one at a time in the order asked for, so a late answer can never
// replace a newer one.
let queue = Promise.resolve();

function enqueue(method, path) {
  queue = queue.then(() => show(method, path));
}

button.addEventListener("click", () => enqueue("POST", "/counter/increment"));
enqueue("GET", "/counter");
