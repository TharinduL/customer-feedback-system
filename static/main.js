const form = document.querySelector("#feedbackForm");
const result = document.querySelector("#result");
const ratingInput = document.querySelector("#ratingInput");
const ratingText = document.querySelector("#ratingText");
const stars = [...document.querySelectorAll(".star-button")];
const landingView = document.querySelector("#landingView");
const detailsView = document.querySelector("#detailsView");
const continueBtn = document.querySelector("#continueBtn");
const backBtn = document.querySelector("#backBtn");
const fields = [...form.querySelectorAll("input:not([type='hidden']), textarea")];

const ratingLabels = {
  1: "Needs serious improvement",
  2: "Not great",
  3: "It was okay",
  4: "Good experience",
  5: "Excellent experience",
};

const validators = {
  name(value) {
    if (!value.trim()) return "Name is required.";
    if (value.trim().length < 2) return "Name must be at least 2 characters.";
    return "";
  },
  email(value) {
    if (!value.trim()) return "Email is required.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim())) return "Enter a valid email address.";
    return "";
  },
  phone(value) {
    if (!value.trim()) return "";
    if (!/^[0-9+\-\s()]{7,18}$/.test(value.trim())) return "Enter a valid phone number.";
    return "";
  },
  title(value) {
    if (!value.trim()) return "Title is required.";
    if (value.trim().length < 4) return "Title must be at least 4 characters.";
    return "";
  },
  message(value) {
    if (!value.trim()) return "Message is required.";
    if (value.trim().length < 10) return "Message must be at least 10 characters.";
    return "";
  },
};

fields.forEach((field) => {
  const error = document.createElement("span");
  error.className = "field-error";
  error.id = `${field.name}Error`;
  field.setAttribute("aria-describedby", error.id);
  field.setAttribute("aria-invalid", "false");
  field.closest("label").append(error);
  field.addEventListener("blur", () => validateField(field));
  field.addEventListener("input", () => {
    if (field.classList.contains("invalid")) validateField(field);
  });
});

function validateField(field) {
  const message = validators[field.name]?.(field.value) || "";
  const error = field.closest("label").querySelector(".field-error");
  field.classList.toggle("invalid", Boolean(message));
  field.classList.toggle("valid", !message && Boolean(field.value.trim()));
  field.setAttribute("aria-invalid", String(Boolean(message)));
  error.textContent = message;
  return !message;
}

function validateForm() {
  const valid = fields.map(validateField).every(Boolean);
  if (!valid) form.querySelector(".invalid")?.focus();
  return valid;
}

function setRating(value) {
  ratingInput.value = value;
  ratingText.textContent = ratingLabels[value];
  stars.forEach((star) => {
    const active = Number(star.dataset.rating) <= value;
    star.classList.toggle("active", active);
    star.setAttribute("aria-checked", String(Number(star.dataset.rating) === value));
  });
}

stars.forEach((star) => {
  star.addEventListener("click", () => setRating(Number(star.dataset.rating)));
});

continueBtn.addEventListener("click", () => {
  result.classList.add("hidden");
  if (!ratingInput.value) {
    result.classList.remove("hidden");
    result.classList.add("error");
    result.textContent = "Please tap a star rating first.";
    return;
  }
  landingView.classList.add("hidden");
  detailsView.classList.remove("hidden");
  form.querySelector("input[name='name']").focus();
});

backBtn.addEventListener("click", () => {
  detailsView.classList.add("hidden");
  landingView.classList.remove("hidden");
  result.classList.add("hidden");
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  result.classList.add("hidden");
  if (!ratingInput.value) {
    result.classList.remove("hidden");
    result.classList.add("error");
    result.textContent = "Please tap a star rating before submitting.";
    return;
  }
  if (!validateForm()) {
    result.classList.remove("hidden");
    result.classList.add("error");
    result.textContent = "Please fix the highlighted fields.";
    return;
  }
  const data = Object.fromEntries(new FormData(form).entries());

  const response = await fetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const payload = await response.json();

  result.classList.remove("hidden", "error");
  if (!response.ok) {
    result.classList.add("error");
    result.textContent = payload.error || "Could not submit feedback.";
    return;
  }

  form.reset();
  ratingInput.value = "";
  ratingText.textContent = "Tap a star to rate us";
  stars.forEach((star) => {
    star.classList.remove("active");
    star.setAttribute("aria-checked", "false");
  });
  fields.forEach((field) => {
    field.classList.remove("valid", "invalid");
    field.setAttribute("aria-invalid", "false");
    field.closest("label").querySelector(".field-error").textContent = "";
  });
  detailsView.classList.add("hidden");
  landingView.classList.remove("hidden");
  result.textContent = `Thank you. Your feedback ticket is ${payload.ticket_id}.`;
});
