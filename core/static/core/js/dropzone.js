/* Drop zones: [data-file-dropzone] collects dropped or picked files and
   [data-paste-screenshot] collects pasted images (converted to JPG). Both feed
   one native file input (data-file-input) and render their own preview list
   (data-preview). Attachments and screenshots stay in separate arrays per input
   so a pasted image never appears in both lists. */
(function () {
    var states = [];

    function stateFor(input) {
        for (var i = 0; i < states.length; i += 1) {
            if (states[i].input === input) return states[i];
        }
        var state = {
            input: input,
            attachmentFiles: [],
            screenshotFiles: [],
            attachmentList: null,
            screenshotList: null
        };
        states.push(state);
        return state;
    }

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / 1048576).toFixed(1) + " MB";
    }

    function blobToJpegFile(blob, index) {
        return new Promise(function (resolve) {
            var image = new Image();
            image.onload = function () {
                var canvas = document.createElement("canvas");
                canvas.width = image.width;
                canvas.height = image.height;
                canvas.getContext("2d").drawImage(image, 0, 0);
                canvas.toBlob(function (jpegBlob) {
                    resolve(new File([jpegBlob], "screenshot_" + Date.now() + "_" + index + ".jpg", {
                        type: "image/jpeg",
                    }));
                }, "image/jpeg", 0.92);
            };
            image.src = URL.createObjectURL(blob);
        });
    }

    function syncAndRender(state) {
        // Rebuild the input's files from our arrays
        var data = new DataTransfer();
        state.attachmentFiles.forEach(function (file) { data.items.add(file); });
        state.screenshotFiles.forEach(function (file) { data.items.add(file); });
        state.input.files = data.files;

        renderQueue(state, state.attachmentList, state.attachmentFiles, false);
        renderQueue(state, state.screenshotList, state.screenshotFiles, true);
    }

    function renderQueue(state, list, files, isScreenshot) {
        if (!list) return;
        list.innerHTML = "";

        files.forEach(function (file, index) {
            var item = document.createElement("li");
            item.className = "it-dropzone-file";
            var thumb = document.createElement("span");
            thumb.className = "it-dropzone-file-thumb";
            if (file.type.indexOf("image/") === 0) {
                var img = document.createElement("img");
                img.alt = "";
                img.src = URL.createObjectURL(file);
                thumb.appendChild(img);
            } else {
                thumb.innerHTML = '<i class="bi bi-file-earmark" aria-hidden="true"></i>';
            }
            var meta = document.createElement("span");
            meta.className = "it-dropzone-file-meta";
            meta.innerHTML = "<strong></strong><small></small>";
            meta.querySelector("strong").textContent = file.name;
            meta.querySelector("small").textContent = formatSize(file.size);
            var remove = document.createElement("button");
            remove.type = "button";
            remove.className = "it-dropzone-file-remove";
            remove.setAttribute("aria-label", "Remove " + file.name);
            remove.innerHTML = '<i class="bi bi-x" aria-hidden="true"></i>';
            remove.addEventListener("click", function () {
                if (isScreenshot) {
                    state.screenshotFiles.splice(index, 1);
                } else {
                    state.attachmentFiles.splice(index, 1);
                }
                syncAndRender(state);
            });
            item.append(thumb, meta, remove);
            list.appendChild(item);
        });
    }

    function bind(zone) {
        var inputSelector = zone.getAttribute("data-file-input");
        var input = (inputSelector && zone.querySelector(inputSelector))
            || zone.querySelector("input[type=file]")
            || document.querySelector(inputSelector || "#ticket_attachments");
        if (!input) return;

        var state = stateFor(input);
        var isScreenshotZone = zone.hasAttribute("data-paste-screenshot");
        var preview = document.querySelector(
            zone.getAttribute("data-preview")
            || (isScreenshotZone ? "#ticketScreenshotQueue" : "#ticketAttachmentQueue")
        );
        if (isScreenshotZone) state.screenshotList = preview;
        else state.attachmentList = preview;

        var browse = zone.querySelector("[data-dropzone-browse]");
        var pasteCount = 0;

        // Temporary input prevents the browser from wiping out our merged files
        function openFilePicker() {
            var tempInput = document.createElement("input");
            tempInput.type = "file";
            tempInput.multiple = input.multiple;
            tempInput.accept = input.accept || "";
            tempInput.onchange = function () {
                if (tempInput.files.length) {
                    Array.prototype.forEach.call(tempInput.files, function (f) { state.attachmentFiles.push(f); });
                    syncAndRender(state);
                }
            };
            tempInput.click();
        }

        ["dragenter", "dragover"].forEach(function (name) {
            zone.addEventListener(name, function (event) {
                event.preventDefault();
                zone.classList.add("is-dragover");
            });
        });
        ["dragleave", "drop"].forEach(function (name) {
            zone.addEventListener(name, function (event) {
                event.preventDefault();
                if (name === "dragleave" && zone.contains(event.relatedTarget)) return;
                zone.classList.remove("is-dragover");
            });
        });

        zone.addEventListener("drop", function (event) {
            if (event.dataTransfer && event.dataTransfer.files.length) {
                if (isScreenshotZone) {
                    Array.prototype.forEach.call(event.dataTransfer.files, function (f) { state.screenshotFiles.push(f); });
                } else {
                    Array.prototype.forEach.call(event.dataTransfer.files, function (f) { state.attachmentFiles.push(f); });
                }
                syncAndRender(state);
            }
        });

        if (browse) {
            browse.addEventListener("click", function (event) {
                event.preventDefault();
                event.stopPropagation();
                openFilePicker();
            });
        }

        zone.addEventListener("click", function (event) {
            if (event.target.closest("[data-dropzone-browse], .it-dropzone-file-remove, a, button")) return;
            if (isScreenshotZone) {
                zone.focus();
                return;
            }
            openFilePicker();
        });

        zone.addEventListener("paste", function (event) {
            var items = (event.clipboardData || {}).items || [];
            var images = [];
            Array.prototype.forEach.call(items, function (item) {
                if (item.kind === "file" && item.type.indexOf("image/") === 0) images.push(item.getAsFile());
            });
            if (!images.length) return;
            event.preventDefault();
            images.forEach(function (blob) {
                blobToJpegFile(blob, ++pasteCount).then(function (file) {
                    state.screenshotFiles.push(file);
                    syncAndRender(state);
                });
            });
        });

        zone.setAttribute("tabindex", "0");
        // paste_screenshot.js leaves zones that this script already handles alone.
        zone.setAttribute("data-dropzone-bound", "true");
    }

    document.querySelectorAll("[data-file-dropzone], [data-paste-screenshot]").forEach(bind);
})();
