document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    const circuitDetail = document.getElementById("circuitDetail");
    if (!circuitDetail) return;

    const csrfToken = circuitDetail.querySelector("[name=csrfmiddlewaretoken]").value;
    const deleteUrlTemplate = circuitDetail.dataset.deleteUrlTemplate;
    const uploadUrl = circuitDetail.dataset.uploadUrl;
    
    // Attachment Delete Logic
    const deleteModalEl = document.getElementById("deleteAttachmentModal");
    if (deleteModalEl) {
        const deleteModal = bootstrap.Modal.getOrCreateInstance(deleteModalEl);
        const confirmDeleteBtn = document.getElementById("confirmDeleteAttachmentBtn");
        
        let rowToDelete = null;
        let urlToDelete = null;

        document.querySelectorAll('[data-role="attachment-delete"]').forEach(btn => {
            btn.addEventListener("click", function () {
                rowToDelete = btn.closest(".cd-attachment-row");
                const attachmentId = rowToDelete.dataset.attachmentId;
                urlToDelete = deleteUrlTemplate.replace("/0/", `/${attachmentId}/`);
                deleteModal.show();
            });
        });

        confirmDeleteBtn.addEventListener("click", async function () {
            if (!urlToDelete || !rowToDelete) return;

            confirmDeleteBtn.disabled = true;
            confirmDeleteBtn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Deleting...';

            try {
                const response = await fetch(urlToDelete, {
                    method: "POST",
                    headers: {
                        "X-CSRFToken": csrfToken,
                        "X-Requested-With": "XMLHttpRequest"
                    },
                    credentials: "same-origin"
                });
                const data = await response.json();
                
                if (!response.ok || !data.ok) throw new Error("Delete failed.");
                
                rowToDelete.remove();
                deleteModal.hide();
                
                // Optional: Update the attachment count in the tab dynamically
                const tabBadge = document.querySelector('.cd-tab[href="?tab=attachments"]');
                if (tabBadge) {
                    let text = tabBadge.textContent;
                    let match = text.match(/\((\d+)\)/);
                    if (match) {
                        let count = parseInt(match[1]) - 1;
                        tabBadge.textContent = `Attachments (${count})`;
                    }
                }
                
            } catch (err) {
                alert(err.message);
            } finally {
                confirmDeleteBtn.disabled = false;
                confirmDeleteBtn.textContent = "Yes, Delete";
                rowToDelete = null;
                urlToDelete = null;
            }
        });
    }

    // --- Existing Upload / Paste Logic ---
    const fileInput = document.getElementById("attachmentInput");
    const uploadBtn = document.getElementById("attachmentUploadBtn");
    const pasteArea = document.getElementById("screenshotPasteArea");
    const previewList = document.getElementById("screenshotPreviewList");
    let screenshotCount = 0;

    function addFileToInput(file) {
        if (!fileInput) return;
        const dt = new DataTransfer();
        if (fileInput.files) {
            for (let i = 0; i < fileInput.files.length; i++) {
                dt.items.add(fileInput.files[i]);
            }
        }
        dt.items.add(file);
        fileInput.files = dt.files;
    }

    function showPreview(file) {
        if (!previewList) return;
        const reader = new FileReader();
        reader.onload = function (e) {
            const wrap = document.createElement("div");
            wrap.className = "position-relative";
            wrap.style.width = "120px";
            wrap.style.height = "90px";

            const img = document.createElement("img");
            img.src = e.target.result;
            img.className = "img-thumbnail";
            img.style.width = "100%";
            img.style.height = "100%";
            img.style.objectFit = "cover";

            const badge = document.createElement("span");
            badge.className = "position-absolute top-0 start-0 badge bg-info text-dark";
            badge.style.fontSize = "0.65rem";
            badge.textContent = "screenshot";

            wrap.append(img, badge);
            previewList.appendChild(wrap);
        };
        reader.readAsDataURL(file);
    }

    if (pasteArea) {
        pasteArea.addEventListener("paste", function (e) {
            e.preventDefault();
            const items = (e.clipboardData || e.originalEvent.clipboardData).items;
            for (let i = 0; i < items.length; i++) {
                if (items[i].kind === "file" && items[i].type.indexOf("image/") === 0) {
                    const blob = items[i].getAsFile();
                    const img = new Image();
                    img.onload = function () {
                        const canvas = document.createElement("canvas");
                        canvas.width = img.width;
                        canvas.height = img.height;
                        const ctx = canvas.getContext("2d");
                        ctx.drawImage(img, 0, 0);
                        canvas.toBlob(function (jpegBlob) {
                            const filename = "screenshot_" + Date.now() + "_" + (++screenshotCount) + ".jpg";
                            const file = new File([jpegBlob], filename, { type: "image/jpeg" });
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

    if (uploadBtn && fileInput) {
        uploadBtn.addEventListener("click", async function () {
            if (!fileInput.files.length) return;
            
            uploadBtn.disabled = true;
            uploadBtn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Uploading...';
            
            const formData = new FormData();
            for (let i = 0; i < fileInput.files.length; i++) {
                formData.append("attachments", fileInput.files[i]);
            }

            try {
                const response = await fetch(uploadUrl, {
                    method: "POST",
                    headers: {
                        "X-CSRFToken": csrfToken,
                        "X-Requested-With": "XMLHttpRequest"
                    },
                    credentials: "same-origin",
                    body: formData
                });
                const data = await response.json();
                if (!response.ok || !data.ok) throw new Error(data.error || "Upload failed.");
                
                // Reload the page to show new attachments safely
                window.location.reload();
                
            } catch (err) {
                alert(err.message);
                uploadBtn.disabled = false;
                uploadBtn.innerHTML = '<i class="bi bi-upload"></i> Upload';
            }
        });
    }
});