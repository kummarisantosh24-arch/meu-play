document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-open-video-picker]").forEach((button) => {
    const inputId = button.getAttribute("aria-controls");
    const input = inputId ? document.getElementById(inputId) : null;
    if (!(input instanceof HTMLInputElement)) {
      return;
    }

    button.addEventListener("click", () => {
      if (typeof input.showPicker === "function") {
        input.showPicker();
      } else {
        input.click();
      }
    });

    const status = button.parentElement.querySelector(
      "[data-video-picker-status]",
    );
    input.addEventListener("change", () => {
      const maxFiles = Number(input.dataset.maxFiles) || 10;
      const files = Array.from(input.files || []);
      if (files.length > maxFiles) {
        input.setCustomValidity(`Choose no more than ${maxFiles} videos.`);
        status.textContent = `You selected ${files.length} videos. Choose no more than ${maxFiles}.`;
        input.reportValidity();
        return;
      }

      input.setCustomValidity("");
      status.textContent = files.length
        ? `Selected ${files.length} video${files.length === 1 ? "" : "s"}: ${files.map((file) => file.name).join(", ")}`
        : "No videos selected.";
    });

    input.form.addEventListener("submit", (event) => {
      const maxFiles = Number(input.dataset.maxFiles) || 10;
      if (input.files.length > maxFiles) {
        event.preventDefault();
        input.setCustomValidity(`Choose no more than ${maxFiles} videos.`);
        input.reportValidity();
      }
    });
  });
});
