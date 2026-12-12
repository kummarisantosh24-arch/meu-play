document.addEventListener("DOMContentLoaded", function () {
    const splash = document.getElementById("meu-splash");
    const reducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    document.body.classList.add("meu-page-enter");

    // Show the opening screen only on the first page
    // opened in this browser tab.
    let alreadyShown = false;

    try {
        alreadyShown = sessionStorage.getItem("meuIntroShown") === "yes";

        if (!alreadyShown) {
            sessionStorage.setItem("meuIntroShown", "yes");
        }
    } catch (error) {
        // Continue normally if browser storage is unavailable.
    }

    if (splash) {
        if (alreadyShown || reducedMotion) {
            splash.classList.add("hide");
            setTimeout(() => splash.remove(), 650);
        } else {
            setTimeout(function () {
                splash.classList.add("hide");

                setTimeout(function () {
                    splash.remove();
                }, 650);
            }, 1600);
        }
    }

    // Smooth transitions for links within this website.
    document.addEventListener("click", function (event) {
        const link = event.target.closest("a");

        if (!link || event.defaultPrevented) return;
        if (event.button !== 0) return;
        if (event.ctrlKey || event.metaKey ||
            event.shiftKey || event.altKey) return;
        if (link.target === "_blank" || link.hasAttribute("download")) return;

        let destination;

        try {
            destination = new URL(link.href, window.location.href);
        } catch (error) {
            return;
        }

        if (destination.origin !== window.location.origin) return;
        if (destination.pathname === window.location.pathname &&
            destination.search === window.location.search &&
            destination.hash) return;

        if (destination.pathname === window.location.pathname &&
            destination.search === window.location.search) return;

        event.preventDefault();
        document.body.style.opacity = "0.65";
        document.body.style.transition = "opacity 0.2s ease";

        setTimeout(function () {
            window.location.href = destination.href;
        }, 180);
    });

    // Restore the page if the user returns with browser navigation.
    window.addEventListener("pageshow", function () {
        document.body.style.opacity = "1";
    });
});

document.addEventListener("DOMContentLoaded", () => {
    const $ = (s, root = document) => root.querySelector(s);
    const $$ = (s, root = document) => [...root.querySelectorAll(s)];

    // Theme
    const body = document.body;
    try {
        if (localStorage.getItem("meu-theme") === "dark")
            body.classList.add("dark");
    } catch (_) {}

    $("#meuTheme")?.addEventListener("click", () => {
        body.classList.toggle("dark");
        try {
            localStorage.setItem(
                "meu-theme",
                body.classList.contains("dark") ? "dark" : "light"
            );
        } catch (_) {}
    });

    // Sidebar
    $("#meuSidebarToggle")?.addEventListener("click", () => {
        $("#meuSidebar")?.classList.toggle("collapsed");
    });

    // Search suggestions and filtering
    const search = $("#miniVideoSearch");

    function filterMiniVideos() {
        const query = (search?.value || "").trim().toLowerCase();
        $$(".mini-video-card[data-title]").forEach(card => {
            const title = (card.dataset.title || "").toLowerCase();
            card.hidden = !title.includes(query);
        });
    }

    search?.addEventListener("input", filterMiniVideos);

    $$(".mini-video-card").forEach(card => {
        const video = $(".mini-video-player", card);
        const soundButton = $(".sound-btn", card);
        const commentsButton = $(".comment-btn", card);
        const commentsPanel = $(".mini-comments-panel", card);
        const moreButton = $(".more-btn", card);
        const moreMenu = $(".mini-more-menu", card);

        soundButton?.addEventListener("click", () => {
            if (!video) return;
            video.muted = !video.muted;
            soundButton.setAttribute("aria-label", video.muted ? "Turn sound on" : "Mute video");
            const label = $("small", soundButton);
            if (label) label.textContent = video.muted ? "Sound off" : "Sound on";
        });

        commentsButton?.addEventListener("click", () => {
            const open = commentsPanel?.classList.toggle("is-open");
            commentsButton.setAttribute("aria-expanded", String(Boolean(open)));
        });

        moreButton?.addEventListener("click", () => {
            const open = moreMenu?.classList.toggle("is-open");
            moreButton.setAttribute("aria-expanded", String(Boolean(open)));
            moreMenu?.setAttribute("aria-hidden", String(!open));
        });

        $(".share-btn", card)?.addEventListener("click", async event => {
            const button = event.currentTarget;
            const url = new URL(button.dataset.shareUrl, window.location.href).href;
            try {
                if (navigator.share) {
                    await navigator.share({ title: button.dataset.shareTitle, url });
                } else if (navigator.clipboard) {
                    await navigator.clipboard.writeText(url);
                    alert("Video link copied.");
                } else {
                    window.prompt("Copy this video link:", url);
                }
            } catch (error) {
                if (error.name !== "AbortError") alert("Could not share this video.");
            }
        });

        const clipButton = $("[data-clip-create]", card);
        const clipStatus = $("[data-clip-status]", card);
        const clipDownload = $("[data-clip-download]", card);
        let clipUrl = null;
        clipButton?.addEventListener("click", async () => {
            if (!video || !video.captureStream || !window.MediaRecorder) {
                clipStatus.textContent = "Video clipping is not supported by this browser.";
                return;
            }

            const start = Number($("[data-clip-start]", card)?.value);
            const end = Number($("[data-clip-end]", card)?.value);
            if (!Number.isFinite(video.duration) || !Number.isFinite(start) ||
                !Number.isFinite(end) || start < 0 || end <= start ||
                end > video.duration) {
                clipStatus.textContent = "Enter a valid start and end time within the video duration.";
                return;
            }

            const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
                ? "video/webm;codecs=vp9,opus"
                : MediaRecorder.isTypeSupported("video/webm") ? "video/webm" : "";
            if (!mimeType) {
                clipStatus.textContent = "This browser cannot create a downloadable video clip.";
                return;
            }

            const originalTime = video.currentTime;
            const stream = video.captureStream();
            const chunks = [];
            let recorder;
            let stopTimer;
            const stopAtEnd = () => {
                if (video.currentTime >= end && recorder?.state === "recording") {
                    recorder.stop();
                    video.pause();
                }
            };

            try {
                if (Math.abs(video.currentTime - start) > 0.05) {
                    await new Promise((resolve, reject) => {
                        const onSeeked = () => {
                            video.removeEventListener("error", onError);
                            resolve();
                        };
                        const onError = () => {
                            video.removeEventListener("seeked", onSeeked);
                            reject(new Error("Could not seek to clip start."));
                        };
                        video.addEventListener("seeked", onSeeked, { once: true });
                        video.addEventListener("error", onError, { once: true });
                        video.currentTime = start;
                    });
                }

                recorder = new MediaRecorder(stream, { mimeType });
                recorder.addEventListener("dataavailable", event => {
                    if (event.data.size) chunks.push(event.data);
                });
                recorder.addEventListener("error", () => {
                    clipStatus.textContent = "Could not create the video clip.";
                });
                recorder.addEventListener("stop", () => {
                    window.clearTimeout(stopTimer);
                    video.removeEventListener("timeupdate", stopAtEnd);
                    stream.getTracks().forEach(track => track.stop());
                    video.pause();
                    video.currentTime = originalTime;
                    if (!chunks.length) {
                        clipStatus.textContent = "No clip data was recorded.";
                        return;
                    }
                    if (clipUrl) URL.revokeObjectURL(clipUrl);
                    clipUrl = URL.createObjectURL(new Blob(chunks, { type: mimeType }));
                    clipDownload.href = clipUrl;
                    clipDownload.hidden = false;
                    clipStatus.textContent = "Clip ready. Download it below.";
                }, { once: true });
                video.addEventListener("timeupdate", stopAtEnd);
                recorder.start();
                await video.play();
                stopTimer = window.setTimeout(
                    () => {
                        if (recorder.state === "recording") {
                            recorder.stop();
                            video.pause();
                        }
                    },
                    (end - start + 2) * 1000
                );
                clipStatus.textContent = "Creating clip...";
            } catch (error) {
                if (recorder?.state === "recording") recorder.stop();
                else stream.getTracks().forEach(track => track.stop());
                clipStatus.textContent = "Could not create the video clip. Check playback permissions and try again.";
            }
        });
    });

    const miniVideos = $$(".mini-video-player");
    if ("IntersectionObserver" in window) {
        const playbackObserver = new IntersectionObserver(entries => {
            entries.forEach(entry => {
                const video = entry.target;
                if (entry.isIntersecting && !video.closest(".mini-video-card")?.hidden) {
                    video.play().catch(() => {});
                } else {
                    video.pause();
                }
            });
        }, { threshold: 0.35 });
        miniVideos.forEach(video => playbackObserver.observe(video));
    }

    const voiceSearchButton = $("#miniVoiceSearch");
    voiceSearchButton?.addEventListener("click", () => {
        const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!Recognition || !search) {
            alert("Voice search is not supported in this browser.");
            return;
        }
        const recognition = new Recognition();
        recognition.lang = "en-US";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;
        recognition.addEventListener("result", event => {
            search.value = event.results[0][0].transcript;
            filterMiniVideos();
        });
        recognition.addEventListener("error", () => {
            alert("Voice search could not start. Check microphone permission and try again.");
        });
        recognition.start();
    });

    // Profile menu
    $("#meuProfileToggle")?.addEventListener("click", () => {
        const menu = $("#meuProfileMenu");
        if (menu) {
            const open = menu.classList.toggle("open");
            $("#meuProfileToggle")?.setAttribute("aria-expanded", String(open));
        }
    });

    document.addEventListener("click", event => {
        const menu = $("#meuProfileMenu");
        if (menu && !event.target.closest(".meu-user-menu")) {
            menu.classList.remove("open");
            $("#meuProfileToggle")?.setAttribute("aria-expanded", "false");
        }
    });

    // Save Watch Later list in this browser
    function readSaved() {
        try { return JSON.parse(localStorage.getItem("meu-watch-later") || "[]"); }
        catch (_) { return []; }
    }
    function updateSavedButtons() {
        const saved = readSaved();
        $$(".meu-save").forEach(btn => {
            const id = btn.dataset.videoId;
            btn.textContent = saved.includes(id) ? "✓ Saved" : "＋ Watch Later";
        });
        const list = $("#meuSavedList");
        if (list) {
            list.replaceChildren();
            saved.forEach(id => {
                const card = $(`.meu-card[data-video-id="${CSS.escape(id)}"]`);
                if (!card) return;
                const item = document.createElement("li");
                item.textContent = card.dataset.title || id;
                list.appendChild(item);
            });
        }
    }

    $$(".meu-save").forEach(btn => btn.addEventListener("click", () => {
        const id = btn.dataset.videoId;
        if (!id) return;
        let saved = readSaved();
        saved = saved.includes(id)
            ? saved.filter(item => item !== id)
            : [...saved, id];
        try { localStorage.setItem("meu-watch-later", JSON.stringify(saved)); }
        catch (_) { alert("Browser storage is unavailable."); }
        updateSavedButtons();
    }));
    updateSavedButtons();

    // Hover preview for videos (muted previews only)
    $$(".meu-preview").forEach(video => {
        const card = video.closest(".meu-card");
        card?.addEventListener("mouseenter", () => {
            if (video.readyState >= 2) video.play().catch(() => {});
        });
        card?.addEventListener("mouseleave", () => {
            video.pause();
            try { video.currentTime = 0; } catch (_) {}
        });
    });

    {
        const control = document.querySelector(".voice-scroll-control");
        const toggle = document.getElementById("voiceScrollToggle");
        const status = document.getElementById("voiceScrollStatus");
        const cards = [...document.querySelectorAll(".mini-video-card")];
        if (!control || !toggle || !status) return;

        const SpeechRecognition =
            window.SpeechRecognition || window.webkitSpeechRecognition;

        if (!SpeechRecognition) {
            toggle.disabled = true;
            toggle.classList.remove("is-off");
            toggle.classList.add("is-unavailable");
            toggle.setAttribute("aria-label", "Voice control is not supported");
            status.textContent = "Voice Control Unavailable";
            return;
        }

        const recognition = new SpeechRecognition();
        recognition.lang = "en-US";
        recognition.continuous = true;
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        let voiceEnabled = false;
        let scrollingEnabled = true;
        let navigationLocked = false;
        let restartTimer = null;
        let lastCommandAt = 0;

        function showState(state, label, enabled) {
            toggle.classList.remove("is-off", "is-listening", "is-stopped");
            control.classList.remove("is-listening", "is-stopped");
            toggle.classList.add(`is-${state}`);
            if (state === "listening" || state === "stopped") {
                control.classList.add(`is-${state}`);
            }
            toggle.setAttribute("aria-pressed", String(enabled));
            toggle.setAttribute(
                "aria-label",
                enabled ? "Turn off voice controlled scrolling" :
                    "Turn on voice controlled scrolling"
            );
            status.textContent = label;
        }

        function getCurrentCard() {
            const visibleCards = cards.filter(card =>
                !card.hidden &&
                !card.classList.contains("is-hidden") &&
                card.getClientRects().length > 0
            );
            if (!visibleCards.length) return null;

            const viewportCenter = window.innerHeight / 2;
            return visibleCards.reduce((closest, card) => {
                const rect = card.getBoundingClientRect();
                const visibleHeight = Math.max(
                    0,
                    Math.min(rect.bottom, window.innerHeight) - Math.max(rect.top, 0)
                );
                const distance = Math.abs((rect.top + rect.bottom) / 2 - viewportCenter);
                if (!closest || visibleHeight > closest.visibleHeight ||
                    (visibleHeight === closest.visibleHeight && distance < closest.distance)) {
                    return { card, visibleHeight, distance };
                }
                return closest;
            }, null)?.card || null;
        }

        function moveToCard(direction) {
            if (!scrollingEnabled || navigationLocked || !cards.length) return;
            const visibleCards = cards.filter(card =>
                !card.hidden &&
                !card.classList.contains("is-hidden") &&
                card.getClientRects().length > 0
            );
            if (!visibleCards.length) return;

            const currentCard = getCurrentCard();
            const currentIndex = visibleCards.indexOf(currentCard);
            const nextIndex = Math.max(
                0,
                Math.min(visibleCards.length - 1, currentIndex + direction)
            );
            if (nextIndex === currentIndex) return;

            navigationLocked = true;
            visibleCards[nextIndex].scrollIntoView({
                behavior: "smooth",
                block: "center"
            });
            window.setTimeout(() => {
                navigationLocked = false;
            }, 900);
        }

        function processCommand(transcript) {
            const now = Date.now();
            if (now - lastCommandAt < 900) return;
            lastCommandAt = now;

            const command = transcript.toLowerCase()
                .replace(/[^\w\s]/g, " ")
                .replace(/\s+/g, " ")
                .trim();

            if (command.includes("stop scrolling")) {
                scrollingEnabled = false;
                showState("stopped", "Voice Control Stopped", true);
                return;
            }
            if (command.includes("start scrolling")) {
                scrollingEnabled = true;
                showState("listening", "Listening...", true);
                return;
            }

            const currentCard = getCurrentCard();
            const currentVideo = currentCard?.querySelector(".mini-video-player");
            if (command.includes("pause video")) {
                currentVideo?.pause();
                return;
            }
            if (command.includes("play video")) {
                if (currentVideo) {
                    currentVideo.play().catch(() => {
                        status.textContent = "Tap the video to allow playback";
                    });
                }
                return;
            }
            if (!scrollingEnabled) return;

            if (command.includes("scroll down") || command.includes("next video")) {
                moveToCard(1);
            } else if (command.includes("scroll up") || command.includes("previous video")) {
                moveToCard(-1);
            }
        }

        recognition.addEventListener("result", event => {
            for (let index = event.resultIndex; index < event.results.length; index += 1) {
                const result = event.results[index];
                if (result.isFinal) processCommand(result[0].transcript);
            }
        });

        recognition.addEventListener("error", event => {
            if (event.error === "no-speech" || event.error === "aborted") return;
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                voiceEnabled = false;
                scrollingEnabled = false;
                showState("stopped", "Microphone permission denied", false);
                return;
            }
            if (event.error === "audio-capture") {
                voiceEnabled = false;
                scrollingEnabled = false;
                showState("stopped", "Microphone unavailable", false);
            }
        });

        recognition.addEventListener("end", () => {
            if (!voiceEnabled) return;
            restartTimer = window.setTimeout(() => {
                if (!voiceEnabled) return;
                try {
                    recognition.start();
                } catch (error) {
                    if (error.name !== "InvalidStateError") {
                        voiceEnabled = false;
                        scrollingEnabled = false;
                        showState("stopped", "Voice control couldn't restart", false);
                    }
                }
            }, 250);
        });

        toggle.addEventListener("click", () => {
            if (voiceEnabled) {
                voiceEnabled = false;
                scrollingEnabled = false;
                window.clearTimeout(restartTimer);
                recognition.stop();
                showState("off", "Voice Control Off", false);
                return;
            }

            voiceEnabled = true;
            scrollingEnabled = true;
            showState("listening", "Listening...", true);
            try {
                recognition.start();
            } catch (error) {
                if (error.name !== "InvalidStateError") {
                    voiceEnabled = false;
                    scrollingEnabled = false;
                    showState("stopped", "Voice control couldn't start", false);
                }
            }
        });
    }

    // Playback progress
    $$("video.meu-player").forEach(video => {
        const progress = $(`[data-progress-for="${video.id}"]`);
        if (!progress) return;
        video.addEventListener("timeupdate", () => {
            progress.value = video.duration
                ? (video.currentTime / video.duration) * 100 : 0;
        });
        progress.addEventListener("input", () => {
            if (video.duration)
                video.currentTime = (Number(progress.value) / 100) * video.duration;
        });
    });

    // Comments with replies, saved locally per video
    $$(".meu-comments").forEach(section => {
        const id = section.dataset.videoId;
        const input = $(".meu-comment-input", section);
        const list = $(".meu-comment-list", section);
        const key = "meu-comments-" + id;

        function renderComments() {
            let comments = [];
            try { comments = JSON.parse(localStorage.getItem(key) || "[]"); }
            catch (_) {}
            if (!list) return;
            list.replaceChildren();
            comments.forEach((comment, index) => {
                const row = document.createElement("div");
                row.className = "meu-comment";
                const text = document.createElement("p");
                text.textContent = comment.text;
                row.appendChild(text);

                const reply = document.createElement("button");
                reply.className = "meu-btn";
                reply.textContent = "Reply";
                reply.addEventListener("click", () => {
                    const answer = prompt("Write a reply:");
                    if (!answer?.trim()) return;
                    comments[index].replies.push(answer.trim());
                    try { localStorage.setItem(key, JSON.stringify(comments)); }
                    catch (_) {}
                    renderComments();
                });
                row.appendChild(reply);

                comment.replies.forEach(answer => {
                    const p = document.createElement("p");
                    p.className = "meu-muted";
                    p.textContent = "↳ " + answer;
                    row.appendChild(p);
                });
                list.appendChild(row);
            });
        }

        $(".meu-comment-submit", section)?.addEventListener("click", () => {
            const text = input?.value.trim();
            if (!text) return;
            let comments = [];
            try { comments = JSON.parse(localStorage.getItem(key) || "[]"); }
            catch (_) {}
            comments.push({ text, replies: [] });
            try { localStorage.setItem(key, JSON.stringify(comments)); }
            catch (_) { alert("Could not save comment."); return; }
            input.value = "";
            renderComments();
        });
        renderComments();
    });

    // Notifications
    let count = 3;
    const badge = $("#meuNotificationCount");
    const updateBadge = () => {
        if (badge) {
            badge.textContent = count;
            badge.hidden = count === 0;
        }
    };
    updateBadge();

    $("#meuNotifications")?.addEventListener("click", () => {
        alert(count ? `You have ${count} demo notifications.` : "No new notifications.");
        count = 0;
        updateBadge();
    });
});