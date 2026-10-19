(function () {
    "use strict";

    var root = document.getElementById("circuitDetail");
    if (!root) return;

    var uploadUrl = root.dataset.uploadUrl;
    var deleteUrlTemplate = root.dataset.deleteUrlTemplate;
    var csrfToken = root.querySelector("[name=csrfmiddlewaretoken]").value;

    var toastEl = document.getElementById("cdToast");
    var toastTimer;

    function toast(message, kind) {
        kind = kind || "success";
        if (!toastEl) return;
        toastEl.replaceChildren();
        var icon = document.createElement("i");
        icon.className = "bi " + (kind === "success" ? "bi-check-circle-fill" : "bi-exclamation-triangle-fill");
        var text = document.createElement("span");
        text.textContent = message;
        toastEl.append(icon, text);
        toastEl.className = "cd-toast show " + kind;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () {
            toastEl.classList.remove("show");
        }, 2800);
    }

    var attachmentInput = document.getElementById("attachmentInput");
    var attachmentUploadBtn = document.getElementById("attachmentUploadBtn");
    var pasteArea = document.getElementById("screenshotPasteArea");
    var previewList = document.getElementById("screenshotPreviewList");
    var screenshotCount = 0;

    function addFileToInput(file) {
        var dt = new DataTransfer();
        if (attachmentInput.files) {
            for (var i = 0; i < attachmentInput.files.length; i++) {
                dt.items.add(attachmentInput.files[i]);
            }
        }
        dt.items.add(file);
        attachmentInput.files = dt.files;
    }

    function showPreview(file) {
        var reader = new FileReader();
        reader.onload = function (e) {
            var wrap = document.createElement("div");
            wrap.className = "cd-screenshot-preview";

            var img = document.createElement("img");
            img.src = e.target.result;
            img.alt = file.name;

            var badge = document.createElement("span");
            badge.className = "cd-screenshot-badge";
            badge.textContent = "screenshot";

            wrap.append(img, badge);
            previewList.appendChild(wrap);
        };
        reader.readAsDataURL(file);
    }

    if (pasteArea) {
        pasteArea.addEventListener("paste", function (e) {
            e.preventDefault();
            var items = (e.clipboardData || e.originalEvent.clipboardData).items;
            for (var i = 0; i < items.length; i++) {
                if (items[i].kind === "file" && items[i].type.indexOf("image/") === 0) {
                    var blob = items[i].getAsFile();
                    var img = new Image();
                    img.onload = function () {
                        var canvas = document.createElement("canvas");
                        canvas.width = img.width;
                        canvas.height = img.height;
                        var ctx = canvas.getContext("2d");
                        ctx.drawImage(img, 0, 0);
                        canvas.toBlob(function (jpegBlob) {
                            var filename = "screenshot_" + Date.now() + "_" + (++screenshotCount) + ".jpg";
                            var file = new File([jpegBlob], filename, { type: "image/jpeg" });
                            addFileToInput(file);
                            showPreview(file);
                        }, "image/jpeg", 0.9);
                    };
                    img.src = URL.createObjectURL(blob);
                }
            }
        });

        pasteArea.addEventListener("click", function () {
            pasteArea.focus();
        });
    }

    if (attachmentUploadBtn) {
        attachmentUploadBtn.addEventListener("click", async function () {
            var files = attachmentInput.files;
            if (!files || !files.length) {
                toast("Choose at least one file.", "error");
                return;
            }
            var body = new FormData();
            for (var i = 0; i < files.length; i++) body.append("attachments", files[i]);

            attachmentUploadBtn.disabled = true;
            attachmentUploadBtn.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>';
            try {
                var response = await fetch(uploadUrl, {
                    method: "POST",
                    headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                    credentials: "same-origin",
                    body: body
                });
                var data = await response.json();
                if (!response.ok || !data.ok) throw new Error(data.error || "Upload failed.");
                window.location.reload();
            } catch (err) {
                toast(err.message, "error");
                attachmentUploadBtn.disabled = false;
                attachmentUploadBtn.innerHTML = '<i class="bi bi-upload"></i> Upload';
            }
        });
    }

    document.querySelectorAll("[data-role=attachment-delete]").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            var item = btn.closest("[data-attachment-id]");
            if (!item) return;
            var url = deleteUrlTemplate.replace(/0\/$/, item.dataset.attachmentId + "/");
            btn.disabled = true;
            try {
                var response = await fetch(url, {
                    method: "POST",
                    headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                    credentials: "same-origin"
                });
                var data = await response.json();
                if (!response.ok || !data.ok) throw new Error(data.error || "Delete failed.");
                window.location.reload();
            } catch (err) {
                toast(err.message, "error");
                btn.disabled = false;
            }
        });
    });
})();
