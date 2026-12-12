(() => {
    "use strict";

    const root = document.documentElement;
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
    const isAuthenticated = document.querySelector('meta[name="studio-authenticated"]')?.content === "true";
    const video = document.querySelector("[data-video-preview]");
    const videoCanvas = document.querySelector("[data-video-canvas]");
    const videoContext = videoCanvas.getContext("2d");
    const photoCanvas = document.querySelector("[data-photo-canvas]");
    const photoContext = photoCanvas.getContext("2d");
    const notice = document.querySelector("[data-notice]");
    const panels = [...document.querySelectorAll("[data-panel]")];
    const videoInput = document.querySelector("[data-video-files]");
    const imageInput = document.querySelector("[data-image-files]");
    const audioInput = document.querySelector("[data-audio-files]");
    const saveStatus = document.querySelector("[data-save-status]");
    const timeline = document.querySelector("[data-timeline]");
    const videoEmpty = document.querySelector("[data-video-empty]");
    const photoEmpty = document.querySelector("[data-photo-empty]");
    const videoWrap = document.querySelector("[data-video-wrap]");
    const timeLabel = document.querySelector("[data-time]");
    const seek = document.querySelector("[data-seek]");
    const projectsContainer = document.querySelector("[data-project-list]");
    const exportModal = document.querySelector("[data-export-modal]");
    const exportProgress = document.querySelector("[data-export-progress]");
    const videoAssets = new Map();
    const audioAssets = new Map();
    const audioElements = new Map();
    const audioNodes = new WeakMap();
    const photoImage = new Image();

    let clips = [];
    let selectedClipIndex = -1;
    let photoAsset = null;
    let photoRotation = 0;
    let photoCrop = false;
    let projectId = null;
    let projectGeneration = 0;
    let saveTimer = 0;
    let saveRevision = 0;
    let saveQueue = Promise.resolve();
    let noticeTimer = 0;
    let audioContext = null;
    let audioOutput = null;
    let videoAudioNode = null;
    let frameRequest = 0;
    let isLoadingProject = false;
    let isExporting = false;

    const videoSettings = {
        aspect: "16:9",
        filter: "none",
        brightness: 100,
        contrast: 100,
        speed: 1,
        rotation: 0,
        flipped: false,
        overlay: "",
    };
    const photoSettings = { filter: "none", brightness: 100, contrast: 100, saturation: 100, title: "" };

    const filterValues = {
        none: "",
        warm: "sepia(0.25) saturate(1.2)",
        mono: "grayscale(1)",
        fade: "contrast(.88) saturate(.78)",
        vivid: "saturate(1.35) contrast(1.08)",
        blur: "blur(2px)",
    };

    function showNotice(message, isError = false) {
        notice.textContent = message;
        notice.hidden = false;
        notice.classList.toggle("is-error", isError);
        window.clearTimeout(noticeTimer);
        noticeTimer = window.setTimeout(() => { notice.hidden = true; }, 5200);
    }

    function setSaveStatus(message, state = "") {
        saveStatus.textContent = message;
        saveStatus.classList.toggle("is-saving", state === "saving");
        saveStatus.classList.toggle("has-error", state === "error");
    }

    async function readResponse(response) {
        let payload;
        try {
            payload = await response.json();
        } catch {
            throw new Error("The server returned an unreadable response.");
        }
        if (!response.ok) {
            if (response.status === 401) {
                throw new Error("Please sign in to upload media and save private projects.");
            }
            throw new Error(payload.error || "The request could not be completed.");
        }
        return payload;
    }

    async function uploadAsset(file) {
        const formData = new FormData();
        formData.append("file", file);
        const response = await fetch("/api/studio/assets", {
            method: "POST",
            headers: { "X-CSRF-Token": csrfToken },
            body: formData,
        });
        return (await readResponse(response)).asset;
    }

    function formatTime(seconds) {
        const safeSeconds = Number.isFinite(seconds) ? Math.max(0, seconds) : 0;
        const minutes = Math.floor(safeSeconds / 60);
        const remainder = Math.floor(safeSeconds % 60);
        return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
    }

    function currentClip() {
        return clips[selectedClipIndex] || null;
    }

    function activeClipEnd(clip) {
        if (!clip) return 0;
        const asset = videoAssets.get(clip.asset_id);
        return Number.isFinite(clip.end) && clip.end > 0
            ? clip.end
            : (asset?.duration || video.duration || 0);
    }

    function renderFrame() {
        renderFrameOnce();
        frameRequest = window.requestAnimationFrame(renderFrame);
    }

    function setCanvasAspect(aspect, quality = "high") {
        const [ratioWidth, ratioHeight] = aspect.split(":").map(Number);
        const baseWidth = quality === "standard" ? 1280 : 1920;
        const width = ratioWidth >= ratioHeight ? baseWidth : Math.round(baseWidth * ratioWidth / ratioHeight);
        const height = Math.round(width * ratioHeight / ratioWidth);
        videoCanvas.width = width;
        videoCanvas.height = height;
        videoWrap.style.aspectRatio = `${ratioWidth} / ${ratioHeight}`;
        document.querySelector("[data-resolution]").textContent = aspect;
        renderFrameOnce();
    }

    function renderFrameOnce() {
        window.cancelAnimationFrame(frameRequest);
        const width = videoCanvas.width;
        const height = videoCanvas.height;
        videoContext.fillStyle = "#0c0d11";
        videoContext.fillRect(0, 0, width, height);
        if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.videoWidth) {
            const rotated = Math.abs(videoSettings.rotation % 180) === 90;
            const targetWidth = rotated ? height : width;
            const targetHeight = rotated ? width : height;
            const scale = Math.max(targetWidth / video.videoWidth, targetHeight / video.videoHeight);
            const drawWidth = video.videoWidth * scale;
            const drawHeight = video.videoHeight * scale;
            videoContext.save();
            videoContext.translate(width / 2, height / 2);
            videoContext.rotate(videoSettings.rotation * Math.PI / 180);
            videoContext.scale(videoSettings.flipped ? -1 : 1, 1);
            videoContext.filter = `${filterValues[videoSettings.filter] || ""} brightness(${videoSettings.brightness}%) contrast(${videoSettings.contrast}%)`;
            videoContext.drawImage(video, -drawWidth / 2, -drawHeight / 2, drawWidth, drawHeight);
            videoContext.restore();
            if (videoSettings.overlay) {
                videoContext.save();
                videoContext.filter = "none";
                videoContext.textAlign = "center";
                videoContext.textBaseline = "bottom";
                videoContext.font = `800 ${Math.max(24, Math.round(width / 22))}px Arial, sans-serif`;
                videoContext.lineWidth = Math.max(3, width / 240);
                videoContext.strokeStyle = "rgba(0,0,0,.68)";
                videoContext.fillStyle = "#fff";
                videoContext.strokeText(videoSettings.overlay, width / 2, height - height * .09, width * .86);
                videoContext.fillText(videoSettings.overlay, width / 2, height - height * .09, width * .86);
                videoContext.restore();
            }
            videoEmpty.hidden = true;
        }
    }

    function renderPhoto() {
        const width = photoCanvas.width;
        const height = photoCanvas.height;
        photoContext.clearRect(0, 0, width, height);
        photoContext.fillStyle = "#0c0d11";
        photoContext.fillRect(0, 0, width, height);
        if (!photoImage.complete || !photoImage.naturalWidth) return;
        const rotated = Math.abs(photoRotation % 180) === 90;
        const targetWidth = rotated ? height : width;
        const targetHeight = rotated ? width : height;
        const scale = photoCrop
            ? Math.max(targetWidth / photoImage.naturalWidth, targetHeight / photoImage.naturalHeight)
            : Math.min(targetWidth / photoImage.naturalWidth, targetHeight / photoImage.naturalHeight);
        const drawWidth = photoImage.naturalWidth * scale;
        const drawHeight = photoImage.naturalHeight * scale;
        const filter = filterValues[photoSettings.filter] || "";
        photoContext.save();
        photoContext.translate(width / 2, height / 2);
        photoContext.rotate(photoRotation * Math.PI / 180);
        photoContext.filter = `${filter} brightness(${photoSettings.brightness}%) contrast(${photoSettings.contrast}%) saturate(${photoSettings.saturation}%)`;
        photoContext.drawImage(photoImage, -drawWidth / 2, -drawHeight / 2, drawWidth, drawHeight);
        photoContext.restore();
        if (photoSettings.title) {
            photoContext.save();
            photoContext.textAlign = "center";
            photoContext.textBaseline = "bottom";
            photoContext.font = `800 ${Math.round(width / 16)}px Arial, sans-serif`;
            photoContext.lineWidth = Math.max(4, width / 180);
            photoContext.strokeStyle = "rgba(0,0,0,.75)";
            photoContext.fillStyle = "#fff";
            photoContext.strokeText(photoSettings.title, width / 2, height - 46, width * .88);
            photoContext.fillText(photoSettings.title, width / 2, height - 46, width * .88);
            photoContext.restore();
        }
    }

    function activateView(view) {
        const validViews = new Set(["dashboard", "editor", "photo", "projects"]);
        const target = validViews.has(view) ? view : "dashboard";
        panels.forEach((panel) => { panel.hidden = panel.dataset.panel !== target; });
        document.querySelectorAll("[data-view]").forEach((button) => {
            button.classList.toggle("is-active", button.dataset.view === target);
        });
        const labels = { dashboard: "Overview", editor: "AI Video Editor", photo: "AI Photo Editor", projects: "My Projects" };
        document.querySelector("[data-breadcrumb]").textContent = labels[target];
        if (target === "projects") loadProjects();
    }

    function renderTimeline() {
        timeline.replaceChildren();
        if (!clips.length) {
            const empty = document.createElement("p");
            empty.className = "timeline-empty";
            empty.textContent = "Upload video clips to build your timeline.";
            timeline.append(empty);
        } else {
            clips.forEach((clip, index) => {
                const button = document.createElement("button");
                button.type = "button";
                button.className = `timeline-clip${index === selectedClipIndex ? " is-selected" : ""}`;
                button.setAttribute("aria-label", `Select clip ${clip.name}`);
                const icon = document.createElement("span");
                icon.className = "clip-mark";
                icon.textContent = "▰";
                const label = document.createElement("span");
                label.textContent = `${index + 1}. ${clip.name} · ${formatTime((clip.end || 0) - clip.start)}`;
                button.append(icon, label);
                button.addEventListener("click", () => selectClip(index));
                timeline.append(button);
            });
        }
        document.querySelector("[data-timeline-count]").textContent =
            `${clips.length} clip${clips.length === 1 ? "" : "s"} · ${audioAssets.size} audio track${audioAssets.size === 1 ? "" : "s"}`;
    }

    function renderAudioTracks() {
        const container = document.querySelector("[data-audio-list]");
        container.replaceChildren();
        if (!audioAssets.size) {
            const empty = document.createElement("span");
            empty.className = "timeline-empty";
            empty.textContent = "Add an audio file to preview it.";
            container.append(empty);
            return;
        }
        for (const [assetId, asset] of audioAssets) {
            const row = document.createElement("div");
            row.className = "audio-item";
            const label = document.createElement("span");
            label.textContent = asset.name;
            const audio = audioElements.get(assetId);
            audio.controls = true;
            audio.preload = "metadata";
            row.append(label, audio);
            container.append(row);
        }
    }

    function updatePlayhead() {
        const clip = currentClip();
        const duration = video.duration || 0;
        const current = video.currentTime || 0;
        timeLabel.textContent = `${formatTime(current)} / ${formatTime(duration)}`;
        seek.value = duration ? String(Math.round(current / duration * 1000)) : "0";
        if (clip && !video.paused && current >= activeClipEnd(clip) - .04) {
            video.pause();
            video.currentTime = activeClipEnd(clip);
        }
    }

    function selectClip(index, seekToStart = true) {
        if (index < 0 || index >= clips.length) return;
        selectedClipIndex = index;
        const clip = clips[index];
        const asset = videoAssets.get(clip.asset_id);
        if (!asset) {
            showNotice("This project's source video is unavailable.", true);
            return;
        }
        document.querySelector("[data-selected-name]").textContent = clip.name;
        document.querySelector("[data-trim-start]").value = String(clip.start || 0);
        document.querySelector("[data-trim-end]").value = String(activeClipEnd(clip));
        if (video.src !== asset.url) {
            video.pause();
            video.src = asset.url;
            video.load();
            video.addEventListener("loadedmetadata", () => {
                if (seekToStart) video.currentTime = Math.min(clip.start || 0, video.duration || 0);
                renderFrameOnce();
                updatePlayhead();
            }, { once: true });
        } else if (seekToStart && video.readyState >= HTMLMediaElement.HAVE_METADATA) {
            video.currentTime = Math.min(clip.start || 0, video.duration || 0);
        }
        document.querySelector("[data-video-empty]").hidden = true;
        renderTimeline();
        renderFrameOnce();
        updatePlayhead();
        scheduleSave();
    }

    function captureState() {
        return {
            version: 1,
            asset_ids: [...new Set([
                ...clips.map((clip) => clip.asset_id),
                ...audioAssets.keys(),
                photoAsset?.id,
            ].filter(Boolean))],
            clips: clips.map(({ asset_id, name, start, end }) => ({ asset_id, name, start, end })),
            selected_clip: selectedClipIndex,
            audio_ids: [...audioAssets.keys()],
            photo_id: photoAsset?.id || null,
            video: { ...videoSettings },
            photo: { ...photoSettings, rotation: photoRotation, crop: photoCrop },
        };
    }

    async function saveProject(showFeedback = true) {
        if (!isAuthenticated) {
            if (showFeedback) showNotice("Sign in to save projects and upload private media.");
            setSaveStatus("Sign in to save", "error");
            return false;
        }
        if (isLoadingProject) return false;
        const performSave = async () => {
            if (isLoadingProject) return false;
            const generation = projectGeneration;
            const revision = saveRevision;
            if (showFeedback) setSaveStatus("Saving…", "saving");
            const title = document.querySelector("[data-project-title]").value;
            const projectTitle = title.trim()
                || (clips[0]?.name ? clips[0].name.replace(/\.[^.]+$/, "") : "Untitled project");
            try {
                const response = await fetch("/api/studio/projects", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
                    body: JSON.stringify({
                        id: projectId,
                        title: projectTitle.slice(0, 120),
                        state: captureState(),
                    }),
                });
                const result = await readResponse(response);
                if (generation !== projectGeneration) return false;
                projectId = result.id;
                if (revision !== saveRevision) {
                    setSaveStatus("Unsaved changes");
                    return true;
                }
                setSaveStatus("All changes saved");
                await loadProjects(false);
                return true;
            } catch (error) {
                setSaveStatus(error.message, "error");
                if (showFeedback) showNotice(error.message, true);
                return false;
            }
        };
        const queuedSave = saveQueue.then(performSave, performSave);
        saveQueue = queuedSave.then(() => undefined, () => undefined);
        return queuedSave;
    }

    function scheduleSave() {
        if (isLoadingProject || !isAuthenticated) return;
        saveRevision += 1;
        setSaveStatus("Unsaved changes");
        window.clearTimeout(saveTimer);
        saveTimer = window.setTimeout(() => saveProject(false), 1400);
    }

    async function flushPendingSaves() {
        window.clearTimeout(saveTimer);
        while (
            saveStatus.textContent === "Unsaved changes"
            || saveStatus.classList.contains("is-saving")
        ) {
            if (!await saveProject(false)) return false;
        }
        return !saveStatus.classList.contains("has-error");
    }

    async function loadProjects(showError = true) {
        if (!isAuthenticated) {
            document.querySelector("[data-project-count]").textContent = "—";
            projectsContainer.innerHTML = "";
            const empty = document.createElement("div");
            empty.className = "projects-empty";
            empty.innerHTML = "<span>▣</span><h2>Sign in to see your projects</h2><p>Your saved edits are private and available after you sign in.</p>";
            projectsContainer.append(empty);
            return;
        }
        try {
            const response = await fetch("/api/studio/projects");
            const payload = await readResponse(response);
            document.querySelector("[data-project-count]").textContent = String(payload.projects.length);
            if (!projectsContainer) return;
            projectsContainer.replaceChildren();
            if (!payload.projects.length) {
                const empty = document.createElement("div");
                empty.className = "projects-empty";
                empty.innerHTML = "<span>▣</span><h2>Your next project starts here</h2><p>Save a project from the editor, and it will be waiting here when you return.</p><button class=\"button button-subtle\" type=\"button\" data-start-editing>Open video editor</button>";
                projectsContainer.append(empty);
                return;
            }
            payload.projects.forEach((project) => {
                const card = document.createElement("article");
                card.className = "project-card";
                const thumbnail = document.createElement("div");
                thumbnail.className = "project-thumb";
                thumbnail.textContent = "✦";
                const info = document.createElement("div");
                info.className = "project-info";
                const title = document.createElement("strong");
                title.textContent = project.title;
                const updated = document.createElement("p");
                updated.textContent = `Updated ${project.updated_at}`;
                const open = document.createElement("button");
                open.type = "button";
                open.className = "button button-subtle";
                open.textContent = "Open project";
                open.addEventListener("click", () => openProject(project.id));
                info.append(title, updated, open);
                card.append(thumbnail, info);
                projectsContainer.append(card);
            });
        } catch (error) {
            if (showError) showNotice(error.message, true);
        }
    }

    async function openProject(id) {
        if (!await flushPendingSaves() && !window.confirm(
            "The current project could not be saved. Open another project and discard its unsaved changes?"
        )) {
            return;
        }
        const generation = ++projectGeneration;
        try {
            const response = await fetch(`/api/studio/projects/${encodeURIComponent(id)}`);
            const { project } = await readResponse(response);
            if (generation !== projectGeneration) return;
            const assets = new Map(project.assets.map((asset) => [asset.id, asset]));
            isLoadingProject = true;
            projectId = project.id;
            video.pause();
            for (const audio of audioElements.values()) audio.pause();
            video.removeAttribute("src");
            video.load();
            clips = (project.state.clips || []).map((clip) => ({
                ...clip,
                url: assets.get(clip.asset_id)?.url,
            })).filter((clip) => clip.url);
            videoAssets.clear();
            audioAssets.clear();
            audioElements.clear();
            project.assets.forEach((asset) => {
                const item = { id: asset.id, name: asset.original_name, url: asset.url, media_type: asset.media_type };
                if (asset.media_type.startsWith("video/")) videoAssets.set(asset.id, item);
                if (asset.media_type.startsWith("audio/")) {
                    audioAssets.set(asset.id, item);
                    const audio = new Audio(asset.url);
                    audioElements.set(asset.id, audio);
                }
            });
            const videoState = project.state.video || {};
            Object.assign(videoSettings, videoState);
            const photoState = project.state.photo || {};
            Object.assign(photoSettings, photoState);
            photoRotation = Number(photoState.rotation) || 0;
            photoCrop = Boolean(photoState.crop);
            const selected = Number(project.state.selected_clip) || 0;
            document.querySelector("[data-project-title]").value = project.title;
            syncVideoSettings();
            syncPhotoSettings();
            selectedClipIndex = clips.length ? Math.min(selected, clips.length - 1) : -1;
            if (selectedClipIndex >= 0) selectClip(selectedClipIndex, true);
            else videoEmpty.hidden = false;
            renderTimeline();
            renderAudioTracks();
            const imageAsset = assets.get(project.state.photo_id);
            if (imageAsset) {
                photoAsset = { id: imageAsset.id, name: imageAsset.original_name, url: imageAsset.url };
                photoEmpty.hidden = true;
                photoImage.onload = renderPhoto;
                photoImage.onerror = () => showNotice("This project's photo could not be opened.", true);
                photoImage.src = photoAsset.url;
            } else {
                photoAsset = null;
                photoImage.removeAttribute("src");
                photoEmpty.hidden = false;
            }
            isLoadingProject = false;
            setSaveStatus("All changes saved");
            activateView(clips.length ? "editor" : (photoAsset ? "photo" : "editor"));
            showNotice("Project opened.");
        } catch (error) {
            isLoadingProject = false;
            showNotice(error.message, true);
        }
    }

    async function resetProject() {
        if (!await flushPendingSaves() && !window.confirm(
            "The current project could not be saved. Start a new project and discard its unsaved changes?"
        )) {
            return;
        }
        window.clearTimeout(saveTimer);
        projectGeneration += 1;
        projectId = null;
        saveRevision += 1;
        clips = [];
        selectedClipIndex = -1;
        videoAssets.clear();
        for (const audio of audioElements.values()) audio.pause();
        audioAssets.clear();
        audioElements.clear();
        video.pause();
        video.removeAttribute("src");
        video.load();
        videoEmpty.hidden = false;
        document.querySelector("[data-selected-name]").textContent = "No clip selected";
        photoAsset = null;
        photoImage.removeAttribute("src");
        photoEmpty.hidden = false;
        videoSettings.aspect = "16:9";
        videoSettings.filter = "none";
        videoSettings.brightness = 100;
        videoSettings.contrast = 100;
        videoSettings.speed = 1;
        videoSettings.rotation = 0;
        videoSettings.flipped = false;
        videoSettings.overlay = "";
        photoSettings.filter = "none";
        photoSettings.brightness = 100;
        photoSettings.contrast = 100;
        photoSettings.saturation = 100;
        photoSettings.title = "";
        photoRotation = 0;
        photoCrop = false;
        document.querySelector("[data-project-title]").value = "";
        syncVideoSettings();
        syncPhotoSettings();
        renderTimeline();
        renderAudioTracks();
        activateView("editor");
        setSaveStatus("New project");
    }

    function syncVideoSettings() {
        document.querySelector("[data-aspect]").value = videoSettings.aspect;
        document.querySelector("[data-filter]").value = videoSettings.filter;
        document.querySelector("[data-brightness]").value = String(videoSettings.brightness);
        document.querySelector("[data-contrast]").value = String(videoSettings.contrast);
        document.querySelector("[data-speed]").value = String(videoSettings.speed);
        document.querySelector("[data-overlay-text]").value = videoSettings.overlay;
        document.querySelector("[data-brightness-value]").textContent = `${videoSettings.brightness}%`;
        document.querySelector("[data-contrast-value]").textContent = `${videoSettings.contrast}%`;
        setCanvasAspect(videoSettings.aspect);
        video.playbackRate = Number(videoSettings.speed) || 1;
    }

    function syncPhotoSettings() {
        document.querySelector("[data-photo-filter]").value = photoSettings.filter;
        document.querySelector("[data-photo-brightness]").value = String(photoSettings.brightness);
        document.querySelector("[data-photo-contrast]").value = String(photoSettings.contrast);
        document.querySelector("[data-photo-saturation]").value = String(photoSettings.saturation);
        document.querySelector("[data-photo-title]").value = photoSettings.title;
        document.querySelector("[data-photo-brightness-value]").textContent = `${photoSettings.brightness}%`;
        document.querySelector("[data-photo-contrast-value]").textContent = `${photoSettings.contrast}%`;
        document.querySelector("[data-photo-saturation-value]").textContent = `${photoSettings.saturation}%`;
        renderPhoto();
    }

    async function addVideoFiles(files) {
        const selected = [...files];
        for (const file of selected) {
            try {
                const asset = await uploadAsset(file);
                const metadata = await new Promise((resolve, reject) => {
                    const probe = document.createElement("video");
                    probe.preload = "metadata";
                    probe.onloadedmetadata = () => resolve({ duration: probe.duration });
                    probe.onerror = () => reject(new Error(`${file.name} could not be opened as a video.`));
                    probe.src = asset.url;
                });
                videoAssets.set(asset.id, { ...asset, duration: metadata.duration });
                clips.push({
                    asset_id: asset.id,
                    name: asset.name,
                    start: 0,
                    end: metadata.duration,
                    url: asset.url,
                });
            } catch (error) {
                showNotice(`${file.name}: ${error.message}`, true);
            }
        }
        if (clips.length && selectedClipIndex < 0) {
            selectClip(0);
            activateView("editor");
        } else if (clips.length) {
            renderTimeline();
        }
        videoInput.value = "";
        scheduleSave();
    }

    async function addImageFile(file) {
        try {
            const asset = await uploadAsset(file);
            photoAsset = asset;
            photoImage.onload = () => {
                photoEmpty.hidden = true;
                renderPhoto();
            };
            photoImage.onerror = () => showNotice("This image could not be opened.", true);
            photoImage.src = asset.url;
            activateView("photo");
            scheduleSave();
        } catch (error) {
            showNotice(error.message, true);
        }
        imageInput.value = "";
    }

    async function addAudioFiles(files) {
        for (const file of [...files]) {
            try {
                const asset = await uploadAsset(file);
                audioAssets.set(asset.id, asset);
                const audio = new Audio(asset.url);
                audioElements.set(asset.id, audio);
            } catch (error) {
                showNotice(`${file.name}: ${error.message}`, true);
            }
        }
        renderAudioTracks();
        renderTimeline();
        audioInput.value = "";
        if (audioAssets.size) activateView("editor");
        scheduleSave();
    }

    function splitCurrentClip() {
        const clip = currentClip();
        if (!clip || !Number.isFinite(video.currentTime)) {
            showNotice("Add a video clip before splitting.", true);
            return;
        }
        const splitAt = video.currentTime;
        const end = activeClipEnd(clip);
        if (splitAt <= clip.start + .1 || splitAt >= end - .1) {
            showNotice("Place the playhead inside the selected clip to split it.", true);
            return;
        }
        const secondHalf = { ...clip, start: splitAt };
        clip.end = splitAt;
        clips.splice(selectedClipIndex + 1, 0, secondHalf);
        selectClip(selectedClipIndex + 1, false);
        showNotice("Clip split at the playhead.");
    }

    async function requestAiText() {
        const prompt = document.querySelector("[data-ai-prompt]").value.trim();
        if (!prompt) {
            showNotice("Describe your video idea first.", true);
            return;
        }
        const button = document.querySelector("[data-ai-generate]");
        const result = document.querySelector("[data-ai-result]");
        button.disabled = true;
        button.textContent = "Working…";
        result.hidden = true;
        try {
            const response = await fetch("/api/studio/ai", {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
                body: JSON.stringify({
                    action: document.querySelector("[data-ai-action]").value,
                    prompt,
                }),
            });
            const payload = await readResponse(response);
            result.textContent = payload.text;
            result.hidden = false;
            if (document.querySelector("[data-ai-action]").value === "titles") {
                const title = payload.text.split("\n").find((line) => line.trim());
                if (title) {
                    videoSettings.overlay = title.replace(/^\s*(?:\d+[.)-]\s*|[-*]\s*)/, "").slice(0, 100);
                    syncVideoSettings();
                    scheduleSave();
                }
            }
        } catch (error) {
            result.textContent = error.message;
            result.hidden = false;
        } finally {
            button.disabled = false;
            button.textContent = "Generate";
        }
    }

    function triggerFeature(feature) {
        if (feature === "thumbnail") {
            activateView("photo");
            if (!photoAsset) imageInput.click();
            return;
        }
        if (feature === "shorts") {
            videoSettings.aspect = "9:16";
            syncVideoSettings();
            activateView("editor");
            scheduleSave();
            showNotice("Portrait format selected. Add a clip to start a vertical edit.");
            return;
        }
        if (feature === "templates") {
            activateView("editor");
            showNotice("Choose Landscape, Portrait, or Square from Canvas format to set up a starter canvas.");
            return;
        }
        if (feature === "audio" || feature === "text_animation") {
            activateView("editor");
            if (feature === "audio") audioInput.click();
            else {
                document.querySelector("[data-overlay-text]").focus();
                showNotice("Static title overlays are available. Animated title effects are not connected.");
            }
            return;
        }
        const messages = {
            video_generation: "Text-to-video and image-to-video generation are unavailable: no video-generation provider is connected.",
            image_generation: "AI image generation is unavailable: no image-generation provider is connected.",
            background_removal: "Background removal is unavailable: no image-segmentation provider is connected.",
            subtitles: "Automatic subtitles are unavailable: no speech-to-text provider is connected.",
        };
        showNotice(messages[feature] || "This tool is not available yet.");
    }

    function savePhoto(type) {
        if (!photoAsset || !photoImage.naturalWidth) {
            showNotice("Add a photo before exporting.", true);
            return;
        }
        renderPhoto();
        photoCanvas.toBlob((blob) => {
            if (!blob) {
                showNotice("Could not export this image.", true);
                return;
            }
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = `meu-play-thumbnail.${type === "jpeg" ? "jpg" : "png"}`;
            link.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
            showNotice(`Image downloaded as ${type.toUpperCase()}.`);
        }, `image/${type}`, type === "jpeg" ? .92 : undefined);
    }

    function ensureAudioGraph() {
        const AudioContextConstructor = window.AudioContext || window.webkitAudioContext;
        if (!AudioContextConstructor) return null;
        if (!audioContext) {
            audioContext = new AudioContextConstructor();
            audioOutput = audioContext.createMediaStreamDestination();
        }
        if (!videoAudioNode) {
            videoAudioNode = audioContext.createMediaElementSource(video);
            videoAudioNode.connect(audioContext.destination);
            videoAudioNode.connect(audioOutput);
        }
        return audioContext;
    }

    function audioNodeFor(element) {
        let node = audioNodes.get(element);
        if (!node && audioContext) {
            node = audioContext.createMediaElementSource(element);
            node.connect(audioContext.destination);
            node.connect(audioOutput);
            audioNodes.set(element, node);
        }
        return node;
    }

    function loadVideoSource(url) {
        return new Promise((resolve, reject) => {
            if (video.src === url && video.readyState >= HTMLMediaElement.HAVE_METADATA) {
                resolve();
                return;
            }

            function loadAudioMetadata(audio) {
                if (audio.readyState >= HTMLMediaElement.HAVE_METADATA) return Promise.resolve();
                return new Promise((resolve, reject) => {
                    audio.addEventListener("loadedmetadata", resolve, { once: true });
                    audio.addEventListener("error", () => reject(new Error("An audio track could not be loaded.")), { once: true });
                    audio.load();
                });
            }
            video.pause();
            video.src = url;
            video.load();
            video.addEventListener("loadedmetadata", resolve, { once: true });
            video.addEventListener("error", () => reject(new Error("A timeline video could not be loaded.")), { once: true });
        });
    }

    function playClipToEnd(clip) {
        return new Promise((resolve, reject) => {
            let finished = false;
            const complete = (error) => {
                if (finished) return;
                finished = true;
                window.clearInterval(timer);
                video.pause();
                error ? reject(error) : resolve();
            };
            const timer = window.setInterval(() => {
                renderFrameOnce();
                if (video.currentTime >= activeClipEnd(clip) - .04) complete();
            }, 45);
            video.addEventListener("error", () => complete(new Error("Video playback stopped during export.")), { once: true });
            video.play().catch(() => complete(new Error("The browser could not play a timeline clip.")));
        });
    }

    async function exportVideo() {
        if (isExporting) return;
        if (!clips.length) {
            showNotice("Add at least one video clip before exporting.", true);
            return;
        }
        if (!window.MediaRecorder || !videoCanvas.captureStream) {
            showNotice("Video export is not supported by this browser.", true);
            return;
        }
        const quality = document.querySelector("[data-export-quality]").value;
        const oldSize = [videoCanvas.width, videoCanvas.height];
        setCanvasAspect(videoSettings.aspect, quality);
        const candidates = [
            "video/mp4;codecs=avc1.42E01E",
            "video/mp4",
            "video/webm;codecs=vp9,opus",
            "video/webm;codecs=vp8,opus",
            "video/webm",
        ];
        const mimeType = candidates.find((candidate) => MediaRecorder.isTypeSupported(candidate));
        if (!mimeType) {
            setCanvasAspect(videoSettings.aspect);
            showNotice("This browser does not support MP4 or WebM recording.", true);
            return;
        }

        isExporting = true;
        const startButton = document.querySelector("[data-export-start]");
        startButton.disabled = true;
        exportProgress.textContent = "Preparing your timeline…";
        let recorder;
        let canvasStream;
        try {
            const context = ensureAudioGraph();
            if (context) {
                await context.resume();
                for (const audio of audioElements.values()) audioNodeFor(audio);
            }
            canvasStream = videoCanvas.captureStream(30);
            const streamTracks = [...canvasStream.getVideoTracks()];
            if (audioOutput) streamTracks.push(...audioOutput.stream.getAudioTracks());
            const stream = new MediaStream(streamTracks);
            recorder = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: quality === "standard" ? 4_000_000 : 8_000_000 });
            const chunks = [];
            recorder.addEventListener("dataavailable", (event) => {
                if (event.data.size) chunks.push(event.data);
            });
            const finished = new Promise((resolve, reject) => {
                recorder.addEventListener("stop", resolve, { once: true });
                recorder.addEventListener("error", () => reject(new Error("The browser failed while rendering the video.")), { once: true });
            });
            finished.catch(() => {});
            recorder.start(500);
            for (let index = 0; index < clips.length; index += 1) {
                const clip = clips[index];
                const asset = videoAssets.get(clip.asset_id);
                if (!asset?.url) throw new Error(`Missing source media for ${clip.name}.`);
                exportProgress.textContent = `Rendering clip ${index + 1} of ${clips.length}…`;
                await loadVideoSource(asset.url);
                video.playbackRate = Number(videoSettings.speed) || 1;
                const seekTo = Math.min(clip.start || 0, video.duration || 0);
                if (Math.abs(video.currentTime - seekTo) > .02) {
                    await new Promise((resolve) => {
                        video.addEventListener("seeked", resolve, { once: true });
                        video.currentTime = seekTo;
                    });
                }
                if (index === 0) {
                    for (const audio of audioElements.values()) {
                        await loadAudioMetadata(audio);
                        if (audio.currentTime > .02) {
                            await new Promise((resolve) => {
                                audio.addEventListener("seeked", resolve, { once: true });
                                audio.currentTime = 0;
                            });
                        }
                        await audio.play();
                    }
                }
                await playClipToEnd(clip);
            }
            recorder.stop();
            await finished;
            const extension = mimeType.includes("mp4") ? "mp4" : "webm";
            const blob = new Blob(chunks, { type: mimeType });
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = `meu-play-export.${extension}`;
            link.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
            exportProgress.textContent = `Export complete · ${extension.toUpperCase()}`;
        } catch (error) {
            if (recorder?.state === "recording") recorder.stop();
            exportProgress.textContent = error.message;
            showNotice(error.message, true);
        } finally {
            for (const audio of audioElements.values()) audio.pause();
            canvasStream?.getTracks().forEach((track) => track.stop());
            video.pause();
            video.playbackRate = Number(videoSettings.speed) || 1;
            videoCanvas.width = oldSize[0];
            videoCanvas.height = oldSize[1];
            videoWrap.style.aspectRatio = videoSettings.aspect.replace(":", " / ");
            isExporting = false;
            startButton.disabled = false;
            renderFrameOnce();
            updatePlayhead();
        }
    }

    document.addEventListener("click", (event) => {
        const target = event.target.closest("button");
        if (!target) return;
        if (target.dataset.view) activateView(target.dataset.view);
        if (target.hasAttribute("data-start-editing")) activateView("editor");
        if (target.hasAttribute("data-new-project")) resetProject();
        if (target.hasAttribute("data-save-project")) saveProject();
        if (target.hasAttribute("data-theme-toggle")) {
            const next = root.dataset.theme === "dark" ? "light" : "dark";
            root.dataset.theme = next;
            localStorage.setItem("meutube-studio-theme", next);
        }
        if (target.dataset.feature) triggerFeature(target.dataset.feature);
        if (target.dataset.openFiles === "video") videoInput.click();
        if (target.dataset.openFiles === "image") imageInput.click();
        if (target.dataset.openFiles === "audio") audioInput.click();
        if (target.hasAttribute("data-play")) {
            if (video.paused) video.play().catch(() => showNotice("This video could not be played.", true));
            else video.pause();
        }
        if (target.hasAttribute("data-mute")) video.muted = !video.muted;
        if (target.hasAttribute("data-split")) splitCurrentClip();
        if (target.hasAttribute("data-apply-trim")) {
            const clip = currentClip();
            const start = Number(document.querySelector("[data-trim-start]").value);
            const end = Number(document.querySelector("[data-trim-end]").value);
            if (!clip || !Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start || end > video.duration) {
                showNotice("Enter a valid trim range within the clip duration.", true);
            } else {
                clip.start = start;
                clip.end = end;
                video.currentTime = start;
                renderTimeline();
                scheduleSave();
                showNotice("Trim range applied.");
            }
        }
        if (target.hasAttribute("data-rotate")) {
            videoSettings.rotation = (videoSettings.rotation + 90) % 360;
            renderFrameOnce();
            scheduleSave();
        }
        if (target.hasAttribute("data-flip")) {
            videoSettings.flipped = !videoSettings.flipped;
            renderFrameOnce();
            scheduleSave();
        }
        if (target.hasAttribute("data-ai-generate")) requestAiText();
        if (target.hasAttribute("data-photo-rotate")) {
            photoRotation = (photoRotation + 90) % 360;
            renderPhoto();
            scheduleSave();
        }
        if (target.hasAttribute("data-photo-crop")) {
            photoCrop = !photoCrop;
            renderPhoto();
            showNotice(photoCrop ? "Center crop enabled." : "Center crop disabled.");
            scheduleSave();
        }
        if (target.hasAttribute("data-photo-export")) savePhoto("png");
        if (target.hasAttribute("data-photo-jpeg")) savePhoto("jpeg");
        if (target.hasAttribute("data-export")) exportModal.hidden = false;
        if (target.hasAttribute("data-close-export")) exportModal.hidden = true;
        if (target.hasAttribute("data-export-start")) exportVideo();
    });

    videoInput.addEventListener("change", () => addVideoFiles(videoInput.files));
    imageInput.addEventListener("change", () => {
        if (imageInput.files?.[0]) addImageFile(imageInput.files[0]);
    });
    audioInput.addEventListener("change", () => addAudioFiles(audioInput.files));

    video.addEventListener("loadedmetadata", () => {
        const clip = currentClip();
        if (clip && !clip.end) clip.end = video.duration;
        document.querySelector("[data-trim-end]").value = String(activeClipEnd(clip));
        updatePlayhead();
        renderFrameOnce();
    });
    video.addEventListener("timeupdate", updatePlayhead);
    video.addEventListener("play", () => {
        document.querySelector("[data-play]").textContent = "Ⅱ";
        window.cancelAnimationFrame(frameRequest);
        frameRequest = window.requestAnimationFrame(renderFrame);
    });
    video.addEventListener("pause", () => {
        document.querySelector("[data-play]").textContent = "▶";
        renderFrameOnce();
        updatePlayhead();
    });

    seek.addEventListener("input", () => {
        if (video.duration) video.currentTime = Number(seek.value) / 1000 * video.duration;
    });
    document.querySelector("[data-speed]").addEventListener("change", (event) => {
        videoSettings.speed = Number(event.target.value);
        video.playbackRate = videoSettings.speed;
        scheduleSave();
    });
    document.querySelector("[data-aspect]").addEventListener("change", (event) => {
        videoSettings.aspect = event.target.value;
        setCanvasAspect(videoSettings.aspect);
        scheduleSave();
    });
    document.querySelector("[data-filter]").addEventListener("change", (event) => {
        videoSettings.filter = event.target.value;
        renderFrameOnce();
        scheduleSave();
    });
    for (const key of ["brightness", "contrast"]) {
        document.querySelector(`[data-${key}]`).addEventListener("input", (event) => {
            videoSettings[key] = Number(event.target.value);
            document.querySelector(`[data-${key}-value]`).textContent = `${videoSettings[key]}%`;
            renderFrameOnce();
        });
        document.querySelector(`[data-${key}]`).addEventListener("change", scheduleSave);
    }
    document.querySelector("[data-overlay-text]").addEventListener("input", (event) => {
        videoSettings.overlay = event.target.value;
        renderFrameOnce();
        scheduleSave();
    });
    document.querySelector("[data-ai-prompt]").addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") requestAiText();
    });

    document.querySelector("[data-photo-filter]").addEventListener("change", (event) => {
        photoSettings.filter = event.target.value;
        renderPhoto();
        scheduleSave();
    });
    for (const key of ["brightness", "contrast", "saturation"]) {
        const input = document.querySelector(`[data-photo-${key}]`);
        input.addEventListener("input", (event) => {
            photoSettings[key] = Number(event.target.value);
            document.querySelector(`[data-photo-${key}-value]`).textContent = `${photoSettings[key]}%`;
            renderPhoto();
        });
        input.addEventListener("change", scheduleSave);
    }
    document.querySelector("[data-photo-title]").addEventListener("input", (event) => {
        photoSettings.title = event.target.value;
        renderPhoto();
        scheduleSave();
    });

    window.addEventListener("beforeunload", (event) => {
        if (saveStatus.textContent === "Unsaved changes" || saveStatus.classList.contains("is-saving")) {
            event.preventDefault();
            event.returnValue = "";
        }
    });

    root.dataset.theme = localStorage.getItem("meutube-studio-theme") || "dark";
    document.querySelector("[data-project-title]").addEventListener("input", scheduleSave);
    renderTimeline();
    renderAudioTracks();
    renderPhoto();
    setCanvasAspect(videoSettings.aspect);
    loadProjects(false);
})();
