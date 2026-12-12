document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("homeSidebar");
    const sidebarToggle = document.getElementById("homeSidebarToggle");
    const searchForm = document.querySelector(".home-search");
    const searchInput = document.getElementById("homeSearchInput");
    const voiceButton = document.getElementById("homeVoiceSearch");
    const toast = document.getElementById("homeToast");
    let toastTimer;

    function showToast(message) {
        if (!toast) return;
        toast.textContent = message;
        toast.classList.add("is-visible");
        window.clearTimeout(toastTimer);
        toastTimer = window.setTimeout(() => {
            toast.classList.remove("is-visible");
        }, 3200);
    }

    sidebarToggle?.addEventListener("click", () => {
        const isOpen = sidebar?.classList.toggle("is-open");
        sidebarToggle.setAttribute("aria-expanded", String(Boolean(isOpen)));
    });

    sidebar?.querySelectorAll("a").forEach(link => {
        link.addEventListener("click", () => {
            sidebar.classList.remove("is-open");
            sidebarToggle?.setAttribute("aria-expanded", "false");
        });
    });

    document.addEventListener("click", event => {
        if (!event.target.closest(".home-video-menu")) {
            document.querySelectorAll(".home-video-menu[open]").forEach(menu => {
                menu.removeAttribute("open");
            });
        }
    });

    document.addEventListener("keydown", event => {
        if (event.key === "Escape") {
            document.querySelectorAll(".home-video-menu[open]").forEach(menu => {
                menu.removeAttribute("open");
            });
            sidebar?.classList.remove("is-open");
            sidebarToggle?.setAttribute("aria-expanded", "false");
        }
    });

    const metadataObserver = "IntersectionObserver" in window
        ? new IntersectionObserver(entries => {
            entries.forEach(entry => {
                if (!entry.isIntersecting) return;
                const video = entry.target;
                video.preload = "metadata";
                video.load();
                metadataObserver.unobserve(video);
            });
        }, { rootMargin: "250px 0px" })
        : null;

    document.querySelectorAll(".home-thumb-preview").forEach(video => {
        const card = video.closest("[data-video-card]");
        const durationLabel = card?.querySelector("[data-duration]");
        const thumb = video.closest(".home-thumb");

        const requestMetadata = () => {
            if (video.dataset.metadataRequested) return;
            video.dataset.metadataRequested = "true";
            video.preload = "metadata";
            video.load();
        };

        metadataObserver?.observe(video);

        video.addEventListener("loadedmetadata", () => {
            if (!durationLabel || !Number.isFinite(video.duration)) return;
            const totalSeconds = Math.floor(video.duration);
            const minutes = Math.floor(totalSeconds / 60);
            const seconds = String(totalSeconds % 60).padStart(2, "0");
            durationLabel.textContent = `${minutes}:${seconds}`;
        });

        video.addEventListener("error", () => {
            if (durationLabel) {
                durationLabel.textContent = "Unavailable";
                durationLabel.title = "Video duration could not be loaded.";
            }
        });

        thumb?.addEventListener("mouseenter", () => {
            if (window.matchMedia("(hover: none)").matches) return;
            requestMetadata();
            video.play().catch(() => {});
        });

        thumb?.addEventListener("mouseleave", () => {
            video.pause();
            try {
                video.currentTime = 0;
            } catch (_) {
                // Metadata may not be available yet.
            }
        });
    });

    document.querySelectorAll(".home-share-button").forEach(button => {
        button.addEventListener("click", async () => {
            const url = new URL(button.dataset.shareUrl, window.location.href).href;
            const title = button.dataset.shareTitle || "Meu Play video";
            try {
                if (navigator.share) {
                    await navigator.share({ title, url });
                } else if (navigator.clipboard?.writeText) {
                    await navigator.clipboard.writeText(url);
                    showToast("Video link copied.");
                } else {
                    window.prompt("Copy this video link:", url);
                }
            } catch (error) {
                if (error.name !== "AbortError") {
                    showToast("Could not share this video.");
                }
            }
        });
    });

    voiceButton?.addEventListener("click", () => {
        const SpeechRecognition =
            window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            showToast("Voice search is not supported by this browser.");
            return;
        }

        const recognition = new SpeechRecognition();
        recognition.lang = "en-US";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;
        voiceButton.disabled = true;
        voiceButton.classList.add("is-listening");
        voiceButton.setAttribute("aria-label", "Listening for search");
        showToast("Listening… say what you want to find.");

        recognition.addEventListener("result", event => {
            const transcript = event.results?.[0]?.[0]?.transcript?.trim();
            if (!transcript || !searchInput || !searchForm) return;
            searchInput.value = transcript;
            searchForm.requestSubmit();
        });

        recognition.addEventListener("error", event => {
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                showToast("Microphone access was not allowed.");
            } else if (event.error !== "no-speech" && event.error !== "aborted") {
                showToast("Voice search could not start. Try typing your search.");
            }
        });

        recognition.addEventListener("end", () => {
            voiceButton.disabled = false;
            voiceButton.classList.remove("is-listening");
            voiceButton.setAttribute("aria-label", "Search by voice");
        });

        try {
            recognition.start();
        } catch (_) {
            voiceButton.disabled = false;
            voiceButton.classList.remove("is-listening");
            showToast("Voice search is already starting. Please try again.");
        }
    });
});
