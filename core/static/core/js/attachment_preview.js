(function () {
    var modal = document.getElementById("attachmentPreviewModal");
    if (!modal) return;
    var dialog = bootstrap.Modal.getOrCreateInstance(modal);
    var stage = modal.querySelector("[data-preview-stage]");
    var fit = modal.querySelector("[data-preview-fit]");
    var image = modal.querySelector("[data-preview-image]");
    var frame = modal.querySelector("[data-preview-pdf]");
    var title = modal.querySelector("[data-preview-title]");
    var openLink = modal.querySelector("[data-preview-open]");
    var rotation = 0;
    var pendingPdf = "";

    function angle() {
        return ((rotation % 360) + 360) % 360;
    }

    function viewportBox() {
        var body = modal.querySelector(".modal-body");
        var header = modal.querySelector(".modal-header");
        var footer = modal.querySelector(".modal-footer");
        var chrome = (header ? header.offsetHeight : 0) + (footer ? footer.offsetHeight : 0) + 56;
        var width = stage.clientWidth;
        if (width < 40 && body) {
            var styles = window.getComputedStyle(body);
            width = body.clientWidth - parseFloat(styles.paddingLeft) - parseFloat(styles.paddingRight);
        }
        var height = Math.max(Math.min(window.innerHeight - chrome, 780), 180);
        return { width: Math.max(width, 240), height: height };
    }

    function sizeImage() {
        if (image.hidden || !image.naturalWidth) return;
        var box = viewportBox();
        var turn = angle();
        var swapped = turn === 90 || turn === 270;
        var fitW = swapped ? image.naturalHeight : image.naturalWidth;
        var fitH = swapped ? image.naturalWidth : image.naturalHeight;
        var scale = Math.min(box.width / fitW, box.height / fitH, 1);
        if (!isFinite(scale) || scale <= 0) scale = 1;
        var layoutW = image.naturalWidth * scale;
        var layoutH = image.naturalHeight * scale;
        image.style.width = layoutW + "px";
        image.style.height = layoutH + "px";
        image.style.transform = "translate(-50%, -50%) rotate(" + turn + "deg)";
        fit.style.width = (swapped ? layoutH : layoutW) + "px";
        fit.style.height = (swapped ? layoutW : layoutH) + "px";
        stage.style.height = (swapped ? layoutW : layoutH) + "px";
    }

    function layoutPdf() {
        frame.style.transform = "";
        frame.style.width = "100%";
        frame.style.height = "70vh";
        fit.style.width = "100%";
        fit.style.height = "70vh";
        stage.style.height = "70vh";
        if (pendingPdf && frame.getAttribute("src") !== pendingPdf) {
            frame.src = pendingPdf;
        }
    }

    function applyLayout() {
        if (!frame.hidden) {
            layoutPdf();
            return;
        }
        sizeImage();
    }

    function openPreview(trigger) {
        var kind = trigger.getAttribute("data-preview-kind") || "file";
        var url = trigger.getAttribute("data-preview-url") || trigger.href;
        var name = trigger.getAttribute("data-preview-name") || trigger.textContent.trim();
        rotation = 0;
        pendingPdf = "";
        title.textContent = name;
        openLink.href = url;
        modal.classList.toggle("is-pdf", kind === "pdf");
        stage.classList.toggle("is-pdf", kind === "pdf");
        image.hidden = kind !== "image";
        frame.hidden = kind !== "pdf";
        image.removeAttribute("src");
        frame.removeAttribute("src");
        fit.style.width = "";
        fit.style.height = "";
        stage.style.height = "";
        image.style.transform = "";
        frame.style.transform = "";
        if (kind === "image") {
            image.src = url;
        } else if (kind === "pdf") {
            pendingPdf = url;
        } else {
            window.open(url, "_blank", "noopener");
            return;
        }
        applyLayout();
        dialog.show();
    }

    image.addEventListener("load", applyLayout);
    window.addEventListener("resize", applyLayout);
    modal.addEventListener("shown.bs.modal", applyLayout);

    document.addEventListener("click", function (event) {
        var trigger = event.target.closest("[data-attachment-preview]");
        if (!trigger) return;
        event.preventDefault();
        openPreview(trigger);
    });

    modal.querySelectorAll("[data-preview-rotate]").forEach(function (button) {
        button.addEventListener("click", function () {
            if (!frame.hidden) return;
            rotation = angle() + Number(button.getAttribute("data-preview-rotate"));
            applyLayout();
        });
    });

    modal.addEventListener("hidden.bs.modal", function () {
        pendingPdf = "";
        image.removeAttribute("src");
        frame.removeAttribute("src");
        rotation = 0;
        modal.classList.remove("is-pdf");
        stage.classList.remove("is-pdf");
        fit.style.width = "";
        fit.style.height = "";
        stage.style.height = "";
        image.style.transform = "";
        frame.style.transform = "";
    });
})();
