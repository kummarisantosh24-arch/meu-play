/* MEU PLAY - PAGE MOVEMENT AND INTERACTIONS */

(function () {
    "use strict";

    const reduceMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    // Smooth transitions for internal page links
    document.addEventListener("click", function (event) {
        const link = event.target.closest("a");

        if (!link || reduceMotion) return;
        if (event.defaultPrevented) return;
        if (event.button !== 0) return;
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        if (link.target && link.target !== "_self") return;
        if (link.hasAttribute("download")) return;

        let destination;

        try {
            destination = new URL(link.href, window.location.href);
        } catch {
            return;
        }

        if (destination.origin !== window.location.origin) return;
        if (destination.pathname === window.location.pathname &&
            destination.search === window.location.search) return;

        event.preventDefault();
        document.body.classList.add("meu-page-leaving");

        window.setTimeout(function () {
            window.location.assign(destination.href);
        }, 190);
    });

    // Ripple effect for buttons
    document.addEventListener("click", function (event) {
        const button = event.target.closest(
            "button, .meu-button, .btn"
        );

        if (!button || reduceMotion) return;
        if (button.disabled) return;

        const rect = button.getBoundingClientRect();
        const ripple = document.createElement("span");
        const size = Math.max(rect.width, rect.height);

        ripple.className = "meu-ripple";
        ripple.style.width = size + "px";
        ripple.style.height = size + "px";
        ripple.style.left = (event.clientX - rect.left - size / 2) + "px";
        ripple.style.top = (event.clientY - rect.top - size / 2) + "px";

        const oldPosition = getComputedStyle(button).position;
        if (oldPosition === "static") {
            button.style.position = "relative";
        }

        button.style.overflow = "hidden";
        button.appendChild(ripple);

        window.setTimeout(function () {
            ripple.remove();
        }, 600);
    });

    // Smooth scrolling for same-page anchors
    document.addEventListener("click", function (event) {
        const link = event.target.closest('a[href^="#"]');
        if (!link) return;

        const id = link.getAttribute("href");
        if (!id || id === "#") return;

        const target = document.querySelector(id);
        if (!target) return;

        event.preventDefault();
        target.scrollIntoView({
            behavior: reduceMotion ? "auto" : "smooth",
            block: "start"
        });
    });

})();
