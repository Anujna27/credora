const $ = (id) => document.getElementById(id);
let demoTokenPromise;

document.querySelectorAll(".nav-btn").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((view) => view.classList.add("hidden"));
    button.classList.add("active");
    $(button.dataset.view).classList.remove("hidden");
  });
});

async function api(path, body) {
  $("loading").classList.remove("hidden");
  $("error").classList.add("hidden");
  try {
    let token = $("customer-token").value.trim() || sessionStorage.getItem("policymesh_customer_token");
    if (!token) {
      demoTokenPromise ||= fetch("/api/auth/token?user_id=demo-customer&role=student", { method: "POST" })
        .then(async (response) => {
          if (!response.ok) throw new Error("Sign in through the host application and provide your access token above.");
          const result = await response.json();
          sessionStorage.setItem("policymesh_customer_token", result.access_token);
          return result.access_token;
        });
      token = await demoTokenPromise;
    }
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail ? JSON.stringify(data.detail) : "Request failed");
    }
    return data;
  } catch (error) {
    $("error").textContent = error.message;
    $("error").classList.remove("hidden");
    throw error;
  } finally {
    $("loading").classList.add("hidden");
  }
}

function ragContext(fallbackAnswer) {
  const raw = $("rag-context-json").value.trim();
  if (raw) return JSON.parse(raw);
  if (fallbackAnswer) return { answer: fallbackAnswer, citations: [], retrieved: true };
  return null;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;",
  }[ch]));
}

function reportError(error) {
  $("error").textContent = error.message || "Request failed";
  $("error").classList.remove("hidden");
}

$("suggest-btn").addEventListener("click", async () => {
  try {
    const data = await api("/api/decision-support/actions/suggest", {
      query: $("action-query").value,
      rag_answer: $("action-answer").value || null,
      rag_context: ragContext($("action-answer").value),
    });
    $("suggestions").innerHTML = data.suggestions.map((item) => `
      <article class="card">
        <h3>${escapeHtml(item.title)}</h3>
        <p>${escapeHtml(item.description)}</p>
        <small>${escapeHtml(item.reason)}</small>
      </article>`).join("");
  } catch (error) { reportError(error); }
});

$("checklist-btn").addEventListener("click", async () => {
  try {
    const data = await api("/api/decision-support/loan/checklist", {
      checklist_type: $("checklist-type").value,
      customer_request: $("checklist-request").value,
      rag_answer: null,
      rag_context: ragContext(null),
      completed_documents: [],
    });
    $("checklist-result").innerHTML = `
      <h2>${escapeHtml(data.title)}</h2>
      ${data.items.map((item) => `
        <div class="check-row">
          <input type="checkbox" data-document="${escapeHtml(item.name)}" ${item.completed ? "checked" : ""}>
          <div>
            <strong>${escapeHtml(item.name)}</strong>
            <span class="status-pill status-${item.requirement.replace("_", "-")}">${escapeHtml(item.requirement)}</span>
            <p>${escapeHtml(item.reason)}</p>
          </div>
        </div>`).join("")}
      ${data.limitations.map((item) => `<p class="notice">${escapeHtml(item)}</p>`).join("")}
      <p id="missing-documents"><strong>Missing documents:</strong> ${escapeHtml(data.missing_documents.join(", ") || "None")}</p>`;
    $("checklist-result").querySelectorAll('input[type="checkbox"][data-document]').forEach((checkbox) => {
      checkbox.addEventListener("change", () => {
        const missing = [...$("checklist-result").querySelectorAll('input[type="checkbox"][data-document]:not(:checked)')]
          .map((item) => item.dataset.document);
        $("missing-documents").innerHTML = `<strong>Missing documents:</strong> ${escapeHtml(missing.join(", ") || "None")}`;
      });
    });
  } catch (error) { reportError(error); }
});

function numberValue(id) {
  const value = $(id).value;
  return value === "" ? null : Number(value);
}

$("draft-btn").addEventListener("click", async () => {
  try {
    const amount = numberValue("draft-amount");
    const data = await api("/api/decision-support/actions/draft", {
      draft_type: $("draft-type").value,
      rag_context: ragContext(null),
      details: {
        transaction_date: $("draft-date").value || null,
        transaction_reference: $("draft-reference").value || null,
        amount,
        receiver_details: $("draft-receiver").value || null,
        bank_name: $("draft-bank").value || null,
        customer_name: $("draft-name").value || null,
        account_reference: $("draft-account").value || null,
        issue_description: $("draft-issue").value || null,
        desired_resolution: $("draft-resolution").value || null,
      },
      customer_confirmed: false,
    });
    $("draft-result").classList.remove("hidden");
    $("draft-editor").value = data.draft;
    $("draft-confirm").checked = false;
    $("draft-confirm").disabled = !data.ready_to_finalize;
    $("draft-preview").textContent = "";
    $("draft-status").textContent = data.missing_fields.length
      ? `Missing: ${data.missing_fields.join(", ")}. Complete the form and regenerate before confirming.`
      : "Ready for review";
  } catch (error) { reportError(error); }
});

$("copy-draft").addEventListener("click", async () => {
  if ($("draft-confirm").disabled) {
    $("draft-status").textContent = "Complete required information and regenerate this draft before confirming.";
    return;
  }
  if (!$("draft-confirm").checked) {
    $("draft-status").textContent = "Customer confirmation is required before copying or further action.";
    return;
  }
  try {
    await navigator.clipboard.writeText($("draft-editor").value);
    $("draft-status").textContent = "Draft copied after customer confirmation.";
  } catch (error) {
    $("draft-status").textContent = `Copy failed: ${error.message}`;
  }
});

$("preview-draft").addEventListener("click", () => {
  $("draft-preview").textContent = $("draft-editor").value;
  $("draft-status").textContent = $("draft-confirm").checked
    ? "Customer-reviewed draft preview."
    : "Preview only. Explicit confirmation is still required.";
});

function loanPayload(prefix) {
  return {
    monthly_income: numberValue(`${prefix}-income`),
    employment_type: prefix === "loan" ? $("loan-employment").value || null : null,
    existing_obligations: numberValue(`${prefix}-obligations`),
    requested_loan_amount: numberValue(`${prefix}-loan`),
    loan_tenure_months: numberValue(`${prefix}-tenure`),
  };
}

function renderCriteria(criteria) {
  return criteria.map((item) => {
    const slug = item.status.toLowerCase().replaceAll(" ", "-");
    return `<div class="check-row">
      <div>
        <strong>${escapeHtml(item.name)}</strong>
        <span class="status-pill status-${slug}">${escapeHtml(item.status)}</span>
        <p>${escapeHtml(item.explanation)}</p>
      </div>
    </div>`;
  }).join("");
}

$("eligibility-btn").addEventListener("click", async () => {
  try {
    const data = await api("/api/decision-support/loan/eligibility", {
      monthly_income: numberValue("loan-income"),
      employment_type: $("loan-employment").value || null,
      existing_obligations: numberValue("loan-obligations"),
      requested_loan_amount: numberValue("loan-requested"),
      loan_tenure_months: numberValue("loan-tenure"),
      rag_context: ragContext(null),
    });
    $("eligibility-result").innerHTML = `
      ${renderCriteria(data.criteria)}
      <p class="notice">${escapeHtml(data.disclaimer)}</p>
      ${data.missing_information.length ? `<p><strong>Missing:</strong> ${escapeHtml(data.missing_information.join(", "))}</p>` : ""}
    `;
  } catch (error) { reportError(error); }
});

$("simulate-btn").addEventListener("click", async () => {
  try {
    const baseline = loanPayload("base-sim");
    const modified = loanPayload("sim");
    const context = ragContext(null);
    baseline.rag_context = context;
    modified.rag_context = context;
    const rateSourceTitle = $("sim-rate-source").value.trim();
    const rateSourceLocation = $("sim-rate-location").value.trim();
    const data = await api("/api/decision-support/loan/simulate", {
      baseline,
      modified,
      annual_interest_rate: numberValue("sim-rate"),
      annual_interest_rate_source: rateSourceTitle
        ? {
          title: rateSourceTitle,
          source_uri: /^https?:\/\//i.test(rateSourceLocation) ? rateSourceLocation : null,
          section: rateSourceLocation || null,
        }
        : null,
    });
    const emi = data.modified_indicative_emi === null
      ? "Indicative EMI unavailable"
      : `Modified indicative EMI: ${data.modified_indicative_emi}`;
    $("simulation-result").innerHTML = `
      <h2>Baseline conditions</h2>
      ${renderCriteria(data.baseline.criteria)}
      <h2>Modified conditions</h2>
      ${renderCriteria(data.modified.criteria)}
      <p><strong>${escapeHtml(emi)}</strong></p>
      <p>${escapeHtml(data.emi_disclaimer || "")}</p>
      <p><strong>Changes:</strong> ${escapeHtml(data.conditions_changed.join("; ") || "No input changed")}</p>
      <p class="notice">${escapeHtml(data.disclaimer)}</p>
    `;
  } catch (error) { reportError(error); }
});
