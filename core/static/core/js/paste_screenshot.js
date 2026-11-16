(function () {
    function addFileToInput(fileInput, file) {
        var data = new DataTransfer();
        if (fileInput.files) {
            Array.prototype.forEach.call(fileInput.files, function (existing) {
                data.items.add(existing);
            });
        }
        data.items.add(file);
        fileInput.files = data.files;
    }

    function showPreview(previewList, file) {
        if (!previewList) return;
        var reader = new FileReader();
        reader.onload = function (event) {
            var wrap = document.createElement("div");
            wrap.className = "paste-shot-thumb";
            var img = document.createElement("img");
            img.src = event.target.result;
            img.alt = "Pasted screenshot";
            var badge = document.createElement("span");
            badge.textContent = "JPG";
            wrap.append(img, badge);
            previewList.appendChild(wrap);
        };
        reader.readAsDataURL(file);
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
                    var filename = "screenshot_" + Date.now() + "_" + index + ".jpg";
                    resolve(new File([jpegBlob], filename, { type: "image/jpeg" }));
                }, "image/jpeg", 0.92);
            };
            image.src = URL.createObjectURL(blob);
        });
    }

    function bindArea(area) {
        // Zones handled by dropzone.js (which loads first) keep their own paste handling.
        if (area.hasAttribute("data-file-dropzone") || area.getAttribute("data-dropzone-bound") === "true") return;
        var input = document.querySelector(area.getAttribute("data-file-input") || "#ticket_attachments");
        var preview = document.querySelector(area.getAttribute("data-preview") || "#screenshotPreviewList");
        if (!input) return;
        var count = 0;
        area.addEventListener("click", function () { area.focus(); });
        area.addEventListener("paste", function (event) {
            event.preventDefault();
            var items = (event.clipboardData || {}).items || [];
            Array.prototype.forEach.call(items, function (item) {
                if (item.kind !== "file" || item.type.indexOf("image/") !== 0) return;
                blobToJpegFile(item.getAsFile(), ++count).then(function (file) {
                    addFileToInput(input, file);
                    showPreview(preview, file);
                });
            });
        });
    }

    document.querySelectorAll("[data-paste-screenshot]").forEach(bindArea);
})();
